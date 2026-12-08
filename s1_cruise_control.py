"""User-approved S1 free-road speed tracking; never used while following a lead."""
from vehicle_following import longitudinal,smooth_longitudinal,THROTTLE_RATE,THROTTLE_RELEASE,BRAKE_RATE,BRAKE_RELEASE

# 2026-12-08 user approval: S1 introduction only. MH output limits are unchanged.
THROTTLE_MAX=.75
INTEGRAL_MAX=.65


def control(speed,target,previous_target,dt,previous_pedals=(0.,0.),integral=0.,emergency=False,running=True):
    if emergency or not running or target<89.9/3.6:
        return (*smooth_longitudinal(speed,target,previous_target,dt,previous_pedals,emergency,running),0.)
    _,_,goal=longitudinal(speed,target,previous_target,dt,emergency,running)
    dt=max(0.,dt);error=goal-speed
    proposed=max(0.,min(INTEGRAL_MAX,integral+.08*error*dt))
    command=.10+.38*error+proposed
    # Do not wind up the integrator while the pedal is saturated.
    if not (command>THROTTLE_MAX and error>0):integral=proposed
    throttle=max(0.,min(THROTTLE_MAX,.10+.38*error+integral))
    brake=min(1.,-error*.55) if error<-.7 else 0.
    if brake:throttle=0.
    pt,pb=previous_pedals
    throttle=pt+max(-THROTTLE_RELEASE*dt,min(THROTTLE_RATE*dt,throttle-pt))
    brake=pb+max(-BRAKE_RELEASE*dt,min(BRAKE_RATE*dt,brake-pb))
    return max(0.,min(THROTTLE_MAX,throttle)),max(0.,brake),goal,integral
