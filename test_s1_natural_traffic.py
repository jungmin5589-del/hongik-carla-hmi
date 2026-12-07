import io
import random
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace as N
from rig_frame_gate import TripletGate, VIEWS
from lab_capture import FrameBundle
from s1_natural_traffic import configure, varied_speed, merge_clear, update_merges, reset_return, configure_releases
from congestion_arrival import arrival_plan
from traffic_intro import lead_targets, following_gap
from native_carla import NativeScenario
from passing_traffic import PassingRelease


def vehicle(i, s, offset, role='fast', speed=70., half=2.):
    return dict(actor=N(id=i), extent=N(x=half, y=.9), s=s, offset=offset,
                role=role, speed=speed, staged_intro=False, flow_index=i,
                formation_lane=round(offset/3.5))


class CaptureTests(unittest.TestCase):
    def test_capture_during_setup_waits_for_bridge_attachment(self):
        sent=[]
        gate=TripletGate(lambda name,img:sent.append((name,img.frame)),started=False)
        for frame in range(10):
            for v in VIEWS:gate.submit(v,N(frame=frame))
        self.assertEqual(sent,[])
        self.assertLessEqual(len(gate.pending),3)
        gate.start()
        self.assertEqual(sent,[(v,9) for v in VIEWS])
        for v in VIEWS:gate.done(v,9)
        self.assertIsNone(gate.active)

    def test_old_independent_drops_can_leave_no_shared_bundle(self):
        old=FrameBundle()
        old.publish('left',10,b'L');old.publish('center',11,b'C');old.publish('right',10,b'R')
        self.assertIsNone(old.after(-1,0)[1])

    def test_slow_encoder_retains_active_triplet_then_latest_complete(self):
        sent=[]
        gate=TripletGate(lambda name,img:sent.append((name,img.frame)))
        bundle=FrameBundle(gate.done)
        for view in VIEWS:gate.submit(view,N(frame=10))
        for view in ('left','center'):bundle.publish(view,10,view.encode())
        for frame in range(11,100):
            for view in VIEWS:gate.submit(view,N(frame=frame))
        self.assertEqual(sent,[(v,10) for v in VIEWS])
        self.assertLessEqual(len(gate.pending),3)
        bundle.publish('right',10,b'right')
        self.assertEqual(sent[-3:],[(v,99) for v in VIEWS])
        for view in VIEWS:bundle.publish(view,99,view.encode())
        frame,data=bundle.after(-1,0)
        self.assertEqual(frame,99)
        with zipfile.ZipFile(io.BytesIO(data)) as z:self.assertEqual(z.read('center.jpg'),b'center')
        self.assertEqual(bundle.stats()['completed'],2)

    def test_reordered_callbacks_and_close_never_mix_or_restart(self):
        sent=[]
        gate=TripletGate(lambda name,img:sent.append((name,img.frame)))
        for view,frame in [('right',2),('left',1),('center',1),('right',1)]:
            gate.submit(view,N(frame=frame))
        self.assertEqual(sent,[(v,1) for v in VIEWS])
        gate.close()
        for v in VIEWS:gate.done(v,1);gate.submit(v,N(frame=3))
        self.assertEqual(len(sent),3)


