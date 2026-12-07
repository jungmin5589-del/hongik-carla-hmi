import ast
import copy
import math
from pathlib import Path
import unittest
from motion_link import PROFILE_SCALES, profile_scales


def conditioner():
    source=(Path(__file__).parent/'data-server-py/collector/carla_collector.py').read_text(encoding='utf-8')
    node=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=='MotionConditioner')
    ns={'DT':.04};exec(compile(ast.Module(body=[node],type_ignores=[]),'<conditioner>','exec'),ns)
    return ns['MotionConditioner'](**profile_scales('night'))


class FlatHeaveTests(unittest.TestCase):
    def test_s2_keeps_vertical_input_for_road_feel_conditioner(self):
        cond=conditioner()
        for z in [0.,.1,-.1,2.,-2.,5.,-5.,0.]:
            data=dict(acceleration=dict(x=1.,y=2.,z=z),rotation=dict(yaw=0.,roll=.1,pitch=-.2),speed_kmh=35.)
            self.assertEqual(cond(data)['acceleration']['z'],z)

    def test_s2_preserves_other_inputs_through_turns_and_stops(self):
        cond=conditioner()
        for yaw in [-180.,-90.,-12.,0.,45.,90.,179.]:
            for speed in [0.,35.]:
                original=dict(acceleration=dict(x=.8,y=-.4,z=3.),rotation=dict(yaw=yaw,roll=.1,pitch=-.2),
                              speed_kmh=speed,position=dict(x=10.,y=20.,z=.04))
                data=cond(copy.deepcopy(original))
                self.assertAlmostEqual(data['acceleration']['x'],.8)
                self.assertAlmostEqual(data['acceleration']['y'],-.4)
                for key in ['rotation','speed_kmh','position']:self.assertEqual(data[key],original[key])

    def test_s1_approved_values_unchanged(self):
        self.assertEqual(PROFILE_SCALES['congestion'],dict(surge=.6,sway=.8,heave=.7,roll=.5,roll_tau=.4,
                          pitch_down=.025,pitch_up=0.,pitch_deadband=.5,pitch_tau=1.5))
        self.assertEqual(PROFILE_SCALES['night'],dict(heave=1.))
        self.assertIsNone(profile_scales('fog'))
        self.assertIsNone(profile_scales('cargo'))


class FlatRoadTests(unittest.TestCase):
    def sample(self, lon=0., lat=0., yaw=0., t=0.):
        c,s=math.cos(math.radians(yaw)),math.sin(math.radians(yaw))
        return dict(sim_time=t,acceleration=dict(x=lon*c-lat*s,y=lon*s+lat*c,z=5.),
                    rotation=dict(yaw=yaw,roll=4.,pitch=-7.,pitch_cue=-.1),
                    position=dict(x=10.,y=20.,z=.2),speed_kmh=35.,
                    angular_velocity=dict(x=3.,y=-2.,z=8.))

    def test_flattening_does_not_mutate_raw_telemetry(self):
        from s2_flat_road import S2FlatRoad
        original=self.sample();saved=copy.deepcopy(original)
        out=S2FlatRoad()(original)
        self.assertEqual(original,saved)
        self.assertEqual(out['acceleration']['z'],9.81)
        self.assertEqual([out['rotation'][k] for k in ('roll','pitch','pitch_cue')],[0.,0.,0.])
        for k in ('position','speed_kmh','angular_velocity'):self.assertEqual(out[k],original[k])
        self.assertEqual(out['rotation']['yaw'],original['rotation']['yaw'])

    def test_short_horizontal_bump_is_strongly_attenuated(self):
        from s2_flat_road import S2FlatRoad
        cond=S2FlatRoad();cond(self.sample())
        out=cond(self.sample(lon=4.,lat=-3.,t=.04))['acceleration']
        self.assertLess(abs(out['x']),.45);self.assertLess(abs(out['y']),.34)
        self.assertGreater(out['x'],0.);self.assertLess(out['y'],0.)

    def test_sustained_acceleration_and_corner_are_preserved(self):
        from s2_flat_road import S2FlatRoad
        for yaw in [-180.,-90.,0.,45.,179.]:
            cond=S2FlatRoad()
            for i in range(150):out=cond(self.sample(1.5,-1.2,yaw,i*.04))
            c,s=math.cos(math.radians(yaw)),math.sin(math.radians(yaw));a=out['acceleration']
            self.assertAlmostEqual(a['x']*c+a['y']*s,1.5,places=6)
            self.assertAlmostEqual(-a['x']*s+a['y']*c,-1.2,places=6)

    def test_heading_wrap_does_not_create_horizontal_impulse(self):
        from s2_flat_road import S2FlatRoad
        cond=S2FlatRoad()
        for i in range(150):cond(self.sample(1.,.5,179.,i*.04))
        for i,yaw in enumerate([179.9,-179.9,-179.]):
            out=cond(self.sample(1.,.5,yaw,6.+i*.04));a=out['acceleration']
            c,s=math.cos(math.radians(yaw)),math.sin(math.radians(yaw))
            self.assertAlmostEqual(a['x']*c+a['y']*s,1.,places=6)
            self.assertAlmostEqual(-a['x']*s+a['y']*c,.5,places=6)

    def test_new_instance_resets_and_long_gap_cannot_jump(self):
        from s2_flat_road import S2FlatRoad
        cond=S2FlatRoad();cond(self.sample(t=0.))
        out=cond(self.sample(lon=4.,t=20.))
        self.assertLess(out['acceleration']['x'],1.0)
        self.assertEqual(S2FlatRoad()(self.sample())['acceleration']['x'],0.)

    def test_reattach_clears_s2_hook_for_s1_and_other_profiles(self):
        from motion_link import MotionLink
        from types import SimpleNamespace
        from unittest.mock import patch
        calls=[]
        def run(world,ego,background=False,spike_guard=False,scales=None,sample_transform=None):
            calls.append(sample_transform)
        link=MotionLink.__new__(MotionLink)
        link.collector=SimpleNamespace(run_collector=run,detach_collector=lambda **k:None)
        link.ws=SimpleNamespace(publish_event=lambda *a,**k:None)
        link.udp=SimpleNamespace(send_fail_count=0)
        link.status=dict(attached=False,motion_profile='A')
        with patch.dict('os.environ',{'HONGIK_MOTION_PROFILE_SCALES':'1'}):
            for profile in ('night','congestion','fog','night'):
                link.attach(None,SimpleNamespace(id=1),profile)
        from s2_flat_road import S2FlatRoad
        self.assertIsInstance(calls[0],S2FlatRoad);self.assertIsNone(calls[1]);self.assertIsNone(calls[2])
        self.assertIsInstance(calls[3],S2FlatRoad);self.assertIsNot(calls[0],calls[3])
        with patch.dict('os.environ',{'HONGIK_MOTION_PROFILE_SCALES':'0'}):
            link.attach(None,SimpleNamespace(id=1),'night')
        self.assertIsNone(calls[-1]);self.assertFalse(link.status['s2_road_feel']['enabled'])


