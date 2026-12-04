import unittest,math
from types import SimpleNamespace as NS
from drowsy_driver import drowsy_targets,clear_lateral_target,PERIODS
from traffic_intro import limited_offset


class LapseTests(unittest.TestCase):
    def test_sustained_crossing_and_large_late_correction_not_slow_crawl(self):
        self.assertEqual(drowsy_targets(29.9),(35.,0.))
        # Full thirteen-second holding phase stays well over the left boundary.
        for i in range(130):self.assertLess(drowsy_targets(36.+i*.1)[1],-2.2)
        self.assertGreater(drowsy_targets(55.)[1],.3)
        self.assertLess(drowsy_targets(61.)[1],-2.2)
        self.assertEqual(drowsy_targets(71.)[1],0.)
        self.assertGreater(len(set(PERIODS)),2)
        self.assertTrue(all(30.<drowsy_targets(t/10)[0]<40. for t in range(300,3000)))

    def test_motion_is_continuous_and_physical_correction_is_rate_limited(self):
        rows=[drowsy_targets(i*.02) for i in range(15001)]
        for (a,b),(c,d) in zip(rows,rows[1:]):
            self.assertLess(abs(a-c),.12);self.assertLess(abs(b-d),.025)
        self.assertAlmostEqual(limited_offset(-2.,0.,.1,rate=.85),-1.915)
        self.assertEqual(limited_offset(-2.,0.,0.,rate=.85),-2.)
        self.assertTrue(all(30.<v<40. and -2.9<=o<=.6 for v,o in rows))

    def test_horn_settles_the_lead_without_teleporting(self):
        self.assertEqual(drowsy_targets(36.,settled=True)[1],0.)
        self.assertNotEqual(limited_offset(-2.25,0.,.04,rate=.85),0.)

    def test_lead_cannot_sweep_into_an_adjacent_overtaking_vehicle(self):
        # Vehicle alongside in the left lane; a normal following ego is behind
        # the footprint and must not prevent ordinary return to lane centre.
        self.assertEqual(clear_lateral_target(-1.,-2.3,.85,[(0.,-3.5,4.5,1.)]),-1.)
        self.assertEqual(clear_lateral_target(-1.,0.,.85,[(0.,-3.5,4.5,1.)]),0.)
        self.assertEqual(clear_lateral_target(-2.,0.,.85,[(-5.8,0.,4.5,1.)]),0.)
        self.assertEqual(clear_lateral_target(0.,-2.3,.85,[(20.,-3.5,4.5,1.)]),-2.3)

    def test_two_lane_stop_does_not_reuse_four_lane_shoulder_coordinates(self):
        import carla
        from midterm_study import mapped_stop_offsets
        route=NS(sample=lambda s,off=0.:([s,off,0.],0.))
        parking=NS(id=2,lane_id=-3,lane_type=carla.LaneType.Parking,lane_width=3.5,transform=NS(location=NS(x=80.,y=3.5)),get_right_lane=lambda:None)
        anchor=NS(id=1,lane_id=-2,get_right_lane=lambda:parking)
        road=NS(get_waypoint=lambda p:anchor)
        self.assertEqual(mapped_stop_offsets(route,road,80.),(3.5,3.3,3.7))
        parking.lane_type=carla.LaneType.Sidewalk
        self.assertEqual(mapped_stop_offsets(route,road,80.),())


if __name__=='__main__':unittest.main()
