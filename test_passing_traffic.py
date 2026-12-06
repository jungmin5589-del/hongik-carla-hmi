import unittest
from passing_traffic import advance_passing
class PassingTests(unittest.TestCase):
    def test_slow_control_cycle_still_advances_at_90kph(self):
        self.assertAlmostEqual(advance_passing(100,100,90,.6,24),115.)
    def test_continuous_stream_stays_beside_ego_for_five_minutes(self):
        ego=100.;cars=[ego-65+i*13 for i in range(24)]
        for _ in range(600):
            ego+=30/3.6*.5;cars=[advance_passing(s,ego,90,.5,24) for s in cars]
            self.assertTrue(any(0<s-ego<20 for s in cars))
            self.assertTrue(all(-80<=s-ego<232 for s in cars))
    def test_far_behind_vehicles_rejoin_the_stream(self):
        s=advance_passing(-1000,500,90,.5,24);self.assertTrue(420<=s<732)


class PhysicalPassingTests(unittest.TestCase):
    def test_visible_traffic_is_never_repositioned(self):
        from passing_traffic import recycle_destination
        for relative in (-100.,-20.,0.,20.,100.,232.):
            self.assertIsNone(recycle_destination(100+relative,100,24,[]))

    def test_forward_exit_recycles_behind_preserving_overshoot(self):
        from passing_traffic import recycle_destination
        self.assertAlmostEqual(recycle_destination(333.,100.,24,[]),21.)

    def test_occupied_rear_slot_defers_recycle(self):
        from passing_traffic import recycle_destination
        self.assertIsNone(recycle_destination(333.,100.,24,[25.]))


class ReleaseTests(unittest.TestCase):
    def test_dense_flow_opens_a_window_only_once_per_requested_merge(self):
        from passing_traffic import PassingRelease,paced_speed
        flow=PassingRelease(1,batch=0)
        for actor in range(40):
            self.assertEqual(flow.destination(500.,100.,[],-35.,17.2),-60.)
            flow.released(actor)
        flow.request_opening(('session',23.))
        self.assertIsNone(flow.destination(500.,100.,[],-35.,17.2))
        self.assertEqual(flow.destination(500.,100.,[],160.,17.2),-60.)
        flow.released(41)
        flow.request_opening(('session',23.))
        self.assertEqual(flow.destination(500.,100.,[],-35.,17.2),-60.)
        self.assertLessEqual(paced_speed(10.,25.,30.),10.)
        self.assertGreaterEqual(paced_speed(25.,25.,65.),24.)

    def test_nearby_cars_are_never_repositioned(self):
        from passing_traffic import PassingRelease
        flow=PassingRelease(1)
        for relative in (-200.,-20.,0.,150.,320.):
            self.assertIsNone(flow.destination(100.+relative,100.,[],500.,17.2))
        self.assertEqual(flow.destination(421.,100.,[],500.,17.2),-60.)

    def test_slot_occupancy_and_platoon_opening_follow_actual_distance(self):
        from passing_traffic import PassingRelease
        flow=PassingRelease(1)
        self.assertIsNone(flow.destination(500.,100.,[-55.],500.,17.2))
        self.assertIsNone(flow.destination(500.,100.,[],-50.,17.2))
        self.assertEqual(flow.destination(500.,100.,[],-40.,17.2),-60.)
        for actor in range(12):flow.released(actor)
        self.assertIsNone(flow.destination(500.,100.,[],149.,17.2))
        self.assertEqual(flow.destination(500.,100.,[],150.,17.2),-60.)
        flow.released(22)
        self.assertEqual(flow.count,13);self.assertEqual(flow.last_id,22)

    def test_opening_scales_with_closing_speed_instead_of_being_long_at_bends(self):
        from passing_traffic import PassingRelease
        flow=PassingRelease(1)
        for actor in range(12):flow.released(actor)
        self.assertEqual(flow.destination(500.,100.,[],50.,2.),-60.)
        self.assertIsNone(flow.destination(500.,100.,[],50.,25.))
        self.assertEqual(flow.destination(500.,100.,[],228.,25.),-60.)


    def test_longest_waiting_car_gets_the_entry_slot(self):
        from passing_traffic import PassingRelease
        flow=PassingRelease(1)
        positions={1:600.,2:340.,3:900.}
        self.assertEqual(flow.candidate(positions,100.),3)
        positions[3]=-60.
        self.assertEqual(flow.candidate(positions,100.),1)
        positions[1]=-60.
        self.assertIsNone(flow.candidate(positions,100.))

    def test_fixed_pool_has_no_starved_car_or_long_vanishing_interval(self):
        from passing_traffic import PassingRelease
        from traffic_intro import fast_positions,passing_speed,FAST_FRONT,FAST_REAR,FAST_HEADWAYS,FAST_COUNT
        ego=100.;positions={i:ego+s for i,s in enumerate(fast_positions())}
        flow=PassingRelease(0,front=FAST_FRONT,rear=FAST_REAR,batch=20,headways=FAST_HEADWAYS,slot_clearance=17.)
        counts={i:0 for i in positions};empty=max_empty=0.
        for step in range(6000):
            t=step*.05;ego+=30/3.6*.05
            positions={i:s+passing_speed(i,t)/3.6*.05 for i,s in positions.items()}
            actor=flow.candidate(positions,ego)
            if actor is not None:
                dest=flow.destination(positions[actor],ego,[s for i,s in positions.items() if i!=actor],positions[flow.last_id],61/3.6)
                if dest is not None:positions[actor]=dest;flow.released(actor);counts[actor]+=1
            if t>30.:
                empty=empty+.05 if not any(-30.<s-ego<100. for s in positions.values()) else 0.
                max_empty=max(max_empty,empty)
            self.assertLess(max(positions.values())-ego,1500.)
        self.assertGreaterEqual(min(counts.values()),5)
        self.assertEqual(len(positions),FAST_COUNT)
        self.assertLess(max_empty,6.,'Only brief physical passing windows may interrupt nearby traffic')


    def test_dense_background_convoy_does_not_open_a_large_reentry_slot(self):
        from passing_traffic import PassingRelease
        flow=PassingRelease(1,front=95.,rear=45.,batch=0,headways=(14.,),slot_clearance=14.)
        self.assertIsNone(flow.destination(300.,100.,[68.],70.,10.))
        self.assertEqual(flow.destination(300.,100.,[69.5],70.,10.),55.)
        from vehicle_following import following_speed,imminent_contact
        speed=50./3.6
        self.assertAlmostEqual(following_speed(speed,speed,8.,5.,speed),speed)
        self.assertTrue(imminent_contact(speed,0.,5.))
