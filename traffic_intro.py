"""Shared ON/OFF stimulus: ordinary traffic first, then a continuous transition."""
ONSET_SECONDS=30.
DROWSY_ALERT_DELAY_SECONDS=60.
INTRO_GAP=24.
NOVICE_GAP=10.
NOVICE_ONSET_GAP=NOVICE_GAP+1.2
DROWSY_GAP=8.
CONGESTION_INTRO_SECONDS=90.
CONGESTION_INTRO_SPEED=90.
CONGESTION_INTRO_GAP=65.
CONGESTION_LEAD_BRAKE_SECONDS=10.
CONGESTION_GAP_TRANSITION_SECONDS=5.

# Fixed ordinary traffic, in route metres and lane-width multiples.
# Starts clear of both dense fleets while their suspensions settle.
# Different steady speeds produce gradual approaches and overtakes.
AMBIENT_TRAFFIC=(
 (17.5,-1,94.),(-18.75,-1,92.),
 (103.,1,84.),(-70.,1,86.),
 (112.,2,88.),(-65.,2,85.),
)

def intro_seconds(profile):
 return CONGESTION_INTRO_SECONDS if profile=='congestion' else ONSET_SECONDS

def intro_gap(profile):
 return CONGESTION_INTRO_GAP if profile=='congestion' else INTRO_GAP

def cruise_speed(profile,practice=False):
 return CONGESTION_INTRO_SPEED if profile=='congestion' and not practice else 35.
def blend(a,b,t,start=30.,end=45.):
 u=min(1.,max(0.,(t-start)/(end-start)));u=u*u*(3.-2.*u)
 return a+(b-a)*u

def lead_targets(profile,elapsed,practice=False,settled=False):
 import math
 if practice:return 30.,0.
 if profile=='congestion':
  start=intro_seconds(profile);t=max(0.,elapsed-start);ramp=blend(0.,1.,elapsed,start,start+15.)
  # A brief, visible hesitation with finite braking, never an instant stop.
  cycle=t%43.
  dip=blend(0.,1.,cycle,14.,18.)-blend(0.,1.,cycle,20.,25.)
  speed=30.+4.*math.sin(t*.28)-15.*dip
  lateral=.54*math.sin(t*.49)+.16*math.sin(t*.91)
  # Close the requested gap first; actual following/braking guards still win.
  # Shorter lead slowdown makes the approaching queue more distinct, with no step.
  speed_ramp=blend(0.,1.,elapsed,start,start+CONGESTION_LEAD_BRAKE_SECONDS)
  return CONGESTION_INTRO_SPEED+speed_ramp*(speed-CONGESTION_INTRO_SPEED),ramp*lateral
 from drowsy_driver import drowsy_targets
 return drowsy_targets(elapsed,settled)

# Fixed fleet fills the rear/forward corridor without a 300 m startup hole.
# Passing windows are spatial and independent of passenger button clicks.
FAST_REAR=120.
FAST_FRONT=240.
FAST_HEADWAYS=(17.,19.,18.,20.,17.5,19.5)
FAST_COUNT=24
FAST_CYCLE=sum(FAST_HEADWAYS[i%len(FAST_HEADWAYS)] for i in range(FAST_COUNT))

def fast_positions():
 positions=[];s=-FAST_REAR
 for i in range(FAST_COUNT):
  positions.append(s);s+=FAST_HEADWAYS[i%len(FAST_HEADWAYS)]
 return positions


def passing_speed(index,elapsed,profile='congestion'):
 import math
 if profile!='congestion':return 51.+(index%3)*4.+2.*math.sin(elapsed*.08+index)
 return blend(90.,91.,elapsed,CONGESTION_INTRO_SECONDS,CONGESTION_INTRO_SECONDS+15.)+(index%3-1)*2.+math.sin(elapsed*.06+index)

def following_gap(profile,elapsed):
 start=intro_seconds(profile)
 duration=CONGESTION_GAP_TRANSITION_SECONDS if profile=='congestion' else 15.
 return blend(intro_gap(profile),NOVICE_GAP if profile=='congestion' else DROWSY_GAP,elapsed,start,start+duration)

def truck_formation(relative,elapsed,lane=1):
 return relative+blend(45.,0.,elapsed,CONGESTION_INTRO_SECONDS,CONGESTION_INTRO_SECONDS+15.)+(6. if lane==2 else 0.)

def limited_offset(current,target,dt,rate=.5):
 return current+max(-rate*max(0.,dt),min(rate*max(0.,dt),target-current))


def large_vehicle_positions(lane):
 return tuple(-45.+i*14.+(7. if lane==2 else 0.) for i in range(10))

def large_vehicle_speed(lane,index,elapsed):
 # Both columns share a steady cruise, independent of chassis/index.
 return blend(90.,50.,elapsed,CONGESTION_INTRO_SECONDS,CONGESTION_INTRO_SECONDS+15.)


def convoy_speed(preferred,rear_speed,rear_center_gap,elapsed):
 # Preserve normal acceleration during the intro. Once the wall forms, a
 # faster leader also waits for its follower instead of opening a large slot.
 # A rear re-entry can leave a long temporary gap. Its spacing correction
 # must never order the front truck to stop suddenly and start a brake wave.
 correction=max(-.8,min(.8,.15*(15.5-rear_center_gap)))
 cap=max(0.,rear_speed+2.5+correction)
 return min(preferred,blend(preferred,cap,elapsed,CONGESTION_INTRO_SECONDS,CONGESTION_INTRO_SECONDS+15.))
