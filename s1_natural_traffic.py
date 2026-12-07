"""Seeded S1 traffic variety and conservative physical overtaking returns."""
import math
import random
from native_alignment import route_gap

MERGE_SECONDS = 7.0


def configure(vehicles, seed):
    rng = random.Random(seed)
    for item in vehicles:
        if item['role'] in ('ego', 'lead'):
            continue
        item.update(natural_flow=True, traffic_gap_m=rng.uniform(5., 15.),
                    speed_bias_kph=rng.uniform(-2.5, 2.5),
                    speed_phase=rng.uniform(0., math.tau),
                    free_speed_kph=item['speed'], original_offset=item['offset'],
                    return_enabled=False)
    # Independent seed preserves the existing spacing/speed random sequence.
    # Sample each visible/pool group so ordinary intro traffic can also return.
    returns = random.Random(seed ^ 0x51A7)
    for role in ('ambient', 'fast'):
        candidates = [v for v in vehicles if v['role'] == role and v['offset'] < 0.]
        if not candidates:
            continue
        count = max(1, round(len(candidates) / 3.))
        for item in returns.sample(candidates, count):
            item['return_enabled'] = True
            item['return_after_m'] = returns.uniform(12., 24.)


def configure_releases(vehicles, passing, trucks):
    for lane, flow in [(-1, passing), *trucks.items()]:
        members=[v for v in vehicles if
                 (v['role']=='fast' if lane==-1 else
                  v['role']=='truck' and v['formation_lane']==lane)]
        flow.headways=tuple(v['extent'].x+members[(i+1)%len(members)]['extent'].x+
                            members[(i+1)%len(members)]['traffic_gap_m']
                            for i,v in enumerate(members))
        flow.slot_clearance=max(v['extent'].x for v in members)*2.+5.


def varied_speed(item, preferred, elapsed):
    if not item.get('natural_flow'):
        return preferred
    return max(0., preferred + item['speed_bias_kph'] +
               math.sin(elapsed * .09 + item['speed_phase']))


def merge_clear(route, item, vehicles, current):
    """Both swept lanes must have room for the remaining manoeuvre."""
    actor_id = item['actor'].id
    if actor_id not in current:
        return False
    speed = current[actor_id][0]
    for other in vehicles:
        if other is item or other.get('staged_intro') or other.get('staged_fast'):
            continue
        state = current.get(other['actor'].id)
        if state is None:
            return False
        other_speed, offset = state
        if offset < -route.width - item['extent'].y - other['extent'].y - .3:
            continue
        if offset > item['extent'].y + other['extent'].y + .3:
            continue
        delta = route_gap(route, other['s'], item['s'])
        bumper = abs(delta) - item['extent'].x - other['extent'].x
        closing = max(0., speed - other_speed) if delta >= 0 else max(0., other_speed - speed)
        if bumper < max(10., closing * MERGE_SECONDS + 5.):
            return False
    return True


def update_merges(route, vehicles, current, lead, dt, driving, allow_start, log):
    active = next((v for v in vehicles if 0. < v.get('merge_progress', 0.) < 1.), None)
    for item in vehicles:
        if (item['role'] not in ('fast', 'ambient') or not item.get('natural_flow') or
                item.get('staged_intro') or item.get('staged_fast') or
                item['original_offset'] > -.5 * route.width):
            continue
        progress = item.get('merge_progress', 0.)
        if progress >= 1. or not driving:
            continue
        if progress == 0.:
            if not item.get('return_enabled',False) or active is not None or not allow_start:
                continue
            ahead = route_gap(route, item['s'], lead['s']) - item['extent'].x - lead['extent'].x
            if not item.get('return_after_m',12.) <= ahead <= 100.:
                continue
        clear = merge_clear(route, item, vehicles, current)
        item['merge_blocked'] = not clear
        if not clear:
            continue
        if progress == 0.:
            active = item
            log('traffic_return_started', actor_id=item['actor'].id,
                from_lane=1, to_lane=2, ahead_of_novice_m=round(ahead, 3),
                planned_return_after_m=round(item.get('return_after_m',12.),3))
        progress = min(1., progress + min(.1, max(0., dt)) / MERGE_SECONDS)
        item['merge_progress'] = progress
        u = progress * progress * (3. - 2. * progress)
        item['offset'] = item['original_offset'] * (1. - u)
        if progress == 1.:
            active = None
            log('traffic_return_completed', actor_id=item['actor'].id, to_lane=2)


def reset_return(item):
    if item.get('natural_flow'):
        item['offset'] = item['original_offset']
        item['merge_progress'] = 0.
        item['merge_blocked'] = False
