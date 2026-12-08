"""Stage the slow lead off-road until the 90-second S1 introduction ends."""
from native_alignment import route_gap
from traffic_intro import CONGESTION_INTRO_SECONDS,lead_targets

# Keep the original Town04 highway, beginning on its long straight.
EGO_START=600.


def due(lead,elapsed,driving):
    return bool(driving and lead.get('staged_lead') and elapsed>=CONGESTION_INTRO_SECONDS)


def present(lead,frame):
    return not lead.get('staged_intro') and frame>lead.get('recycle_until_frame',-1)


def arrival_slot(route,vehicles,ego_s,ego_speed_kph):
    lead=vehicles[1]
    # At 90 km/h reserve at least five seconds of distance, never insert at 10 m.
    gap=max(125.,max(0.,ego_speed_kph)/3.6*5.)
    centers=lead['extent'].x+vehicles[0]['extent'].x
    for extra in range(0,101,20):
        s=ego_s+gap+centers+extra
        if not getattr(route,'closed',False) and s>route.length-150.:return None
        occupied=any(v is not lead and not v.get('staged_intro') and not v.get('staged_fast')
            and abs(v['offset']-lead['offset'])<v['extent'].y+lead['extent'].y+.5
            and abs(route_gap(route,v['s'],s))<v['extent'].x+lead['extent'].x+25.
            for v in vehicles)
        if not occupied:return s
    return None


def target(elapsed):
    speed,_=lead_targets('congestion',max(elapsed,CONGESTION_INTRO_SECONDS+10.))
    _,offset=lead_targets('congestion',elapsed)
    return speed,offset
