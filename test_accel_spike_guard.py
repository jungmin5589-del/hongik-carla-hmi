import os,sys,unittest
from motion_link import data_server,spike_guard_enabled
sys.path.insert(0,str(data_server()/'collector'))

def guard_cls():
    # Import only the class: the collector module itself needs carla.
    src=(data_server()/'collector'/'carla_collector.py').read_text(encoding='utf-8')
    start=src.index('class AccelSpikeGuard');end=src.index('# ──',start)
    ns={'DT':.04};exec(src[start:end],ns);return ns['AccelSpikeGuard']

def run(values,axis='z'):
    g=guard_cls()();out=[]
    for v in values:
        a={'x':0.,'y':0.,'z':0.};a[axis]=v;out.append(round(g(a)[axis],3))
    return out

class SpikeGuardTests(unittest.TestCase):
    def test_single_sample_spike_is_removed(self):
        self.assertEqual(run([0,0,2.3,0,0]),[0,0,0,0,0])
    def test_smooth_change_passes_without_delay(self):
        ramp=[i*.3 for i in range(10)]
        self.assertEqual(run(ramp),[round(v,3) for v in ramp])
    def test_real_step_is_accepted_after_one_sample(self):
        self.assertEqual(run([0,0,-4,-4,-4]),[0,0,0,-4,-4])
    def test_alternating_jitter_is_suppressed_without_freezing(self):
        out=run([0]+[3,-3]*6,axis='x')
        self.assertLessEqual(max(abs(v) for v in out),1.0+1e-9)
    def test_sustained_alternation_stays_centred(self):
        out=run([0]+[3,-3]*10,axis='x')
        self.assertLessEqual(max(abs(v) for v in out[4:]),.5)
    def test_s1_conditioner_scales_body_axes_and_keeps_heave_offset(self):
        import math
        src=(data_server()/'collector'/'carla_collector.py').read_text(encoding='utf-8')
        start=src.index('class AccelSpikeGuard');end=src.index('# ──',start)
        ns={'DT':.04};exec(src[start:end],ns)
        from motion_link import PROFILE_SCALES
        c=ns['MotionConditioner'](**PROFILE_SCALES['congestion'])
        # heading 90 deg: world +y is forward
        d=c(dict(acceleration=dict(x=0.,y=2.,z=0.),rotation=dict(roll=2.,pitch=0.,yaw=90.)))
        self.assertAlmostEqual(d['acceleration']['y'],1.2,places=6);self.assertAlmostEqual(d['acceleration']['x'],0.,places=6)
        self.assertEqual(d['acceleration']['z'],0.)   # zero vertical accel -> same heave baseline
        self.assertAlmostEqual(d['rotation']['roll'],1.)
        d=c(dict(acceleration=dict(x=0.,y=0.,z=0.),rotation=dict(roll=0.,pitch=0.,yaw=90.)))
        self.assertGreater(d['rotation']['roll'],.8)  # camber change is smoothed, not stepped
    def test_s1_downhill_gives_smoothed_nose_down_pitch_cue(self):
        src=(data_server()/'collector'/'carla_collector.py').read_text(encoding='utf-8')
        start=src.index('class AccelSpikeGuard');end=src.index('# ──',start)
        ns={'DT':.04};exec(src[start:end],ns)
        from motion_link import PROFILE_SCALES
        c=ns['MotionConditioner'](**PROFILE_SCALES['congestion'])
        f=lambda p:c(dict(acceleration=dict(x=0.,y=0.,z=0.),rotation=dict(roll=0.,pitch=p,yaw=0.)))['rotation']['pitch_cue']
        self.assertEqual(f(0.),0.)
        self.assertEqual(f(.4),0.)               # flat-road suspension pitch stays inside the deadband
        first=f(-3.4);self.assertLessEqual(first,0.);self.assertGreater(first,-.01)   # smoothed, no step
        for _ in range(200):cue=f(-3.4)          # 6% downhill held for 8 s
        self.assertAlmostEqual(cue,-.025*(3.4-.5),places=3)
        self.assertGreater(cue,-.1)              # inside profile A PITCH_LIMIT
        for _ in range(200):up=f(3.4)
        self.assertEqual(up,0.)                  # uphill unchanged (pitch_up=0)
    def test_downhill_pitch_switch(self):
        from motion_link import profile_scales
        old=os.environ.pop('HONGIK_MOTION_DOWNHILL_PITCH',None)
        try:
            self.assertIn('pitch_down',profile_scales('congestion'))
            os.environ['HONGIK_MOTION_DOWNHILL_PITCH']='0'
            s=profile_scales('congestion');self.assertNotIn('pitch_down',s);self.assertEqual(s['surge'],.6)
        finally:
            os.environ.pop('HONGIK_MOTION_DOWNHILL_PITCH',None)
            if old is not None:os.environ['HONGIK_MOTION_DOWNHILL_PITCH']=old
    def test_scenario_scales_are_switchable(self):
        from motion_link import profile_scales
        old=os.environ.pop('HONGIK_MOTION_PROFILE_SCALES',None)
        try:
            self.assertIsNotNone(profile_scales('congestion'));self.assertEqual(profile_scales('night'),{'heave':0.0});self.assertIsNone(profile_scales('cargo'))
            os.environ['HONGIK_MOTION_PROFILE_SCALES']='0';self.assertIsNone(profile_scales('congestion'))
        finally:
            os.environ.pop('HONGIK_MOTION_PROFILE_SCALES',None)
            if old is not None:os.environ['HONGIK_MOTION_PROFILE_SCALES']=old
    def test_profiles(self):
        old=os.environ.pop('HONGIK_MOTION_SPIKE_GUARD',None)
        try:
            self.assertTrue(spike_guard_enabled('congestion'));self.assertTrue(spike_guard_enabled('night'))
            self.assertFalse(spike_guard_enabled('cargo'))
            os.environ['HONGIK_MOTION_SPIKE_GUARD']='0';self.assertFalse(spike_guard_enabled('congestion'))
            os.environ['HONGIK_MOTION_SPIKE_GUARD']='1';self.assertTrue(spike_guard_enabled('cargo'))
        finally:
            os.environ.pop('HONGIK_MOTION_SPIKE_GUARD',None)
            if old is not None:os.environ['HONGIK_MOTION_SPIKE_GUARD']=old

if __name__=='__main__':unittest.main()
