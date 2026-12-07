import unittest
from types import SimpleNamespace as N
from ego_traffic_signals import EgoTrafficSignals, cap_command
from s2_lead_flow import configure_signal_behavior, LeadRegroup
from vehicle_following import following_speed, close_trial_following, longitudinal


class Route:
    closed=False
    length=1000.
    width=3.5
    lane_offsets=(-3.5,0.)
    def __init__(self,junctions=()):
        self._arc_scalar=tuple(range(0,1001,2))
        self.waypoints=[N(is_junction=any(a<=s<=b for a,b in junctions)) for s in self._arc_scalar]
    def project(self,xy,previous=None):return xy[0],abs(xy[1])
    def sample(self,s):return (s,0.,0.),0.


class Light:
    def __init__(self,i,x,state='Red'):
        self.id=i;self.state=state;self.x=x
    def get_state(self):return self.state
    def get_stop_waypoints(self):
        return [N(transform=N(location=N(x=self.x,y=y,z=0.),rotation=N(yaw=0.)),
                  road_id=self.id,lane_id=-1 if y else -2) for y in (-3.5,0.)]


class LeadPolicyTests(unittest.TestCase):
    def setUp(self):
        self.route=Route()
        self.ego=EgoTrafficSignals(self.route,[Light(i,60.+i*120.) for i in range(6)])
        self.lead=self.ego.independent_copy(lambda *a,**k:None)

    def test_only_lead_gets_replayable_mixed_policies(self):
        a=configure_signal_behavior(self.lead,123,lambda *a,**k:None)
        other=self.ego.independent_copy(lambda *a,**k:None)
        b=configure_signal_behavior(other,123,lambda *a,**k:None)
        self.assertEqual(a,b)
        self.assertEqual(sum(v['behavior']=='normal' for v in a.values()),3)
        self.assertEqual(sum(v['behavior']=='late_stop' for v in a.values()),2)
        self.assertEqual(sum(v['behavior']=='miss' for v in a.values()),1)
        self.assertTrue(all('behavior' not in stop for stop in self.ego.stops))

    def test_deliberate_miss_requires_nearby_clear_regroup_point(self):
        regroup=N(choose_goal=lambda s,speed:s+100. if s<200. else s+40.)
        for seed in range(30):
            copy=self.ego.independent_copy(lambda *a,**k:None)
            policies=configure_signal_behavior(copy,seed,lambda *a,**k:None,regroup)
            self.assertNotEqual(policies[0]['behavior'],'miss')
            self.assertNotEqual(policies[1]['behavior'],'miss')
            self.assertEqual(sum(p['behavior']=='miss' for p in policies.values()),1)

    def test_missed_signal_does_not_disable_ego_red_stop(self):
        for stop in self.lead.stops:
            stop.update(behavior='miss',ignore_signal=True)
        self.assertIsNone(self.lead.update(10.,0.,0.,8.,2.)['max_speed_mps'])
        self.assertIsNotNone(self.ego.update(10.,0.,0.,8.,2.)['max_speed_mps'])
        self.assertIsNone(self.lead.stop_latch)
        self.assertIsNotNone(self.ego.stop_latch)

    def test_late_stop_allows_small_overrun_then_holds_and_logs_true_line_crossing(self):
        logs=[];self.lead.log=lambda e,**d:logs.append((e,d))
        for stop in self.lead.stops:stop.update(behavior='late_stop',stop_offset_m=3.2)
        self.lead.update(57.,0.,0.,3.,2.)
        result=self.lead.update(59.2,0.,0.,0.,2.)
        self.assertTrue(result['hold'])
        self.assertAlmostEqual(result['distance_m'],-1.2)
        self.assertTrue(next(d for e,d in logs if e=='ego_signal_line_crossed')['red_crossing'])
        # Independent ego cache retains the real stop line.
        self.assertEqual(self.ego.stops[0].get('stop_offset_m',0.),0.)

    def test_yellow_commit_and_latches_are_independent_between_vehicles(self):
        self.lead.update(56.,0.,0.,0.,2.)
        self.assertIsNotNone(self.lead.stop_latch)
        self.assertIsNone(self.ego.stop_latch)
        self.assertIsNone(self.ego.watch)


