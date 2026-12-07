"""Scripted lead mistakes, with rolling regrouping after a signal separates cars."""
import math
import random
from bisect import bisect_right
from ego_traffic_signals import signal_limit, STOP_BUFFER_M, COMFORT_DECEL
from native_alignment import route_gap

REGROUP_CRAWL_MPS = 8. / 3.6
REGROUP_REJOIN_MAX_MPS = 15. / 3.6


def configure_signal_behavior(controller, seed, log, regroup=None):
    rng=random.Random(seed ^ 0x52D05)
    ids=list(dict.fromkeys(s['light'].id for s in sorted(controller.stops,key=lambda s:s['s'])))
    shuffled=list(ids);rng.shuffle(shuffled)
    # Deliberate misses only where the next clear waiting stretch is nearby.
    eligible=set(ids)
    if regroup is not None:
        eligible=set()
        for stop in controller.stops:
            lead_s=stop['s']+10.
            goal=regroup.choose_goal(lead_s,10.)
            if goal is not None and goal-lead_s<=60.:eligible.add(stop['light'].id)
    missed=set(next(([ident] for ident in shuffled if ident in eligible),[])) if len(ids)>=3 else set()
    remaining=[ident for ident in shuffled if ident not in missed]
    late=set(remaining[:len(ids)//3])
    policies={}
    for ident in ids:
        behavior='miss' if ident in missed else 'late_stop' if ident in late else 'normal'
        policies[ident]=dict(behavior=behavior,
                            stop_offset_m=STOP_BUFFER_M+rng.uniform(.8,1.8) if ident in late else 0.,
                            ignore_signal=ident in missed)
    for stop in controller.stops:stop.update(policies[stop['light'].id])
    log('lead_signal_policy',seed=seed,lights=[dict(light_id=k,**v) for k,v in policies.items()])
    return policies


class LeadRegroup:
    def __init__(self,route,log=lambda *a,**k:None):
        self.route=route;self.log=log;self.goal_s=None;self.unavailable=False
        self.safe_points=[float(s) for s in route._arc_scalar[:-1] if self.clear_segment(float(s))]
    @property
    def waiting(self):return self.goal_s is not None

    def clear_segment(self,s,margin=12.):
        route=self.route
        for delta in range(-int(margin),int(margin)+1,2):
            at=(s+delta)%route.length if getattr(route,'closed',False) else s+delta
            if not 0.<=at<route.length:return False
            i=max(0,min(len(route.waypoints)-1,bisect_right(route._arc_scalar,at)-1))
            if route.waypoints[i].is_junction:return False
        _,a=route.sample(s-10.);_,b=route.sample(s+10.)
        return abs((b-a+math.pi)%(2.*math.pi)-math.pi)<.15

    def choose_goal(self,lead_s,speed):
        advance=speed*speed/(2.*COMFORT_DECEL)+speed*.75+4.
        candidates=[]
        for point in self.safe_points:
            delta=route_gap(self.route,point,lead_s)
            if advance<=delta<=advance+150.:candidates.append(lead_s+delta)
        return min(candidates) if candidates else None

    def update(self,lead_s,ego_s,lead_speed,ego_speed,half_lengths,
               desired_gap,ego_signal,driving=True,allow=True):
        gap=lead_s-ego_s-half_lengths
        result=dict(active=False,gap_m=round(gap,3),goal_s=None,max_speed_mps=None,
                    emergency=False,hold=False,action='ordinary')
        if not allow:
            if self.waiting:self.log('lead_regroup_cancelled',reason='participant_action')
            self.goal_s=None
            return result
        if not driving:return dict(result,active=self.waiting,goal_s=self.goal_s,action='paused')
        if self.waiting and ego_speed>.5 and gap<=max(12.,desired_gap+5.):
            self.log('lead_regroup_rejoined',gap_m=round(gap,3))
            self.goal_s=None
        blocked=ego_signal is not None and ego_signal.get('max_speed_mps') is not None
        if not self.waiting and blocked and gap>max(25.,desired_gap+6.):
            self.goal_s=self.choose_goal(lead_s,lead_speed)
            if self.goal_s is not None:
                self.log('lead_regroup_planned',gap_m=round(gap,3),goal_s=round(self.goal_s,3),mode='rolling',crawl_kph=8.)
                self.unavailable=False
            elif not self.unavailable:
                self.log('lead_regroup_unavailable',reason='no_clear_straight_outside_junction')
                self.unavailable=True
        if self.waiting:
            distance=self.goal_s-lead_s+STOP_BUFFER_M
            command=signal_limit('Red',max(0.,distance),lead_speed)
            # This is a slow-down point, not a virtual red stop. Actual signals
            # and following/collision limits are still combined separately.
            cruise=REGROUP_CRAWL_MPS if blocked else min(
                REGROUP_REJOIN_MAX_MPS,max(REGROUP_CRAWL_MPS,ego_speed*.6))
            cap=max(cruise,command['max_speed_mps'])
            result.update(active=True,goal_s=round(self.goal_s,3),
                          max_speed_mps=cap,emergency=False,hold=False,
                          action='rolling_rejoin' if not blocked else 'rolling_regroup')
        return result
