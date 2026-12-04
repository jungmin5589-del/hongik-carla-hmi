"""Scripted lapses and delayed corrections, not a medical/perception model."""
import math

PERIODS=(24.,27.,23.,30.)
DRIFTS=(-2.45,-2.50,.58,-2.45)


def ease(a,b,t,start,end):
    u=max(0.,min(1.,(t-start)/(end-start)))
    return a+(b-a)*u*u*(3.-2.*u)


def drowsy_targets(elapsed,settled=False):
    if elapsed<=30.:return 35.,0.
    t=(elapsed-30.)%sum(PERIODS);episode=0
    while t>=PERIODS[episode]:t-=PERIODS[episode];episode+=1
    base=ease(35.,32.,elapsed,30.,40.)+.7*math.sin((elapsed-30.)*.13)
    if settled:return base,0.
    drift=DRIFTS[episode];overshoot=.16 if drift<0. else -.12
    if t<6.:offset=ease(0.,drift,t,0.,6.)
    elif t<9.5:offset=drift
    elif t<14.1:offset=ease(drift,overshoot,t,9.5,14.1)
    elif t<15.6:offset=ease(overshoot,0.,t,14.1,15.6)
    else:offset=0.
    # A gradual loss of speed, a brief brake at the delayed correction, then
    # a finite recovery. Quiet intervals differ between episodes.
    slowdown=ease(0.,16.,t,0.,6.)-ease(0.,16.,t,10.5,16.)
    brake=ease(0.,2.5,t,9.5,10.3)-ease(0.,2.5,t,10.5,13.5)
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
