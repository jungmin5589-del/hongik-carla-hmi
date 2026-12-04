"""Offline geometry checks, not a physical CARLA driving certification."""
import math,os,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from native_carla_route import TwoLaneRoute,driving_lanes,map_for_profile
from native_alignment import actor_route_distance,route_gap
from traffic_intro import lead_targets


class TwoLanePolicyTests(unittest.TestCase):
    def test_only_drowsy_profile_changes_maps(self):
        self.assertEqual(map_for_profile('night'),'Town05')
        self.assertEqual(map_for_profile('congestion'),'Town04')
        self.assertEqual(map_for_profile('fog'),'Town04')
        self.assertEqual(map_for_profile('carpool'),'Town03')

    def test_swerving_crosses_left_boundary_but_stays_inside_two_lane_road(self):
        values=[lead_targets('night',t/10.) for t in range(550,3000)]
        self.assertLess(min(o for _,o in values),-2.2)
        self.assertGreater(max(o for _,o in values),-.5)
        self.assertTrue(all(-3.5<o<.65 for _,o in values))
        self.assertGreater(max(v for v,_ in values)-min(v for v,_ in values),4.)

    def test_lapped_traffic_still_brakes_for_physically_nearby_vehicles(self):
        route=NS(closed=True,length=1000.)
        self.assertEqual(route_gap(route,1205.,200.),5.)
        self.assertEqual(route_gap(route,195.,1200.),-5.)
        self.assertEqual(actor_route_distance(route,[0.,0.],200.,1205.),205.)
        route.closed=False
        self.assertEqual(route_gap(route,1205.,200.),1005.)


@unittest.skipUnless(os.environ.get('CARLA_TEST_MAP_DIR'),'Set CARLA_TEST_MAP_DIR for installed OpenDRIVE geometry')
class InstalledMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import carla
        cls.carla=carla
        cls.road_map=carla.Map('Town05',(Path(os.environ['CARLA_TEST_MAP_DIR'])/'Town05.xodr').read_text())
        cls.route=TwoLaneRoute.build(cls.road_map)

    def test_closed_route_and_both_lanes_match_the_installed_map(self):
        route=self.route
        self.assertGreater(route.length,1000.)
        self.assertEqual(route.lane_offsets,(-route.width,0.))
        self.assertLess(route.segment_length.max(),4.5)
        self.assertLess(math.dist(route.points[0],route.points[-1]),.01)
        for w in route.waypoints:
            if not w.is_junction:
                self.assertEqual(len(driving_lanes(w)),2)
                self.assertEqual(driving_lanes(w)[1].lane_id,w.lane_id)
        for s in range(0,int(route.length),2):
            p,yaw=route.sample(s,-route.width)
            wp=self.road_map.get_waypoint(self.carla.Location(x=float(p[0]),y=float(p[1]),z=float(p[2])),project_to_road=False,lane_type=self.carla.LaneType.Driving)
            self.assertIsNotNone(wp)
            self.assertLess(abs((math.radians(wp.transform.rotation.yaw)-yaw+math.pi)%(2*math.pi)-math.pi),.6)

    def test_weaving_recenters_at_junctions_and_has_straight_road_sections(self):
        route=self.route;factors=[]
        for s in range(0,int(route.length),2):
            factor=route.weave_factor(s);factors.append(factor)
            self.assertTrue(0.<=factor<=1.)
            idx=max(0,min(len(route.waypoints)-1,__import__('bisect').bisect_right(route._arc_scalar,s)-1))
            if route.waypoints[idx].is_junction:self.assertEqual(factor,0.)
        self.assertIn(1.,factors)
        self.assertIn(0.,factors)

    def test_sustained_weave_keeps_straight_connectors_but_returns_before_bends(self):
        route=self.route;straight_connectors=[];bends=[]
        for s in range(0,int(route.length),2):
            factor=route.sustained_weave_factor(s)
            _,a=route.sample(s-3.);_,b=route.sample(s+3.)
            sharp=abs((b-a+math.pi)%(2*math.pi)-math.pi)>.12
            if sharp:bends.append(factor);self.assertEqual(factor,0.)
            idx=max(0,min(len(route.waypoints)-1,__import__('bisect').bisect_right(route._arc_scalar,s)-1))
            if route.waypoints[idx].is_junction and factor>.9:straight_connectors.append(s)
        self.assertTrue(straight_connectors);self.assertTrue(bends)


if __name__=='__main__':unittest.main()
