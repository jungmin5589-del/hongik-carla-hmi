"""A fixed dense fleet joins from behind after the ordinary driving minute."""
from traffic_intro import CONGESTION_INTRO_SECONDS,FAST_HEADWAYS


def arrival_plan(vehicles,ego_s,ego_speed_kph):
    """Reserve rear lane slots; visible cars are never repositioned."""
    result=[]
    for lane in (-1,1,2):
        fleet=sorted((v for v in vehicles if v.get('staged_intro') and v['role'] in ('fast','truck') and
                      (-1 if v['role']=='fast' else v['formation_lane'])==lane),key=lambda v:v['flow_index'])
        offset=fleet[0]['offset'] if fleet else 0.
        occupied=[v['s'] for v in vehicles if not v.get('staged_intro') and not v.get('staged_fast') and abs(v['offset']-offset)<1.]
        relative=-22. if lane==-1 else -16.+(2. if lane==2 else 0.)
        for index,v in enumerate(fleet):
            spacing=FAST_HEADWAYS[index%len(FAST_HEADWAYS)] if lane==-1 else 14.
            clearance=9. if lane==-1 else 13.9
            while any(abs(ego_s+relative-s)<clearance for s in occupied):relative-=spacing
            seed=min(92.,max(60.,ego_speed_kph+30.)) if lane==-1 else min(65.,max(45.,ego_speed_kph+15.))
            result.append(dict(item=v,s=ego_s+relative,speed_kph=seed))
            occupied.append(ego_s+relative)
            if v.get('natural_flow') and index+1<len(fleet):
                rear=fleet[index+1]
                spacing=v['extent'].x+rear['extent'].x+rear['traffic_gap_m']
            relative-=spacing
    return result


def traffic_readiness(vehicles,ego_s,elapsed,frame=None):
    active=[v for v in vehicles if not v.get('staged_intro') and not v.get('staged_fast') and
            (frame is None or v.get('recycle_until_frame',-1)<frame)]
    left_offsets=[v['s']-ego_s for v in active if v['role']=='fast' and v.get('merge_progress',0.)<.25]
    left=sum(-35.<d<90. for d in left_offsets)
    left_front=any(-5.<d<35. for d in left_offsets)
    left_rear=any(-35.<d<=-5. for d in left_offsets)
    counts={};alongside={}
    for lane in (1,2):
        offsets=[v['s']-ego_s for v in active if v['role']=='truck' and v['formation_lane']==lane]
        counts[str(lane)]=sum(-50.<d<80. for d in offsets)
        alongside[str(lane)]=any(-8.<d<28. for d in offsets)
    ready=elapsed>=CONGESTION_INTRO_SECONDS and left>=2 and left_front and left_rear and all(counts[str(k)]>=3 and alongside[str(k)] for k in (1,2))
    return dict(ready=ready,left_fast_count=left,left_front=left_front,left_rear=left_rear,right_near_counts=counts,right_alongside=alongside,
                phase='intro' if elapsed<CONGESTION_INTRO_SECONDS else 'blocked' if ready else 'arriving')
