import unittest
from vehicle_following import following_speed,imminent_contact,longitudinal,close_trial_following
class FollowingTests(unittest.TestCase):
 def test_column_slowdown_reaches_rear_trucks_in_the_same_control_cycle(self):
  from vehicle_following import convoy_limits
  ceiling,brake=convoy_limits([(0.,11.,4.234),(14.,11.,4.234),(28.,0.,4.234)])
  self.assertAlmostEqual(ceiling,5.)
  self.assertTrue(brake)
  self.assertEqual(convoy_limits([(28.,0.,4.234),(0.,11.,4.234),(14.,11.,4.234)]),(ceiling,brake))
 def test_stable_dense_column_keeps_moving_without_a_global_brake(self):
  from vehicle_following import convoy_limits
  ceiling,brake=convoy_limits([(0.,11.,4.234),(14.,11.,4.234),(28.,11.,4.234)])
  self.assertAlmostEqual(ceiling,13.5);self.assertFalse(brake)
  self.assertEqual(convoy_limits([]),(float('inf'),False))
 def test_stopped_short_gap_does_not_lock_the_whole_column(self):
  from vehicle_following import convoy_limits
  self.assertEqual(convoy_limits([(0.,0.,4.234),(10.1,0.,4.234)]),(2.5,False))
 def test_slow_rear_reentry_does_not_brake_trucks_already_ahead(self):
  from vehicle_following import convoy_limits
  members=[(0.,0.,4.234),(14.,11.,4.234),(28.,11.,4.234)]
  self.assertEqual(convoy_limits(members,28.),(float('inf'),False))
  self.assertEqual(convoy_limits(members,14.),(13.5,False))
 def test_long_reentry_gap_does_not_command_a_sudden_stop_in_front(self):
  from traffic_intro import convoy_speed
  self.assertAlmostEqual(convoy_speed(14.,12.,65.,130.),13.7)
  self.assertLessEqual(convoy_speed(5.,12.,65.,130.),5.)
 def test_right_columns_have_one_steady_cruise_and_left_does_not_wait_for_tail(self):
  from traffic_intro import large_vehicle_speed
  from passing_traffic import paced_speed
  self.assertEqual({large_vehicle_speed(lane,i,t) for lane in (1,2) for i in range(10) for t in (105,130,200,300)},{50.})
  self.assertEqual(paced_speed(25.,8.,60.),25.)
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


 def test_ego_closing_gain_slows_only_while_closing(self):
  # 2026-11-25 s1 43 s: closing on a slower leader must lower the target before the gap term does.
  base=following_speed(8.9,7.0,12.,7.,9.7);damped=following_speed(8.9,7.0,12.,7.,9.7,closing_gain=1.)
  self.assertLess(damped,base)
  # Steady following and an opening gap are unchanged.
  self.assertEqual(following_speed(7.,7.,8.,7.,9.7),following_speed(7.,7.,8.,7.,9.7,closing_gain=1.))
  self.assertEqual(following_speed(6.,7.,8.,7.,9.7),following_speed(6.,7.,8.,7.,9.7,closing_gain=1.))

 def test_closing_deadband_ignores_small_speed_wobble(self):
  self.assertEqual(following_speed(7.3,7.,8.,7.,9.7),following_speed(7.3,7.,8.,7.,9.7,closing_gain=1.,closing_deadband=.5))
  self.assertLess(following_speed(8.9,7.,12.,7.,9.7,closing_gain=1.,closing_deadband=.5),following_speed(8.9,7.,12.,7.,9.7))

 def test_smoothed_pedals_never_delay_stops_or_emergencies(self):
  from vehicle_following import smooth_longitudinal
  self.assertEqual(smooth_longitudinal(8.,25.,25.,.03,(.6,0.),True),(0.,1.,0.))
  self.assertEqual(smooth_longitudinal(8.,25.,25.,.03,(.6,0.),running=False),(0.,1.,0.))
  throttle,brake,_=smooth_longitudinal(3.,0.,0.,.03,(.4,0.))
  self.assertEqual(throttle,0.);self.assertGreater(brake,.4)

 def test_smoothed_pedals_suppress_downhill_chatter(self):
  # 2026-11-25 s1 downhill: the error flips sign every control cycle.
  from vehicle_following import smooth_longitudinal
  pedals=(0.,0.);plain=[];smooth=[]
  for i in range(30):
   v=5.7+(.05 if i%2 else -.05)
   t,b,_=longitudinal(v,5.7,5.7,1/30);plain.append(t-b)
   t,b,_=smooth_longitudinal(v,5.7,5.7,1/30,pedals);pedals=(t,b);smooth.append(t-b)
  swing=lambda xs:max(abs(xs[i+1]-xs[i]) for i in range(len(xs)-1))
  self.assertGreater(swing(plain),.1);self.assertLess(swing(smooth),.07)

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
