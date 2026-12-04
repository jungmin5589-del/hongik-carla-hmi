"""Publish only settled, above-road vehicle snapshots to the navigation map."""


def navigation_actor_id(item):
    # A hidden rear re-entry is a new visual lifetime. Reusing the physical ID
    # makes the browser tween the old far-ahead mesh across the entire map.
    actor=item['actor'].id;generation=item.get('recycle_count',0)
    return str(actor)+':entry-'+str(generation) if generation else actor


def visible_vehicle_snapshot(item, snapshot, ego_z):
    if item.get('staged_intro') or item.get('staged_fast'):
        return None
    if snapshot.frame <= item.get('recycle_until_frame', -1):
        return None
    actor = snapshot.find(item['actor'].id)
    if actor is None or abs(actor.get_transform().location.z-ego_z) > 8.:
        return None
    return actor
