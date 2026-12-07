import math,unittest
from types import SimpleNamespace as NS
from native_alignment import actor_route_distance
from traffic_intro import lead_targets,fast_positions,FAST_CYCLE,limited_offset,large_vehicle_positions,large_vehicle_speed

class DriverStimulusTests(unittest.TestCase):
 def test_normal_intro_and_practice_stay_unchanged(self):
  for p in ('congestion','night'):
   for t in (0.,15.,29.9):self.assertEqual(lead_targets(p,t),(90. if p=='congestion' else 35.,0.))
   if p=='congestion':self.assertEqual(lead_targets(p,59.9),(90.,0.))
   for t in (0.,70.,150.):self.assertEqual(lead_targets(p,t,True),(30.,0.))
 def test_unstable_speeds_and_paths_are_bounded_and_continuous(self):
  for p in ('congestion','night'):
   rows=[lead_targets(p,t/10.) for t in range(3001)]
   self.assertGreater(max(v for v,o in rows[400:])-min(v for v,o in rows[400:]),14. if p=='congestion' else 4.)
   self.assertTrue(all(8.<v<91. for v,o in rows))
   for (v,o),(v2,o2) in zip(rows,rows[1:]):
    self.assertLess(abs(v2-v),1.1);self.assertLess(abs(o2-o),.09)
   if p=='congestion':self.assertLessEqual(max(abs(o) for v,o in rows),.71)
 def test_horn_response_cannot_snap_the_lead_sideways(self):
  self.assertEqual(limited_offset(2.2,1.6,0.),2.2)
  self.assertAlmostEqual(limited_offset(2.2,1.6,.04),2.18)
  self.assertAlmostEqual(limited_offset(1.6,2.2,.04),1.62)
 def test_distant_rear_traffic_never_uses_ego_local_window(self):
  route=NS(length=1000.,project=lambda xy,previous:(200. if previous is None else 420.,0.))
  self.assertEqual(actor_route_distance(route,[200.,0.],500.,200.),200.)
  self.assertEqual(actor_route_distance(route,[200.,0.],500.),200.)
 def test_dense_pool_fills_the_recycling_corridor(self):
  from traffic_intro import FAST_FRONT,FAST_REAR,FAST_COUNT
  rows=fast_positions();gaps=[b-a for a,b in zip(rows,rows[1:])]
  self.assertEqual(len(rows),FAST_COUNT);self.assertEqual(len(rows),24)
  self.assertGreater(len(set(gaps)),3)
  self.assertGreaterEqual(min(gaps),17.);self.assertLessEqual(max(gaps),20.)
  self.assertLessEqual(rows[0],-FAST_REAR);self.assertGreater(rows[-1],FAST_FRONT)
 def test_fast_flow_stays_fast_during_the_minute_intro_without_steps(self):
  from traffic_intro import passing_speed
  self.assertEqual(passing_speed(0,9.)+2.-math.sin(9.*.06),90.)
  self.assertGreater(passing_speed(0,24.),88.)
  for i in range(24):
   for k in range(300):
    self.assertLess(abs(passing_speed(i,k*.1+.1)-passing_speed(i,k*.1)),.4)

class LargeVehicleTests(unittest.TestCase):
 def test_convoy_keeps_intro_and_never_overrides_front_braking(self):
  from traffic_intro import convoy_speed
  self.assertEqual(convoy_speed(14.,8.,18.,29.9),14.)
  self.assertEqual(convoy_speed(14.,8.,18.,59.9),14.)
  self.assertLess(convoy_speed(14.,8.,18.,105.),14.)
  self.assertGreater(convoy_speed(14.,8.,14.,105.),9.)
  self.assertEqual(convoy_speed(0.,12.,12.,105.),0.)
 def test_dense_passing_lanes_keep_full_truck_clearance(self):
  a=large_vehicle_positions(1);b=large_vehicle_positions(2)
  self.assertEqual(len(a),10);self.assertEqual(len(b),10)
  self.assertTrue(all(y-x>=13.99 for x,y in zip(a,a[1:])))
  self.assertTrue(all(y-x==7. for x,y in zip(a,b)))
 def test_ordinary_intro_then_faster_right_lane_without_speed_step(self):
  for lane in (1,2):
   self.assertEqual(large_vehicle_speed(lane,0,59.9),90.)
   self.assertGreater(large_vehicle_speed(lane,0,75.),48.)
   for k in range(300):
    self.assertLess(abs(large_vehicle_speed(lane,1,60.+k*.1)-large_vehicle_speed(lane,1,60.+(k+1)*.1)),.5)

if __name__=='__main__':unittest.main()
