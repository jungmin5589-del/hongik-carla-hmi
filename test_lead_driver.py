"""Driver attachment lifecycle and failure isolation, without any simulator RPC."""
import unittest
from types import SimpleNamespace as S
from unittest.mock import Mock,patch
import carla
from lead_driver import LeadDriver,DRIVER_MODELS,SEAT
class LeadDriverTests(unittest.TestCase):
 def fake(self):
  bp=Mock();actor=Mock();actor.get_bones.return_value=S(bone_transforms=[S(name='crl_hips__C')]);world=Mock();world.spawn_actor.return_value=actor
  world.get_blueprint_library.return_value.find.return_value=bp
  vehicle=S(type_id='vehicle.nissan.micra')
  return world,vehicle,actor
 def test_only_visual_actor_disables_collision_before_seating(self):
  world,vehicle,actor=self.fake()
  with patch('lead_driver.seated_pose',return_value=[]):driver=LeadDriver(world,vehicle)
  world.get_blueprint_library.return_value.find.assert_called_with(DRIVER_MODELS['congestion'])
  self.assertEqual(DRIVER_MODELS['congestion'],'walker.pedestrian.0023')
  self.assertIs(world.spawn_actor.call_args.kwargs['attach_to'],vehicle)
  calls=[c[0] for c in actor.mock_calls]
  self.assertLess(calls.index('set_collisions'),calls.index('set_transform'))
  actor.set_collisions.assert_called_once_with(False);actor.set_simulate_physics.assert_called_once_with(False)
  tr=actor.set_transform.call_args.args[0]
  self.assertAlmostEqual(tr.location.z,SEAT.z);self.assertLess(tr.location.y,0)
  driver.destroy();driver.destroy();actor.destroy.assert_called_once()
 def test_drowsy_scenario_uses_separate_male_driver(self):
  world,vehicle,actor=self.fake()
  with patch('lead_driver.seated_pose',return_value=[]):driver=LeadDriver(world,vehicle,'night')
  self.assertEqual(driver.model,'walker.pedestrian.0016')
  world.get_blueprint_library.return_value.find.assert_called_with(driver.model)
  driver.destroy()
 def test_partial_spawn_is_destroyed_on_failure(self):
  world,vehicle,actor=self.fake();actor.set_collisions.side_effect=RuntimeError('unsupported')
  with self.assertRaises(RuntimeError):LeadDriver(world,vehicle)
  actor.destroy.assert_called_once();actor.set_transform.assert_not_called()
 def test_uncalibrated_car_cannot_get_a_misplaced_occupant(self):
  world,vehicle,actor=self.fake();vehicle.type_id='vehicle.other'
  with self.assertRaises(ValueError):LeadDriver(world,vehicle)
  world.spawn_actor.assert_not_called()
if __name__=='__main__':unittest.main()
