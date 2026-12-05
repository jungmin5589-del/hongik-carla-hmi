"""Small scalar controls; distances are bumper gaps and speeds are m/s."""
import math


def convoy_limits(members,distance=None):
    """Share a column's measured slowdown before a short-gap brake wave arrives.

    Members are (unwrapped route distance, measured m/s, half length).
    This only caps speed or requests braking; it never accelerates through a
    local following limit, changes physics, or suppresses collision sensing.
    """
    if not members:return float('inf'),False
    ordered=sorted(m for m in members if distance is None or m[0]>=distance)
    if not ordered:return float('inf'),False
    # Information travels backwards from the obstruction. A slow rear re-entry
    # must not brake vehicles ahead of it or prevent their physical arrival.
    ceiling=min((max(0.,v)+2.5*i for i,(_,v,_) in enumerate(ordered) if i),default=float('inf'))
    brake=False
    for rear,front in zip(ordered,ordered[1:]):
        gap=front[0]-rear[0]-rear[2]-front[2]
        # At rest the front must be able to pull away and restore a short gap.
        # Local following still holds the rear vehicle until that space opens.
        if rear[1]>.5 and imminent_contact(rear[1],front[1],gap,minimum_gap=3.,horizon=2.5):
            brake=True
    return ceiling,brake

def following_speed(speed,leader_speed,gap,desired_gap=7.,preferred=25.,reaction=.35,minimum_gap=2.5):
    if gap<=minimum_gap:return 0.
    gap=max(0.,gap);leader_speed=max(0.,leader_speed);speed=max(0.,speed)
    # A reaction allowance and differential braking bound supplement gap tracking.
    b=4.;room=max(0.,gap-minimum_gap)
    safe=max(0.,-b*reaction+math.sqrt((b*reaction)**2+leader_speed**2+2*b*room))
    nominal=max(0.,leader_speed+.55*(gap-desired_gap))
    return min(max(0.,preferred),nominal,safe)

def imminent_contact(speed,leader_speed,gap,minimum_gap=1.5,horizon=1.5):
    closing=max(0.,speed-leader_speed)
    return gap<minimum_gap or closing>.5 and gap/closing<horizon


def close_trial_following(profile,practice=False):
    """Only the two deliberate near-following simulator stimuli use this envelope.

    Background traffic and ordinary driving retain the normal braking margins.
    These are simulation control settings, not a road-driving recommendation.
    """
    return dict(reaction=.06,minimum_gap=.35) if profile in ('congestion','night') and not practice else {}

def longitudinal(speed,target,previous_target,dt,emergency=False,running=True):
    if not running or emergency:return 0.,1.,0.
    # A stop uses the current measured speed, never a stale positive integral.
    target=max(0.,target)
    goal=min(target,previous_target+1.6*max(0.,dt)) if target>previous_target else target
    error=goal-speed
    if goal<.05:return 0.,min(1.,.4+speed*.25),goal
    if error<-.03:return 0.,min(1.,-error*.55),goal
    if error<=0:return 0.,0.,goal
    return min(.65,max(0.,.10+.38*error)),0.,goal


def driving_step(previous_stamp,stamp,was_running,running):
    """A paused/setup interval is not a stale moving-vehicle control interval."""
    if previous_stamp is None or not was_running or not running:return 0.
    return max(0.,stamp-previous_stamp)


def trial_stop_due(elapsed,outcome_phase='idle',study_phase='idle',duration=300.):
    """A trial deadline must not brake in the middle of an accepted request.

    The request controller owns its finite timeout and actual-result stop.
    Pending requests have not begun an outcome yet, but need the same protection.
    """
    if outcome_phase in ('stopping','complete'):return True
    if elapsed<duration:return False
    if study_phase in ('queued','applying','observing'):return False
    return outcome_phase=='idle'
