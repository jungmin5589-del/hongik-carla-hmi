"""Scripted lapses and delayed corrections, not a medical/perception model."""
import math

PERIODS=(48.,54.,50.)
DRIFTS=(-2.55,-2.65,-2.50)


def ease(a,b,t,start,end):
    u=max(0.,min(1.,(t-start)/(end-start)))
    return a+(b-a)*u*u*(3.-2.*u)


def drowsy_targets(elapsed,settled=False):
    if elapsed<=30.:return 35.,0.
    t=(elapsed-30.)%sum(PERIODS);episode=0
    while t>=PERIODS[episode]:t-=PERIODS[episode];episode+=1
    base=ease(35.,38.,elapsed,30.,40.)+1.2*math.sin((elapsed-30.)*.17)
    if settled:return base,0.
    drift=DRIFTS[episode]
    if t<6.:offset=ease(0.,drift,t,0.,6.)
    elif t<19.:
        # Stay across the lane boundary for 13 seconds, with small irregular
        # corrections inside the adjacent lane instead of a perfectly held pose.
        envelope=math.sin(math.pi*(t-6.)/13.)**2
        offset=drift+envelope*(.15*math.sin((t-6.)*1.1)+.07*math.sin((t-6.)*2.3))
    elif t<25.:offset=ease(drift,.38,t,19.,25.)
    elif t<31.:offset=ease(.38,-2.25,t,25.,31.)
    elif t<34.:offset=-2.25
    elif t<40.:offset=ease(-2.25,0.,t,34.,40.)
    else:offset=0.
    # Lateral wandering is the stimulus. Do not replace it with prolonged crawl.
    slowdown=ease(0.,4.,t,0.,6.)-ease(0.,4.,t,19.,25.)
    brake=ease(0.,1.5,t,19.,20.)-ease(0.,1.5,t,20.,23.)
    return base-slowdown-brake,offset



def clear_lateral_target(current,target,lead_half_width,neighbors):
    """Hold a sweep when an actually adjacent car occupies its lateral path.

    Neighbors contain relative arc distance, actual offset, combined half-length
    and neighbor half-width. Ordinary following cars remain behind the footprint.
    """
    for ds,offset,half_lengths,half_width in neighbors:
        if (abs(ds)<half_lengths+.5 and
                abs(target-offset)<lead_half_width+half_width+.4 and
                abs(target-offset)+.02<abs(current-offset)):
            return current
    return target
