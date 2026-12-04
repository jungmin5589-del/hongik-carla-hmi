import unittest
from vehicle_following import following_speed,imminent_contact,longitudinal,close_trial_following
class FollowingTests(unittest.TestCase):
 def test_one_meter_stimulus_tracks_a_moving_leader_without_forced_stop(self):
  for profile in ('congestion','night'):
   p=close_trial_following(profile)
   self.assertAlmostEqual(following_speed(8.,8.,1.,1.,10.,**p),8.)
   self.assertEqual(following_speed(8.,0.,.3,1.,10.,**p),0.)
   self.assertTrue(imminent_contact(8.,0.,1.,minimum_gap=.4,horizon=.4))
   self.assertFalse(imminent_contact(8.,8.,1.,minimum_gap=.4,horizon=.4))
  self.assertEqual(close_trial_following('congestion',True),{})
  self.assertEqual(close_trial_following('fog'),{})
  self.assertEqual(following_speed(8.,8.,1.,1.,10.),0.)

 def test_stopped_leader_demands_braking_before_contact(self):
  self.assertLess(following_speed(10.,0.,10.,7.,10.),7.)
  self.assertTrue(imminent_contact(10.,0.,10.))
 def test_closing_gap_never_raises_target_above_braking_bound(self):
  values=[following_speed(15.,5.,gap,7.,25.) for gap in (2.,4.,8.,16.,40.)]
  self.assertEqual(values,sorted(values));self.assertEqual(values[0],0.)
 def test_emergency_and_pause_override_positive_acceleration(self):
  self.assertEqual(longitudinal(8.,25.,25.,.1,True),(0.,1.,0.))
  self.assertEqual(longitudinal(8.,25.,25.,.1,running=False),(0.,1.,0.))
 def test_overspeed_uses_brake_instead_of_old_integral(self):
  throttle,brake,_=longitudinal(12.,8.,8.,.1)
  self.assertEqual(throttle,0.);self.assertGreater(brake,0.)
 def test_departure_acceleration_is_limited(self):
  self.assertLessEqual(longitudinal(0.,25.,0.,.1)[2],.16+.0001)

 def test_paused_alignment_time_does_not_count_as_driving_delay(self):
  from vehicle_following import driving_step
  self.assertEqual(driving_step(1.,8.,False,True),0.)
  self.assertAlmostEqual(driving_step(8.,8.1,True,True),.1)
  self.assertEqual(driving_step(8.,9.,True,True),1.)

 def test_small_comfort_deceleration_never_applies_positive_throttle(self):
  throttle,brake,_=longitudinal(8.,7.88,8.,.1)
  self.assertEqual(throttle,0.);self.assertGreater(brake,0.)


class TrialDeadlineTests(unittest.TestCase):
    def test_no_deadline_stop_while_request_is_queued_waiting_or_overtaking(self):
        from vehicle_following import trial_stop_due
        for elapsed in (299.,300.,310.,350.):
            self.assertFalse(trial_stop_due(elapsed,'idle','queued'))
            self.assertFalse(trial_stop_due(elapsed,'managed','applying'))
            self.assertFalse(trial_stop_due(elapsed,'managed','observing'))
        self.assertTrue(trial_stop_due(300.,'idle','idle'))
        self.assertTrue(trial_stop_due(310.,'stopping','stopping'))
        self.assertTrue(trial_stop_due(200.,'complete','complete'))
        self.assertFalse(trial_stop_due(299.,'idle','idle'))
