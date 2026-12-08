"""Draft controller guards and local projection geometry; not live driving proof."""
import math,threading,unittest
from types import SimpleNamespace as S
import numpy as np
from native_carla_route import HighwayRoute
from native_carla import NativeBridge
class ControlAuditTests(unittest.TestCase):
 def test_local_projection_matches_full_route_across_lap_seam(self):
  pts=[S(transform=S(location=S(x=100*math.cos(t),y=100*math.sin(t),z=0.)),lane_width=3.5) for t in np.linspace(0,2*math.pi,801)]
  r=HighwayRoute(pts)
  for previous in (-5.,0.,5.,100.,r.length-3.,r.length+5.):
   p,_=r.sample(previous+2.);xy=p[:2]+[.2,.1]
   u=np.clip(np.sum((xy-r.points[:-1,:2])*r.delta,axis=1)/r.segment_length**2,0,1)
   distance=np.linalg.norm(r.points[:-1,:2]+r.delta*u[:,None]-xy,axis=1)
   ds=(r.arc[:-1]-previous+r.length/2)%r.length-r.length/2;distance[abs(ds)>80]=np.inf
   i=int(np.argmin(distance));s=float(r.arc[i]+u[i]*r.segment_length[i]);s=previous+(s-previous+r.length/2)%r.length-r.length/2
   projected,error=r.project(xy,previous)
   self.assertAlmostEqual(projected,s,places=7);self.assertAlmostEqual(error,float(distance[i]),places=7)
 def test_damaged_drive_cannot_resume_without_reset(self):
  b=NativeBridge.__new__(NativeBridge);b.lock=threading.RLock();b.state={'drive_guard':'collision','phase':'live'};b.command={'mode':'paused'};b.scenario=S(emergency_requested=False)
  with self.assertRaisesRegex(ValueError,'다시 준비'):b.control({'mode':'auto'})
  self.assertEqual(b.command['mode'],'paused')
 def test_collision_latches_pause_before_another_request(self):
  b=NativeBridge.__new__(NativeBridge);b.scenario=S(log=lambda *args,**kw:None);b.command={'mode':'auto'};b.state={'phase':'live'};b.profile='congestion'
  e=S(normal_impulse=S(length=lambda:10.),other_actor=S(type_id='vehicle.test',id=1),frame=1)
  b.on_collision(e)
  self.assertEqual(b.command['mode'],'paused');self.assertTrue(b.state['drive_guard']);self.assertEqual(b.scenario.collision_count,1)

 def contact_bridge(self):
  b=NativeBridge.__new__(NativeBridge);b.ego=S(id=10);b.profile='congestion';b.command={'mode':'auto'};b.state={'phase':'live','departure_ready':True}
  b.rows=[];b.scenario=S(collision_count=0,background_collision_count=0,log=lambda event,**kw:b.rows.append((event,kw)))
  b.vehicles=[dict(actor=S(id=i),role=role) for i,role in ((10,'ego'),(20,'lead'),(30,'truck'))]
  return b

 def contact(self,other=30,kind='vehicle.truck'):
  return S(normal_impulse=S(length=lambda:10.),other_actor=S(type_id=kind,id=other),frame=100)

 def test_only_background_vehicle_pair_continues(self):
  b=self.contact_bridge();b.on_collision(self.contact(),20)
  self.assertEqual(b.command['mode'],'auto');self.assertFalse(b.state.get('drive_guard'))
  self.assertEqual(b.scenario.collision_count,0);self.assertEqual(b.scenario.background_collision_count,1)
  self.assertEqual(b.rows[0][1]['source_actor_id'],20);self.assertEqual(b.rows[0][1]['other_id'],30)
  self.assertEqual(b.rows[0][1]['collision_scope'],'background');self.assertFalse(b.rows[0][1]['guarded'])

 def test_ego_static_and_unknown_contacts_still_guard(self):
  for source,other,kind in ((None,30,'vehicle.truck'),(10,30,'vehicle.truck'),(30,10,'vehicle.tesla'),(30,40,'static.wall'),(40,30,'vehicle.truck'),(30,40,'vehicle.unknown')):
   with self.subTest(source=source,other=other):
    b=self.contact_bridge();b.on_collision(self.contact(other,kind),source)
    self.assertEqual(b.command['mode'],'paused');self.assertTrue(b.state['drive_guard']);self.assertFalse(b.state['departure_ready'])
    self.assertEqual(b.scenario.collision_count,1);self.assertTrue(b.rows[0][1]['guarded'])

 def test_stale_callback_cannot_affect_new_trial(self):
  b=self.contact_bridge();old=S();b.on_collision(self.contact(),scenario=old)
  self.assertEqual(b.command['mode'],'auto');self.assertEqual(b.rows,[])

 def test_repeated_contacts_are_counted_but_logging_is_bounded(self):
  from unittest.mock import patch
  b=self.contact_bridge()
  with patch('native_carla.time.monotonic',return_value=100.):
   for _ in range(1000):b.on_collision(self.contact(),20)
  self.assertEqual(b.scenario.background_collision_count,1000);self.assertEqual(len(b.rows),1)
  with patch('native_carla.time.monotonic',return_value=101.1):b.on_collision(self.contact(),20)
  self.assertEqual(len(b.rows),2);self.assertEqual(b.rows[-1][1]['contact_callbacks'],1001)
  b.on_collision(self.contact(10),30)
  self.assertEqual(b.command['mode'],'paused');self.assertEqual(b.scenario.collision_count,1)
