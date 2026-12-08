import unittest,tempfile
from pathlib import Path
from native_carla import NativeScenario
from traffic_intro import lead_targets,following_gap,truck_formation,intro_seconds,intro_gap,cruise_speed
class IntroTests(unittest.TestCase):
 def test_profile_intro_then_continuous_change(self):
  for profile in ('congestion','night'):
   onset=intro_seconds(profile);speed=cruise_speed(profile)
   self.assertEqual(lead_targets(profile,0),(speed,0.))
   self.assertEqual(lead_targets(profile,onset-.001),(speed,0.))
   self.assertEqual(following_gap(profile,onset-.001),intro_gap(profile))
   self.assertLess(abs(lead_targets(profile,onset+.001)[1]),.00001)
   for t in (30,40,45,50,55,60,65,70,75,90):
    before=lead_targets(profile,t-.001);after=lead_targets(profile,t+.001)
    self.assertLess(abs(before[0]-after[0]),.015);self.assertLess(abs(before[1]-after[1]),.01)
  self.assertEqual(following_gap('congestion',60),65.)
  self.assertEqual(following_gap('congestion',105),10.)
  self.assertEqual(following_gap('night',45),8.)
  self.assertEqual(cruise_speed('congestion',True),35.)
 def test_pausing_does_not_advance_onset(self):
  with tempfile.TemporaryDirectory() as d:
   for profile in ('congestion','night'):
    sc=NativeScenario(profile,Path(d)/(profile+'.jsonl'))
    try:
     self.assertEqual(sc.desired_gap,intro_gap(profile))
     sc.tick(sc.ONSET_SECONDS-.1,True,35,24);self.assertFalse(sc.onset)
     sc.tick(50,False,0,24);self.assertFalse(sc.onset)
     sc.tick(.2,True,35,24)
     if profile=='night':
      self.assertFalse(sc.onset);self.assertAlmostEqual(sc.traffic_started_at,30.1)
      sc.tick(59.9,True,35,24);self.assertFalse(sc.onset)
      sc.tick(50,False,0,24);self.assertFalse(sc.onset)
      sc.tick(.2,True,35,24);self.assertTrue(sc.onset);self.assertAlmostEqual(sc.onset_elapsed,90.2)
     else:
      self.assertFalse(sc.onset)
      sc.tick(10.,True,30,13.);self.assertFalse(sc.onset)
      sc.tick(.8,True,20,1.5);self.assertFalse(sc.onset)
      sc.tick(20.,False,0,1.5);self.assertFalse(sc.onset)
      sc.tick(.2,True,25,13.);self.assertFalse(sc.onset)
      sc.tick(1.,True,20,1.5);self.assertFalse(sc.onset)
      sc.tick(.6,True,20,1.5);self.assertTrue(sc.onset)
      at=sc.onset_elapsed;sc.tick(3.,True,20,12.);self.assertTrue(sc.onset);self.assertEqual(sc.onset_elapsed,at)
    finally:sc.events.close()
 def test_s2_alert_waits_a_minute_after_stimulus_without_delaying_motion(self):
  with tempfile.TemporaryDirectory() as d:
   sc=NativeScenario('night',Path(d)/'delayed.jsonl')
   try:
    sc.tick(30.,True,35.,24.);self.assertEqual(sc.traffic_started_at,30.)
    sc.tick(20.,True,35.,5.);self.assertFalse(sc.onset)
    self.assertNotEqual(lead_targets('night',50.)[1],0.)
    sc.tick(39.9,True,35.,2.);self.assertFalse(sc.onset)
    sc.tick(.1,True,35.,2.);self.assertTrue(sc.onset)
    self.assertAlmostEqual(sc.onset_elapsed,90.)
    sc.tick(20.,True,35.,2.);self.assertEqual(sc.onset_elapsed,90.)
   finally:sc.events.close()

 def test_s1_has_no_alert_before_ninety_seconds_even_if_already_close(self):
  with tempfile.TemporaryDirectory() as d:
   sc=NativeScenario('congestion',Path(d)/'close.jsonl')
   try:
    sc.tick(89.9,True,90.,1.);self.assertFalse(sc.onset)
    sc.tick(20.,False,0.,1.);self.assertEqual(sc.elapsed,89.9)
    sc.tick(.2,True,30.,13.);self.assertFalse(sc.onset)
    sc.tick(1.4,True,30.,1.);self.assertFalse(sc.onset)
    sc.tick(.2,True,30.,1.);self.assertTrue(sc.onset)
   finally:sc.events.close()
 def test_close_leader_alone_does_not_alert_before_surrounding_traffic_arrives(self):
  with tempfile.TemporaryDirectory() as d:
   sc=NativeScenario('congestion',Path(d)/'arrival.jsonl')
   try:
    sc.traffic_readiness={'ready':False}
    sc.tick(110.,True,20.,5.);self.assertFalse(sc.onset)
    self.assertEqual(sc.close_following_s,0.)
    sc.traffic_readiness={'ready':True}
    sc.tick(1.,True,20.,1.5);self.assertFalse(sc.onset)
    sc.tick(.6,True,20.,1.5);self.assertTrue(sc.onset)
   finally:sc.events.close()
 def test_truck_columns_keep_spacing_through_transition(self):
  for t in range(90):
   positions=[truck_formation(x,t) for x in (-13.,2.,17.)]
   self.assertAlmostEqual(positions[1]-positions[0],15.)
   self.assertAlmostEqual(positions[2]-positions[1],15.)
 def test_stagger_is_longitudinal_and_keeps_each_column_spacing(self):
  for t in (0,29,30,35,45,90):
   a=[truck_formation(x,t,1) for x in (-13.,2.,17.)]
   b=[truck_formation(x,t,2) for x in (-13.,2.,17.)]
   for left,right in zip(a,b):self.assertAlmostEqual(right-left,6.)
   for column in (a,b):self.assertTrue(all(y-x>=14.99 for x,y in zip(column,column[1:])))
if __name__=='__main__':unittest.main()

class AmbientTrafficTests(unittest.TestCase):
 def test_starts_clear_of_staged_fleets_with_varied_relative_speeds(self):
  from traffic_intro import AMBIENT_TRAFFIC,fast_positions,large_vehicle_positions
  self.assertEqual(len(AMBIENT_TRAFFIC),6)
  for relative,lane,speed in AMBIENT_TRAFFIC:
   occupied=fast_positions() if lane==-1 else large_vehicle_positions(lane)
   self.assertGreaterEqual(min(abs(relative-s) for s in occupied),9.)
   self.assertGreaterEqual(abs(relative),17.)
   self.assertNotEqual(speed,cruise_speed('congestion'))
   self.assertLessEqual(abs(speed-cruise_speed('congestion')),6.)
  for lane in (-1,1,2):
   cars=[s for s,l,v in AMBIENT_TRAFFIC if l==lane]
   self.assertTrue(any(s<0 for s in cars) and any(s>0 for s in cars))