class RegroupTests(unittest.TestCase):
    def setUp(self):
        self.logs=[]
        self.route=Route(((100.,130.),(230.,255.)))
        self.flow=LeadRegroup(self.route,lambda e,**d:self.logs.append((e,d)))
        self.red=dict(max_speed_mps=0.,state='Red')

    def test_plan_is_beyond_junction_with_room_to_brake(self):
        d=self.flow.update(110.,70.,9.,0.,4.,1.,self.red)
        self.assertTrue(d['active'])
        self.assertGreater(d['goal_s'],142.)
        self.assertTrue(self.flow.clear_segment(d['goal_s']))
        self.assertGreaterEqual(d['goal_s']-110.,9.*9./5.+9.*.75+4.)

    def test_rolls_instead_of_holding_until_ego_catches_up(self):
        d=self.flow.update(110.,70.,9.,0.,4.,1.,self.red)
        goal=d['goal_s']
        held=self.flow.update(goal,70.,0.,0.,4.,1.,self.red)
        self.assertFalse(held['hold'])
        self.assertAlmostEqual(held['max_speed_mps'],8./3.6)
        self.assertFalse(held['emergency'])
        released=self.flow.update(goal,goal-14.,0.,3.,4.,1.,None)
        self.assertFalse(released['active'])
        self.assertTrue(any(e=='lead_regroup_rejoined' for e,d in self.logs))


    def test_far_beyond_slowdown_point_never_creates_a_virtual_stop(self):
        self.flow.update(110.,70.,9.,0.,4.,1.,self.red)
        for s in (160.,190.,240.,280.):
            d=self.flow.update(s,70.,2.2,0.,4.,1.,self.red)
            self.assertFalse(d['hold'])
            self.assertFalse(d['emergency'])
            self.assertGreaterEqual(d['max_speed_mps'],8./3.6)

    def test_rolling_cap_cannot_override_real_stop_or_collision_limit(self):
        self.flow.update(110.,70.,9.,0.,4.,1.,self.red)
        d=self.flow.update(160.,70.,2.2,0.,4.,1.,self.red)
        self.assertEqual(cap_command(0.,True,d),(0.,True))
        self.assertEqual(cap_command(0.,False,d),(0.,False))

    def test_no_regroup_for_ordinary_gap_or_non_signal_separation(self):
        self.assertFalse(self.flow.update(40.,20.,10.,8.,4.,1.,self.red)['active'])
        self.assertFalse(self.flow.update(200.,20.,10.,8.,4.,1.,None)['active'])

    def test_participant_action_cancels_wait_without_overriding_other_caps(self):
        self.flow.update(110.,70.,9.,0.,4.,1.,self.red)
        d=self.flow.update(150.,70.,0.,0.,4.,1.,self.red,allow=False)
        self.assertFalse(d['active'])
        self.assertEqual(cap_command(0.,True,d),(0.,True))

    def test_no_junction_or_unmapped_wait_location_is_invented(self):
        c=LeadRegroup(Route(((0.,1000.),)),lambda *a,**k:None)
        d=c.update(110.,70.,9.,0.,4.,1.,self.red)
        self.assertFalse(d['active']);self.assertIsNone(d['goal_s'])

    def test_pause_does_not_start_wait(self):
        d=self.flow.update(110.,70.,9.,0.,4.,1.,self.red,driving=False)
        self.assertFalse(d['active'])

    def test_two_car_offline_red_wait_and_rejoin_without_chasing_overspeed(self):
        route=Route(((50.,75.),))
        light=Light(1,50.)
        ego_signals=EgoTrafficSignals(route,[light])
        flow=LeadRegroup(route)
        es,ls,ev,lv=0.,24.,10.,10.
        ec,lc=ev,lv;max_gap=0.;gap_at_40=None
        for k in range(1500):
            t=k*.04;light.state='Red' if t<20. else 'Green'
            gap=ls-es-4.;max_gap=max(max_gap,gap)
            sig=ego_signals.update(es,0.,0.,ev,2.)
            et=following_speed(ev,lv,gap,1.,35./3.6,**close_trial_following('night'))
            et,ee=cap_command(et,False,sig)
            wait=flow.update(ls,es,lv,ev,4.,1.,sig)
            lt,le=cap_command(35./3.6,False,wait)
            ep,eb,ec=longitudinal(ev,et,ec,.04,ee,True)
            lp,lb,lc=longitudinal(lv,lt,lc,.04,le,True)
            if sig['hold']:ep,eb,ec=0.,1.,0.
            if wait['hold']:lp,lb,lc=0.,1.,0.
            ne=max(0.,ev+(3.*ep-6.*eb)*.04);nl=max(0.,lv+(3.*lp-6.*lb)*.04)
            es+=(ev+ne)*.02;ls+=(lv+nl)*.02;ev,lv=ne,nl
            self.assertGreater(ls-es-4.,0.)
            self.assertLess(et,35./3.6+.001)
            if k==1000:gap_at_40=ls-es-4.
        self.assertLess(max_gap,100.)
        self.assertLess(gap_at_40,20.)
        self.assertFalse(flow.waiting)

if __name__=='__main__':unittest.main()
