import unittest
from types import SimpleNamespace as NS
import carla
import s1_lead_arrival as arrival
from native_carla_route import HighwayRoute,map_for_profile
from native_carla import NativeBridge
from congestion_arrival import arrival_plan
from native_traffic_view import visible_vehicle_snapshot
from s1_cruise_control import control,THROTTLE_MAX
from vehicle_following import smooth_longitudinal


class DelayedLeadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        points=[NS(transform=NS(location=NS(x=x,y=0.,z=0.)),lane_width=3.5) for x in (0.,8000.)]
        cls.route=HighwayRoute(points);cls.route.closed=False

    def vehicles(self):
        return [dict(actor=NS(id=1),extent=NS(x=2.,y=1.),role='ego',s=300.,offset=0.),
                dict(actor=NS(id=2),extent=NS(x=2.,y=1.),role='lead',s=369.,offset=0.,
                     staged_intro=True,staged_lead=True,rest_z=.45)]

    def test_original_highway_map_is_preserved(self):
        self.assertEqual(map_for_profile('congestion'),'Town04')

    def test_hidden_lead_does_not_appear_in_navigation_or_arrive_while_paused(self):
        lead=self.vehicles()[1]
        self.assertIsNone(visible_vehicle_snapshot(lead,NS(frame=1),0.))
        self.assertFalse(arrival.due(lead,89.99,True))
        self.assertFalse(arrival.due(lead,100.,False))
        self.assertTrue(arrival.due(lead,90.,True))
        self.assertFalse(arrival.present(lead,100))

    def test_distant_entry_avoids_occupied_lane_and_never_enters_at_ten_metres(self):
        cars=self.vehicles()
        self.assertEqual(arrival.arrival_slot(self.route,cars,300,90),429.)
        cars.append(dict(actor=NS(id=3),role='ambient',extent=NS(x=2.,y=1.),offset=0.,s=429.))
        self.assertGreaterEqual(arrival.arrival_slot(self.route,cars,300,90),469.)
        for s in range(420,550,10):cars.append(dict(role='ambient',extent=NS(x=2.,y=1.),offset=0.,s=s))
        self.assertIsNone(arrival.arrival_slot(self.route,cars,300,90))
        self.assertIsNone(arrival.arrival_slot(self.route,self.vehicles(),7900,90))

    def test_lead_enters_slow_and_is_excluded_from_rear_fleet(self):
        cars=self.vehicles()
        self.assertEqual(arrival_plan(cars,300,90),[])
        self.assertLess(arrival.target(90.)[0],35.)
        self.assertGreater(arrival.target(90.)[0],25.)

    def test_activation_preserves_physics_settling_before_following(self):
        calls=[];events=[];cars=self.vehicles()
        bridge=NS(vehicles=cars,route=self.route,ego_s=300.,
                  scenario=NS(elapsed=90.,log=lambda *a,**kw:events.append(kw)),
                  client=NS(apply_batch=lambda commands:calls.append(commands)))
        NativeBridge.activate_delayed_lead(bridge,NS(frame=10),90.)
        self.assertEqual(events[0]['gap_m'],125.)
        self.assertFalse(arrival.present(cars[1],13))
        self.assertTrue(arrival.present(cars[1],14))
        self.assertFalse(arrival.due(cars[1],100.,True))
        self.assertLess(cars[1]['entry_speed']*3.6,35.)
        self.assertEqual(len(calls),1)

    def test_cruise_preserves_speed_ramp_and_approved_pedal_limit(self):
        pedals=(0.,0.);goal=0.;integral=0.
        for _ in range(1000):
            throttle,brake,new_goal,integral=control(0.,25.,goal,.02,pedals,integral)
            self.assertLessEqual(new_goal-goal,.03200001)
            self.assertGreaterEqual(throttle,0.)
            self.assertLessEqual(throttle,THROTTLE_MAX)
            self.assertLessEqual(integral,.65)
            pedals=throttle,brake;goal=new_goal

    def test_stop_and_emergency_are_immediate_even_with_integral(self):
        for emergency,running in ((True,True),(False,False)):
            out=control(25.,25.,25.,.02,(.75,0.),.6,emergency,running)
            self.assertEqual(out,(0.,1.,0.,0.))

    def test_other_speed_constraint_uses_original_controller(self):
        args=(25.,10.,25.,.02,(.75,0.))
        self.assertEqual(control(*args,integral=.6),(*smooth_longitudinal(*args),0.))


if __name__=='__main__':unittest.main()
