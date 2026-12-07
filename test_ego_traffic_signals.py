import ast
import math
from pathlib import Path
from types import SimpleNamespace as N
import unittest
from ego_traffic_signals import EgoTrafficSignals, signal_limit, cap_command, STOP_BUFFER_M
from vehicle_following import longitudinal


def waypoint(x,y=0.,yaw=0.,z=0.,road=1,lane=-2):
    return N(transform=N(location=N(x=x,y=y,z=z),rotation=N(yaw=yaw)),road_id=road,lane_id=lane)


class Light:
    def __init__(self,ident,state,points):
        self.id=ident;self.state=state;self.points=points
    def get_stop_waypoints(self):return self.points
    def get_state(self):return self.state


def route(closed=False):
    return N(width=3.5,lane_offsets=(-3.5,0.),length=1000.,closed=closed,
             project=lambda xy,previous:(xy[0],0.),sample=lambda s:((s,0.,0.),0.))


class SignalTests(unittest.TestCase):
    def test_red_caps_final_target_and_holds_before_stop_line(self):
        far=signal_limit('Red',50.,12.)
        near=signal_limit('Red',10.,5.)
        held=signal_limit('Red',2.,0.)
        self.assertLess(far['max_speed_mps'],16.)
        self.assertLess(near['max_speed_mps'],far['max_speed_mps'])
        self.assertEqual(cap_command(25.,False,held),(0.,False))
        self.assertTrue(held['hold'])
        self.assertEqual(cap_command(0.,True,far),(0.,True))

    def test_green_releases_without_overriding_other_braking(self):
        green=signal_limit('Green',2.,0.)
        self.assertEqual(cap_command(8.,False,green),(8.,False))
        self.assertEqual(cap_command(0.,True,green),(0.,True))
        self.assertFalse(green['hold'])

    def test_yellow_stops_when_possible_or_continues_only_while_yellow(self):
        self.assertIsNotNone(signal_limit('Yellow',70.,10.)['max_speed_mps'])
        near=signal_limit('Yellow',10.,12.)
        self.assertTrue(near['committed'])
        self.assertIsNone(near['max_speed_mps'])
        red=signal_limit('Red',8.,12.,committed=True)
        self.assertFalse(red['committed'])
        self.assertIsNotNone(red['max_speed_mps'])
        self.assertTrue(red['emergency'])
        self.assertTrue(signal_limit('Yellow',2.,0.)['hold'])

    def test_passed_line_off_and_unknown_states(self):
        self.assertIsNone(signal_limit('Red',-3.,10.)['max_speed_mps'])
        self.assertIsNone(signal_limit('Off',20.,10.)['max_speed_mps'])
        self.assertIsNotNone(signal_limit('Unknown',20.,10.)['max_speed_mps'])

    def test_mapping_rejects_cross_traffic_opposing_and_other_level(self):
        lights=[Light(1,'Red',[waypoint(50.),waypoint(50.,-3.5)]),
                Light(2,'Red',[waypoint(50.,yaw=90.)]),
                Light(3,'Red',[waypoint(50.,yaw=180.)]),
                Light(4,'Red',[waypoint(50.,z=10.)]),
                Light(5,'Red',[waypoint(50.,y=12.)])]
        c=EgoTrafficSignals(route(),lights)
        self.assertEqual(len(c.stops),2)
        self.assertEqual(c.update(0.,0.,0.,10.,2.)['light_id'],1)

    def test_signal_is_matched_to_current_and_target_lane(self):
        c=EgoTrafficSignals(route(),[Light(1,'Red',[waypoint(50.,-3.5)]),
                                    Light(2,'Green',[waypoint(70.,0.)])])
        self.assertEqual(c.update(0.,0.,0.,10.,2.)['light_id'],2)
        self.assertEqual(c.update(0.,0.,-3.5,10.,2.)['light_id'],1)

    def test_red_overrun_does_not_resume_until_green(self):
        light=Light(1,'Red',[waypoint(50.)]);c=EgoTrafficSignals(route(),[light])
        c.update(46.,0.,0.,10.,2.)
        over=c.update(49.,0.,0.,8.,2.)
        self.assertEqual(over['action'],'hold_overrun')
        self.assertEqual(over['max_speed_mps'],0.)
        light.state='Green'
        self.assertIsNone(c.update(49.,0.,0.,0.,2.)['max_speed_mps'])

    def test_yellow_stop_decision_is_not_reversed_near_line(self):
        light=Light(1,'Yellow',[waypoint(70.)]);c=EgoTrafficSignals(route(),[light])
        first=c.update(0.,0.,0.,10.,2.)
        self.assertIsNotNone(first['max_speed_mps'])
        near=c.update(62.,0.,0.,8.,2.)
        self.assertIsNotNone(near['max_speed_mps'])
        self.assertFalse(near['committed'])

    def test_front_bumper_and_circular_route_distance(self):
        c=EgoTrafficSignals(route(True),[Light(1,'Red',[waypoint(20.)])])
        d=c.update(990.,0.,0.,10.,2.)
        self.assertAlmostEqual(d['distance_m'],28.)
        self.assertIsNotNone(d['max_speed_mps'])

    def test_light_state_is_read_again_and_change_is_logged(self):
        logs=[];light=Light(1,'Red',[waypoint(50.)])
        c=EgoTrafficSignals(route(),[light],lambda event,**data:logs.append((event,data)))
        self.assertTrue(c.update(46.,0.,0.,0.,2.)['hold'])
        light.state='Green'
        self.assertIsNone(c.update(46.,0.,0.,0.,2.)['max_speed_mps'])
        decisions=[d for e,d in logs if e=='ego_signal_decision']
        self.assertEqual([d['state'] for d in decisions],['Red','Green'])

    def test_already_crossed_intersection_does_not_get_red_stop(self):
        light=Light(1,'Green',[waypoint(50.)]);c=EgoTrafficSignals(route(),[light])
        c.update(47.,0.,0.,10.,2.)
        light.state='Red'
        self.assertIsNone(c.update(51.,0.,0.,10.,2.)['max_speed_mps'])

    def test_red_crossing_log_does_not_hide_a_late_yellow_entry(self):
        logs=[];light=Light(1,'Yellow',[waypoint(50.)])
        c=EgoTrafficSignals(route(),[light],lambda e,**d:logs.append((e,d)))
        c.update(45.,0.,0.,10.,2.);light.state='Red'
        c.update(49.,0.,0.,10.,2.)
        crossing=[d for e,d in logs if e=='ego_signal_line_crossed']
        self.assertTrue(crossing[0]['red_crossing'])

    def test_simple_offline_braking_plant_stops_short_and_holds(self):
        # A bounded point-mass approximation, not a CARLA/platform live test.
        for initial_speed in (5.,10.,15.,20.):
            for step in (.02,.04,.08):
                speed=initial_speed;distance=100.;command=initial_speed
                for _ in range(round(45./step)):
                    decision=signal_limit('Red',distance,speed)
                    target,emergency=cap_command(25.,False,decision)
                    throttle,brake,command=longitudinal(speed,target,command,step,emergency,True)
                    if decision['hold']:throttle,brake,command=0.,1.,0.
                    next_speed=max(0.,speed+(3.*throttle-6.*brake)*step)
                    distance-=(speed+next_speed)*.5*step;speed=next_speed
                self.assertGreater(distance,1.)
                self.assertLess(distance,STOP_BUFFER_M+1.)
                self.assertLess(speed,.01)

    def test_batched_brake_light_keeps_npc_return_indicator(self):
        import carla
        source=Path(__file__).with_name('native_carla.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        run=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='run')
        loop=next(n for n in ast.walk(run) if isinstance(n,ast.For) and
                  isinstance(n.target,ast.Tuple) and
                  [x.id for x in n.target.elts if isinstance(x,ast.Name)]==['j','item'])
        start=next(i for i,n in enumerate(loop.body) if isinstance(n,ast.Assign) and
                   any(isinstance(t,ast.Name) and t.id=='lights' for t in n.targets))
        end=next(i for i,n in enumerate(loop.body[start+1:],start+1) if
                 isinstance(n,ast.If) and "light_state" in ast.unparse(n.test))
        block=ast.Module(body=loop.body[start:end],type_ignores=[])
        for progress in (.5,1.):
            env=dict(carla=carla,brake=.8,j=1,driving=True,sc=N(highbeam_on=False),
                     item=dict(natural_flow=True,merge_progress=progress))
            exec(compile(block,'<batched-lights>','exec'),env)
            flags=int(env['lights'])
            self.assertTrue(flags & int(carla.VehicleLightState.Brake))
            self.assertEqual(bool(flags & int(carla.VehicleLightState.RightBlinker)),progress<1.)

    def test_source_only_ego_is_capped_after_study_and_before_pedals(self):
        source=Path(__file__).with_name('native_carla.py').read_text(encoding='utf-8')
        study=source.index('ego[\'speed\'],ego[\'offset\']=sc.study.targets')
        cap=source.index('target_mps,emergency=cap_command')
        pedal=source.index('if j==0 and s1_ego and vehicle_following.EGO_PEDAL_SMOOTHING')
        self.assertLess(study,cap);self.assertLess(cap,pedal)
        self.assertIn('if j==0 and self.ego_signals:',source)
        self.assertIn("cfg['coherent_capture']=self.profile in ('congestion','night')",source)

if __name__=='__main__':unittest.main()
