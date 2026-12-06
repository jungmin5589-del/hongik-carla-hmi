"""CARLA road geometry and physical path following; no neural assets required."""
import math
from bisect import bisect_left,bisect_right
import numpy as np


def driving_lanes(wp):
    """Same-direction lanes, ordered from left to right, with bounded traversal."""
    lanes, seen = [wp], {wp.lane_id}
    for side in ('left', 'right'):
        current = wp
        for _ in range(8):
            other = getattr(current, 'get_'+side+'_lane')()
            if (not other or str(other.lane_type) != 'Driving' or
                    other.lane_id*wp.lane_id <= 0 or other.lane_id in seen):
                break
            lanes.insert(0, other) if side == 'left' else lanes.append(other)
            seen.add(other.lane_id)
            current = other
    return lanes


class HighwayRoute:
    closed=True
    def __init__(self, waypoints):
        self.waypoints = waypoints
        self.points = np.array([[w.transform.location.x, w.transform.location.y,
                                 w.transform.location.z] for w in waypoints])
        self.delta = np.diff(self.points[:, :2], axis=0)
        self.segment_length = np.linalg.norm(self.delta, axis=1)
        if np.any(self.segment_length < .01):
            raise ValueError('Repeated route geometry')
        self.arc = np.r_[0., np.cumsum(self.segment_length)]
        self.length = float(self.arc[-1])
        self.width = float(waypoints[0].lane_width)
        self.lane_offsets=tuple((i-1)*self.width for i in range(4))
        self._arc_scalar=tuple(float(x) for x in self.arc)
        self._segments=tuple((float(p[0]),float(p[1]),float(d[0]),float(d[1]),float(length),float(at)) for p,d,length,at in zip(self.points,self.delta,self.segment_length,self.arc))

    @classmethod
    def build(cls, road_map):
        candidates = [p for p in road_map.generate_waypoints(20)
                      if not p.is_junction and len(driving_lanes(p)) == 4
                      and driving_lanes(p)[1].lane_id == p.lane_id]
        # Town04's ring road. Prefer a straight run with the median on the left.
        candidates.sort(key=lambda p: (p.road_id != 6, p.lane_id != -2, abs(p.s-120)))
        for start in candidates[:12]:
            current, path = start, [start]
            for _ in range(6000):
                options = [q for q in current.next(2.) if len(driving_lanes(q)) == 4]
                if not options:
                    break
                def score(q):
                    turn = abs((q.transform.rotation.yaw-current.transform.rotation.yaw+180)%360-180)
                    return (driving_lanes(q)[1].lane_id != q.lane_id, turn)
                current = min(options, key=score)
                if len(path)>400 and current.transform.location.distance(start.transform.location)<2.5:
                    # Close at the original point, without a camera or vehicle teleport.
                    path.append(start)
                    result = cls(path)
                    if result.segment_length.max()<4.5:
                        return result
                    break
                path.append(current)
        raise RuntimeError('No continuous four-lane Town04 ring route was found.')

    def sample(self, s, offset=0.):
        s=float(s%self.length)
        i=max(0,min(len(self._segments)-1,bisect_right(self._arc_scalar,s)-1))
        x,y,dx,dy,length,at=self._segments[i];u=(s-at)/length
        z=float(self.points[i,2])+(float(self.points[i+1,2])-float(self.points[i,2]))*u
        return np.array((x+dx*u-dy/length*offset,y+dy*u+dx/length*offset,z)),math.atan2(dy,dx)

    def project(self, xy, previous=None):
        # Small local scalar search: array operations over the full ring release
        # the GIL repeatedly and can starve the controller under RGB callbacks.
        # Preserve the original 80 m continuity window and unwrapped lap count.
        x,y=float(xy[0]),float(xy[1]);arc=self._arc_scalar
        if previous is None:
            ranges=[range(len(self._segments))]
        else:
            centre=float(previous%self.length);lo=centre-80.;hi=centre+80.
            ranges=[]
            if lo<0:ranges.append(range(bisect_left(arc,self.length+lo),len(self._segments)))
            if hi>=self.length:ranges.append(range(0,bisect_right(arc,hi-self.length)))
            ranges.append(range(bisect_left(arc,max(0.,lo)),min(len(self._segments),bisect_right(arc,min(self.length,hi)))))
        best=float('inf');best_s=0.
        for candidates in ranges:
            for i in candidates:
                px,py,dx,dy,length,at=self._segments[i]
                u=max(0.,min(1.,((x-px)*dx+(y-py)*dy)/(length*length)))
                ex=px+dx*u-x;ey=py+dy*u-y;distance=ex*ex+ey*ey
                if distance<best:best=distance;best_s=at+u*length
        if previous is not None:best_s=previous+(best_s-previous+self.length/2)%self.length-self.length/2
        return float(best_s),math.sqrt(best)