class TrafficTests(unittest.TestCase):
    def setUp(self):
        self.route=N(width=3.5,closed=False,length=3000.)
        self.lead=vehicle(1,100.,0.,'lead',35.)
        self.passer=vehicle(2,150.,-3.5)
        self.rows=[self.lead,self.passer]
        configure(self.rows,123)
        self.current={1:(10.,0.),2:(12.,-3.5)}
        self.events=[]

    def log(self,event,**details):self.events.append((event,details))

    def test_seed_replay_gap_range_and_individual_speeds(self):
        rows=[vehicle(i,i*20.,-3.5) for i in range(24)]
        copy=[vehicle(i,i*20.,-3.5) for i in range(24)]
        configure(rows,77);configure(copy,77)
        gaps=[v['traffic_gap_m'] for v in rows]
        self.assertTrue(all(5.<=g<=15. for g in gaps))
        self.assertEqual(gaps,[v['traffic_gap_m'] for v in copy])
        self.assertGreater(len(set(round(g,1) for g in gaps)),15)
        self.assertGreater(max(varied_speed(v,70.,20.) for v in rows)-
                           min(varied_speed(v,70.,20.) for v in rows),3.)
        self.assertEqual(varied_speed(self.lead,35.,20.),35.)

    def test_arrival_and_reentry_use_actual_lengths_plus_varied_bumper_gaps(self):
        rows=[vehicle(i,0.,-3.5,half=2.+i*.1) for i in range(8)]
        configure(rows,100)
        for v in rows:v['staged_intro']=True
        plan=arrival_plan(rows,500.,70.)
        for front,rear in zip(plan,plan[1:]):
            bumper=front['s']-rear['s']-front['item']['extent'].x-rear['item']['extent'].x
            self.assertAlmostEqual(bumper,rear['item']['traffic_gap_m'])
            self.assertGreaterEqual(bumper,5.);self.assertLessEqual(bumper,15.)
        release=PassingRelease(1)
        configure_releases(rows,release,{})
        self.assertGreater(max(release.headways)-min(release.headways),3.)

    def test_return_waits_until_completely_past_novice(self):
        self.passer['s']=110.
        update_merges(self.route,self.rows,self.current,self.lead,.04,True,True,self.log)
        self.assertNotIn('merge_progress',self.passer)
        self.assertEqual(self.events,[])

    def test_front_and_rear_target_lane_conflicts_block_return(self):
        for s,speed in [(155.,12.),(140.,12.),(110.,25.)]:
            other=vehicle(3,s,0.,'ambient');rows=self.rows+[other]
            current={**self.current,3:(speed,0.)}
            self.assertFalse(merge_clear(self.route,self.passer,rows,current))

    def test_clear_return_is_smooth_and_finishes_in_lane_two(self):
        offsets=[]
        for _ in range(180):
            update_merges(self.route,self.rows,self.current,self.lead,.04,True,True,self.log)
            offsets.append(self.passer['offset'])
        self.assertEqual(self.passer['merge_progress'],1.)
        self.assertEqual(offsets[-1],0.)
        self.assertTrue(all(a<=b for a,b in zip(offsets,offsets[1:])))
        self.assertLess(max(abs(b-a)/.04 for a,b in zip(offsets,offsets[1:])),.76)
        self.assertEqual([e for e,_ in self.events],['traffic_return_started','traffic_return_completed'])

    def test_pause_and_participant_manoeuvre_do_not_start_return(self):
        for driving,allow in [(False,True),(True,False)]:
            update_merges(self.route,self.rows,self.current,self.lead,.04,driving,allow,self.log)
            self.assertEqual(self.passer['offset'],-3.5)

    def test_new_obstruction_holds_lateral_target_and_recycle_resets(self):
        update_merges(self.route,self.rows,self.current,self.lead,.04,True,True,self.log)
        before=self.passer['offset']
        blocker=vehicle(3,155.,0.,'ambient')
        update_merges(self.route,self.rows+[blocker],{**self.current,3:(12.,0.)},
                      self.lead,.04,True,True,self.log)
        self.assertEqual(self.passer['offset'],before)
        reset_return(self.passer)
        self.assertEqual(self.passer['offset'],-3.5)
        self.assertEqual(self.passer['merge_progress'],0.)

    def test_one_return_at_a_time_and_multiple_seeds(self):
        for seed in range(50):
            a=vehicle(2,150.,-3.5);b=vehicle(3,190.,-3.5)
            rows=[self.lead,a,b];configure(rows,seed)
            update_merges(self.route,rows,{1:(10.,0.),2:(12.,-3.5),3:(12.,-3.5)},
                          self.lead,.04,True,True,lambda *a,**k:None)
            self.assertLessEqual(sum(v.get('merge_progress',0.)>0 for v in (a,b)),1)

    def test_ninety_second_intro_and_five_metre_target_without_alert_deadlock(self):
        self.assertEqual(lead_targets('congestion',89.99),(90.,0.))
        self.assertEqual(following_gap('congestion',90.),65.)
        self.assertEqual(following_gap('congestion',105.),5.)
        self.assertEqual(following_gap('night',45.),1.)
        with tempfile.TemporaryDirectory() as d:
            sc=NativeScenario('congestion',Path(d)/'events.jsonl')
            try:
                sc.traffic_readiness={'ready':True}
                sc.tick(89.,True,20.,5.);self.assertFalse(sc.onset)
                sc.tick(1.,True,20.,5.);self.assertFalse(sc.onset)
                sc.tick(.6,True,20.,5.);self.assertTrue(sc.onset)
            finally:sc.events.close()


if __name__=='__main__':unittest.main()
