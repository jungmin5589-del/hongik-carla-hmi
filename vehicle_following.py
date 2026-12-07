"""Small scalar controls; distances are bumper gaps and speeds are m/s."""
import math

# Ego closing-speed damping. Without it the ego holds speed while closing on a slower
# leader and then brakes abruptly once the gap term catches up (s1 congestion, ~43 s,
# 2026-11-25 rig report). 1.0 starts the slowdown ~2 s earlier with ~4x less jerk in a
# replay of that run; it only lowers the target while closing, so steady following
# and opening gaps are unchanged.
EGO_CLOSING_GAIN=1.
# Closing speeds below this (m/s) are ignored: without it the one-sided term reacted to
# every small speed wobble and amplified downhill pedal chatter (s1 1:43~2:20, 19:44 run).
EGO_CLOSING_DEADBAND=.5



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

def following_speed(speed,leader_speed,gap,desired_gap=7.,preferred=25.,reaction=.35,minimum_gap=2.5,*,closing_gain=0.,closing_deadband=0.):
    if gap<=minimum_gap:return 0.
    gap=max(0.,gap);leader_speed=max(0.,leader_speed);speed=max(0.,speed)
    # A reaction allowance and differential braking bound supplement gap tracking.
    b=4.;room=max(0.,gap-minimum_gap)
    safe=max(0.,-b*reaction+math.sqrt((b*reaction)**2+leader_speed**2+2*b*room))
    closing=max(0.,speed-leader_speed-closing_deadband)
    nominal=max(0.,leader_speed+.55*(gap-desired_gap)-closing_gain*closing)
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


# Ego pedal smoothing (s1 1:43~2:20 downhill, 2026-11-25). Holding speed downhill needs a
# light brake; the plain controller then flips between brake and a >=0.10 throttle step every
# control cycle, which reaches the 6DOF surge as frame-to-frame fore-aft chatter. Here the
# throttle starts from zero and both pedals change at a bounded rate. Stops and emergencies
# are never delayed. Set EGO_PEDAL_SMOOTHING=False to restore the plain controller.
EGO_PEDAL_SMOOTHING=True
THROTTLE_RATE=1.   # pedal fraction per second (rise)
THROTTLE_RELEASE=3.  # lift off faster so throttle never overlaps a brake request for long
BRAKE_RATE=2.
BRAKE_RELEASE=4.   # a standing start lets go of the hold brake within ~0.25 s

def smooth_longitudinal(speed,target,previous_target,dt,previous_pedals=(0.,0.),emergency=False,running=True):
    throttle,brake,goal=longitudinal(speed,target,previous_target,dt,emergency,running)
    if not running or emergency or goal<.05:return throttle,brake,goal
    if throttle>0:
        error=goal-speed
        throttle=min(.65,.38*error+.10*min(1.,error/.5))
    dt=max(0.,dt);pt,pb=previous_pedals
    throttle=pt+max(-THROTTLE_RELEASE*dt,min(THROTTLE_RATE*dt,throttle-pt))
    brake=pb+max(-BRAKE_RELEASE*dt,min(BRAKE_RATE*dt,brake-pb))
    return max(0.,throttle),max(0.,brake),goal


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
