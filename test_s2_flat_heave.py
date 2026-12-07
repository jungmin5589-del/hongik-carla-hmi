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
    def test_s2_removes_both_directions_of_vertical_input(self):
        cond=conditioner()
        for z in [0.,.1,-.1,2.,-2.,5.,-5.,0.]:
            data=dict(acceleration=dict(x=1.,y=2.,z=z),rotation=dict(yaw=0.,roll=.1,pitch=-.2),speed_kmh=35.)
            self.assertEqual(cond(data)['acceleration']['z'],0.)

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
        self.assertEqual(PROFILE_SCALES['night'],dict(heave=0.))
        self.assertIsNone(profile_scales('fog'))
        self.assertIsNone(profile_scales('cargo'))


if __name__=='__main__':unittest.main()
