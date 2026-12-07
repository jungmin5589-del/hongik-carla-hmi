"""Ego-only stop-line control. Reads CARLA lights; never changes their state."""
import math
from native_alignment import route_gap

STOP_BUFFER_M = 2.0
COMFORT_DECEL = 2.5
REACTION_S = .5
LOOKAHEAD_M = 180.


def signal_limit(state, distance, speed, committed=False):
    """Distance is from the front bumper to the stop line, in metres."""
    state = str(state).split('.')[-1]
    speed = max(0., speed)
    result = dict(state=state, distance_m=round(distance, 3), max_speed_mps=None,
                  emergency=False, hold=False, committed=committed, action='clear')
    if distance < 0. or state in ('Green', 'Off'):
        result['committed']=False
        return result
    if committed and state=='Yellow':
        result['action']='clearing_yellow'
        return result
    result['committed']=False
    room = max(0., distance - STOP_BUFFER_M)
    stopping_room = speed * REACTION_S + speed * speed / (2. * COMFORT_DECEL)
    if state == 'Yellow' and speed > .3 and room < stopping_room:
        result.update(committed=True, action='clearing_yellow')
        return result
    cap = max(0., -COMFORT_DECEL * REACTION_S +
              math.sqrt((COMFORT_DECEL * REACTION_S)**2 + 2. * COMFORT_DECEL * room))
    hold = room <= .3
    if hold:cap = 0.
    # The ordinary speed cap starts braking early; full brake is a last resort.
    emergency = speed > .3 and speed * .15 + speed * speed / 9. > max(0., distance - .3)
    result.update(max_speed_mps=cap, emergency=emergency, hold=hold,
                  action='hold' if hold else 'braking')
    return result


def cap_command(target, emergency, decision):
    cap = decision.get('max_speed_mps')
    return (min(target, cap) if cap is not None else target,
            emergency or decision.get('emergency', False))


class EgoTrafficSignals:
    def __init__(self, route, lights, log=lambda *a, **k:None):
        self.route = route
        self.log = log
        self.stops = []
        self.committed = None
        self.last_event = None
        self.watch = None
        self.stop_latch = None
        total = 0
        for light in lights:
            for wp in light.get_stop_waypoints():
                total += 1
                tr = wp.transform
                loc = tr.location
                s, _ = route.project((loc.x, loc.y), None)
                point, yaw = route.sample(s)
                heading_error = abs((math.radians(tr.rotation.yaw)-yaw+math.pi)%(2.*math.pi)-math.pi)
                lateral = -(loc.x-point[0])*math.sin(yaw)+(loc.y-point[1])*math.cos(yaw)
                along = (loc.x-point[0])*math.cos(yaw)+(loc.y-point[1])*math.sin(yaw)
                if (heading_error > math.radians(25.) or abs(along) > 2. or
                        abs(loc.z-point[2]) > 2. or
                        min(abs(lateral-off) for off in route.lane_offsets) > .8):
                    continue
                self.stops.append(dict(light=light,s=s,offset=lateral,
                                       road_id=wp.road_id,lane_id=wp.lane_id))
        self.log('ego_signal_map', source='CARLA get_stop_waypoints',
                 map_stop_waypoints=total, route_stop_waypoints=len(self.stops))

    def independent_copy(self, log):
        other=type(self).__new__(type(self))
        other.route=self.route;other.log=log
        other.stops=[dict(stop) for stop in self.stops]
        other.committed=None;other.last_event=None;other.watch=None;other.stop_latch=None
        return other

    def update(self, ego_s, actual_offset, target_offset, speed, front_extent, driving=True):
        front_s = ego_s + front_extent
        if self.committed and front_s > self.committed[1]+5.:
            self.committed = None
        if self.watch:
            watched, line_s, prior_gap = self.watch
            now_gap = line_s-front_s
            if driving and prior_gap >= 0. and now_gap < 0.:
                state = str(watched['light'].get_state()).split('.')[-1]
                allowed = self.committed and self.committed[0] == watched['light'].id
                self.log('ego_signal_line_crossed',light_id=watched['light'].id,
                         state=state,red_crossing=bool(state=='Red'),
                         clearing_yellow=bool(allowed))
                self.watch = None
            else:self.watch = (watched,line_s,now_gap)
        # Keep braking if inertia carried a red-stop target just over the line.
        # A vehicle that already crossed on green has no stop latch.
        if self.stop_latch:
            latched,line_s=self.stop_latch
            light=latched['light'];state=str(light.get_state()).split('.')[-1]
            relevant=min(abs(latched['offset']-actual_offset),abs(latched['offset']-target_offset))<=self.route.width*.55
            if state in ('Green','Off') or not relevant:
                self.stop_latch=None
            elif line_s+latched.get('stop_offset_m',0.)-front_s<0.:
                result=signal_limit('Red',0.,speed)
                result.update(light_id=light.id,state=state,distance_m=round(line_s-front_s,3),
                              action='hold_overrun',emergency=True,hold=True,
                              road_id=latched['road_id'],lane_id=latched['lane_id'])
                return self._record(result)
        choices=[]
        for stop in self.stops:
            if min(abs(stop['offset']-actual_offset),abs(stop['offset']-target_offset)) > self.route.width*.55:
                continue
            delta=route_gap(self.route,stop['s'],ego_s)
            distance=delta-front_extent+stop.get('stop_offset_m',0.)
            if 0. <= distance <= LOOKAHEAD_M:
                choices.append((distance,stop,ego_s+delta))
        if not choices:
            result=dict(light_id=None,state=None,distance_m=None,max_speed_mps=None,
                        emergency=False,hold=False,committed=False,action='clear')
        else:
            distance,stop,line_s=min(choices,key=lambda row:row[0])
            light=stop['light']
            committed=bool(self.committed and self.committed[0]==light.id and abs(self.committed[1]-line_s)<5.)
            state=str(light.get_state()).split('.')[-1]
            stopping_yellow=bool(state=='Yellow' and self.stop_latch and self.stop_latch[0]['light'].id==light.id)
            result=signal_limit('Red' if stopping_yellow else state,distance,speed,committed)
            result['state']=state
            physical_distance=distance-stop.get('stop_offset_m',0.)
            result['distance_m']=round(physical_distance,3)
            if stop.get('ignore_signal'):
                result.update(max_speed_mps=None,emergency=False,hold=False,committed=False,
                              action='clear' if state in ('Green','Off') else 'missed_signal')
                self.stop_latch=None
            if 'behavior' in stop:result['behavior']=stop['behavior']
            result.update(light_id=light.id,road_id=stop['road_id'],lane_id=stop['lane_id'])
            if result['committed']:self.committed=(light.id,line_s)
            elif self.committed and self.committed[0]==light.id:self.committed=None
            if result['max_speed_mps'] is not None:self.stop_latch=(stop,line_s)
            self.watch=(stop,line_s,physical_distance)
        return self._record(result)

    def _record(self,result):
        event=(result['light_id'],result['state'],result['action'])
        if event!=self.last_event:
            self.log('ego_signal_decision',**result)
            self.last_event=event
        return result