class TwoLaneRoute(HighwayRoute):
    """A closed Town05 route with two same-direction physical driving lanes.

    Junction connectors can expose one lane per OpenDRIVE road. Validate the
    actual adjacent lane geometrically there instead of assuming lane counts.
    """
    def __init__(self,waypoints):
        super().__init__(waypoints)
        self.lane_offsets=(-self.width,0.)

    @classmethod
    def build(cls,road_map):
        import carla
        candidates=[w for w in road_map.generate_waypoints(20.)
                    if not w.is_junction and len(driving_lanes(w))==2
                    and driving_lanes(w)[1].lane_id==w.lane_id]
        candidates.sort(key=lambda w:(w.road_id!=9,w.lane_id!=-2,abs(w.s-80.)))
        for start in candidates[:24]:
            current=start;path=[start];seen=set()
            for _ in range(2400):
                options=[w for w in current.next(2.) if w.is_junction or
                         (len(driving_lanes(w))==2 and driving_lanes(w)[1].lane_id==w.lane_id)]
                if not options:break
                current=min(options,key=lambda w:abs((w.transform.rotation.yaw-current.transform.rotation.yaw+180)%360-180))
                if len(path)>300 and current.transform.location.distance(start.transform.location)<2.5:
                    route=cls(path+[start])
                    if route.length<600. or route.segment_length.max()>4.5:break
                    valid=True
                    for s in np.arange(0.,route.length,2.):
                        p,yaw=route.sample(s,-route.width)
                        wp=road_map.get_waypoint(carla.Location(x=float(p[0]),y=float(p[1]),z=float(p[2])),project_to_road=False,lane_type=carla.LaneType.Driving)
                        if wp is None or abs((math.radians(wp.transform.rotation.yaw)-yaw+math.pi)%(2*math.pi)-math.pi)>.6:
                            valid=False;break
                    if valid:return route
                    break
                key=(current.road_id,current.lane_id,round(current.s*2.))
                if key in seen:break
                seen.add(key);path.append(current)
        raise RuntimeError('No mapped same-direction two-lane Town05 loop was found.')

    def weave_factor(self,s):
        # Recenter progressively before an intersection/tight bend. A scripted
        # offset must not cut an intersection corner or wander onto a sidewalk.
        factor=1.
        for ahead in range(-20,42,2):
            index=min(len(self.waypoints)-1,max(0,bisect_right(self._arc_scalar,(s+ahead)%self.length)-1))
            _,a=self.sample(s+ahead-3.);_,b=self.sample(s+ahead+3.)
            sharp=abs((b-a+math.pi)%(2*math.pi)-math.pi)>.18
            if self.waypoints[index].is_junction or sharp:
                factor=min(factor,max(0.,min(1.,(abs(ahead)-12.)/25.)))
        return factor*factor*(3.-2.*factor)

    def sustained_weave_factor(self,s):
        # The route builder validates BOTH mapped lanes through straight
        # junction connectors. Only bends need a forced return to the right
        # lane; treating every straight junction as a corner fragments weaving.
        factor=1.
        for ahead in range(-12,34,2):
            _,a=self.sample(s+ahead-3.);_,b=self.sample(s+ahead+3.)
            sharp=abs((b-a+math.pi)%(2*math.pi)-math.pi)>.12
            if sharp:factor=min(factor,max(0.,min(1.,(abs(ahead)-6.)/20.)))
        return factor*factor*(3.-2.*factor)



def map_for_profile(profile):
    return 'Town03' if profile in ('yield','carpool') else 'Town05' if profile=='night' else 'Town04'


def build_profile_route(road_map,profile):
    if profile=='night':return TwoLaneRoute.build(road_map)
    if profile in ('yield','carpool'):
        from pedestrian_yield import CrossingRoute
        return CrossingRoute.build(road_map)
    return HighwayRoute.build(road_map)



def linear_value(points,x):
    if x<=points[0][0]:return points[0][1]
    for (xa,ya),(xb,yb) in zip(points,points[1:]):
        if x<=xb:return ya+(yb-ya)*(x-xa)/max(1e-9,xb-xa)
    return points[-1][1]


def steering(route, distance, offset, transform, speed, geometry=None, offset_profile=None):
    """Pure pursuit in CARLA's left-handed XY coordinate system."""
    lookahead = max(5., min(12., 4.5+speed*.5))
    point, _ = route.sample(distance+lookahead, offset_profile(distance+lookahead) if offset_profile else offset)
    yaw = math.radians(transform.rotation.yaw)
    geometry=geometry or dict(wheelbase=2.85,rear_offset=0.,max_steer=.58)
    rear=geometry['rear_offset']
    dx=point[0]-transform.location.x-rear*math.cos(yaw)
    dy=point[1]-transform.location.y-rear*math.sin(yaw)
    angle = math.atan2(dy,dx)-yaw
    angle = math.atan2(math.sin(angle), math.cos(angle))
    wheel_angle = math.atan2(2.*geometry['wheelbase']*math.sin(angle), max(1.,math.hypot(dx,dy)))
    curve=geometry.get('steering_curve',[])
    # The UE4 PhysX steering table uses km/h (verified in the local engine source).
    scale=linear_value(curve,speed*3.6) if curve else 1.
    return max(-.75, min(.75, wheel_angle/(geometry['max_steer']*max(.1,scale))))


def curve_speed_limit(route,distance,offset,preferred):
    """Keep the requested straight speed; brake progressively before tight bends."""
    limit=max(0.,preferred)/3.6
    for ahead in (0.,20.,40.,60.,90.,120.):
        a,ya=route.sample(distance+ahead-3.,offset);b,yb=route.sample(distance+ahead+3.,offset)
        change=abs((yb-ya+math.pi)%(2*math.pi)-math.pi)
        curvature=change/max(.1,math.hypot(b[0]-a[0],b[1]-a[1]))
        if curvature>1e-5:
            future=math.sqrt(2./curvature)
            limit=min(limit,math.sqrt(future*future+2.*2.3*ahead))
    return limit*3.6


def fog_density(elapsed):
    u = min(1., max(0., (elapsed-10.)/5.))
    return 99.*u*u*(3.-2.*u)
