"""Reserve physical re-entry space against all vehicles, including lapped cars."""
from native_alignment import route_gap


def entry_slot_clear(route,item,destination,offset,speed,vehicles,current):
    for other in vehicles:
        if other is item or other.get('staged_intro') or other.get('staged_fast'):
            continue
        state=current.get(other['actor'].id)
        if state is None:return False
        other_speed,other_offset=state
        if abs(other_offset-offset)>item['extent'].y+other['extent'].y+.3:
            continue
        gap=route_gap(route,other['s'],destination)
        convoy=(item['role']=='truck' and other['role']=='truck' and
                item.get('formation_lane')==other.get('formation_lane'))
        margin=1.5 if convoy else 2.5
        closing=max(0.,speed-other_speed) if gap>=0. else max(0.,other_speed-speed)
        required=item['extent'].x+other['extent'].x+max(margin,closing*2.)
        if abs(gap)<required:return False
    return True