class RoadFeelTests(unittest.TestCase):
    def sample(self,t=0.,z=0.,roll=0.):
        return dict(sim_time=t,acceleration=dict(x=1.,y=-.6,z=z),
                    rotation=dict(yaw=0.,roll=roll,pitch=-3.))

    def test_sustained_horizontal_gain_is_ten_percent(self):
        from s2_road_feel import S2RoadFeel
        cond=S2RoadFeel()
        for i in range(150):out=cond(self.sample(i*.04))
        self.assertAlmostEqual(out['acceleration']['x'],1.1,places=6)
        self.assertAlmostEqual(out['acceleration']['y'],-.66,places=6)

    def test_road_input_returns_at_seventy_five_percent_both_signs(self):
        from s2_road_feel import S2RoadFeel
        for sign in (-1,1):
            cond=S2RoadFeel()
            for i in range(150):out=cond(self.sample(i*.04,sign*2.,sign*3.))
            self.assertAlmostEqual(out['acceleration']['z']-9.81,sign*1.5,places=6)
            self.assertAlmostEqual(out['rotation']['roll'],sign*2.25,places=6)
            self.assertEqual(out['rotation']['pitch_cue'],0.)

    def test_weak_road_ripple_is_nonzero_and_smaller_than_raw(self):
        from s2_road_feel import S2RoadFeel
        cond=S2RoadFeel();out=[]
        for i in range(150):
            value=.2*math.sin(2*math.pi*2*i*.04)
            out.append(cond(self.sample(i*.04,value))['acceleration']['z']-9.81)
        self.assertGreater(max(out),.05);self.assertLess(max(out),.15)
        self.assertLess(min(out),-.05)

    def test_calm_preset_stays_available_and_unmodified(self):
        from s2_flat_road import S2FlatRoad
        cond=S2FlatRoad();out=cond(self.sample(z=3.,roll=4.))
        self.assertEqual(out['acceleration']['z'],9.81)
        self.assertEqual(out['rotation']['roll'],0.)
        self.assertEqual(cond.ACCEL_TAU,.35)

    def test_new_filter_is_faster_but_does_not_pass_a_bump_unfiltered(self):
        from s2_flat_road import S2FlatRoad
        from s2_road_feel import S2RoadFeel
        soft=S2FlatRoad()(self.sample())['acceleration']['x']
        new=S2RoadFeel()(self.sample())['acceleration']['x']
        self.assertGreater(new,soft);self.assertLess(new,.3)

    def test_data_is_not_mutated_and_new_trial_starts_clean(self):
        from s2_road_feel import S2RoadFeel
        d=self.sample(z=1.,roll=2.);saved=copy.deepcopy(d)
        cond=S2RoadFeel();first=cond(d);cond(self.sample(.04,2.,3.))
        self.assertEqual(d,saved)
        self.assertEqual(S2RoadFeel()(d),first)


if __name__=='__main__':unittest.main()
