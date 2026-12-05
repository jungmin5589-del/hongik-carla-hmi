"""Continuous mapped-lane stimulus, paced by actual CARLA simulation time."""


def paced_speed(preferred,rear_speed,centre_gap):
    # Front braking still wins. Rear pacing must not demand an abrupt stop.
    # The fast lane must not brake just to wait for a distant rear car.
    if centre_gap>35.:return preferred
    correction=max(0.,min(2.,.15*(22.-centre_gap)))
    return min(preferred,max(0.,rear_speed+1.5+correction))

def advance_passing(distance,ego_distance,speed_kph,sim_dt,count,spacing=13.,rear=80.):
    if count<1 or spacing<=0:raise ValueError('Invalid passing traffic corridor')
    cycle=count*spacing
    distance+=max(0.,speed_kph)/3.6*max(0.,sim_dt)
    return ego_distance+(distance-ego_distance+rear)%cycle-rear


def recycle_destination(distance, ego_distance, count, occupied, spacing=13., rear=80.):
    """Recycle only beyond the forward corridor; never move visible nearby cars.

    Normal motion is provided by CARLA vehicle physics, not framewise transforms.
    Keep a full-car safety gap at the off-screen insertion point.
    """
    if count < 1 or spacing <= 0:
        raise ValueError('Invalid passing traffic corridor')
    cycle=count*spacing
    if distance-ego_distance <= cycle-rear:
        return None
    destination=ego_distance-rear+(distance-ego_distance+rear)%cycle
    # A delayed sample must not wrap a car back into the visible front corridor.
    if destination > ego_distance-60.:return None
    if any(abs(other-destination)<9. for other in occupied):
        return None
    return destination


class PassingRelease:
    """Feed a fixed fleet from a hidden rear entry, with spatial passing windows."""
    def __init__(self,last_id,front=320.,rear=160.,batch=12,opening=110.,headways=(17.,20.,18.,23.,19.,21.,22.),slot_clearance=17.):
        self.last_id=last_id;self.count=0;self.front=front;self.rear=rear
        self.batch=batch;self.opening=opening
        self.headways=tuple(headways);self.slot_clearance=slot_clearance
        self.opening_requested=False;self.opening_token=None

    def request_opening(self,token):
        # One physical rear-entry window per actual passenger request. Never
        # remove a visible vehicle or reopen a gap on every controller tick.
        if token!=self.opening_token:
            self.opening_token=token;self.opening_requested=True

    def candidate(self,positions,ego_distance):
        # Serve the longest-waiting forward car, never list-index priority.
        eligible=[actor for actor,s in positions.items() if s-ego_distance>self.front]
        return max(eligible,key=positions.get) if eligible else None

    def destination(self,distance,ego_distance,occupied,last_distance,closing_speed):
        if distance-ego_distance<=self.front:return None
        entry=ego_distance-self.rear
        if any(abs(s-entry)<self.slot_clearance for s in occupied):return None
        opening=self.opening_requested or (self.batch and self.count and self.count%self.batch==0)
        gap=max(self.opening,38.+max(0.,closing_speed)*10.) if opening else self.headways[self.count%len(self.headways)]
        if last_distance is not None and last_distance-entry<gap:return None
        return entry

    def released(self,actor_id):
        self.last_id=actor_id;self.count+=1
        self.opening_requested=False
