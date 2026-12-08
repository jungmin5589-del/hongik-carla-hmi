"""Decorative native CARLA driver; no controller, physics or vehicle-force input."""
import numpy as np
import carla
from pedestrian_gesture import swing_between,carla_rotation

DRIVER_MODELS={'congestion':'walker.pedestrian.0023','night':'walker.pedestrian.0016'}
# Calibrated for the left front seat of the native Nissan Micra.
SEAT=carla.Location(x=.12,y=-.32,z=.54)

def seated_pose(rest):
    """Bend limbs in component space, retaining original joint lengths."""
    result=[]
    for side in ('L','R'):
        for parent_name,upper_name,lower_name,end_name,first,second in (
            ('crl_hips__C','crl_thigh__'+side,'crl_leg__'+side,'crl_foot__'+side,[.42,0,-.04],[.14,0,-.43]),
            ('crl_shoulder__'+side,'crl_arm__'+side,'crl_foreArm__'+side,'crl_hand__'+side,[.19,0,-.20],[.25,0,.10])):
            parent=rest[parent_name];upper=rest[upper_name];lower=rest[lower_name];end=rest[end_name]
            pm=np.array(parent.component.get_matrix())[:3,:3]
            um=np.array(upper.component.get_matrix());lm=np.array(lower.component.get_matrix());em=np.array(end.component.get_matrix())
            lift=swing_between(lm[:3,3]-um[:3,3],first)
            ur=lift@um[:3,:3]
            bend=swing_between(lift@(em[:3,3]-lm[:3,3]),second)
            lr=bend@lift@lm[:3,:3]
            result.extend([(upper_name,carla.Transform(upper.relative.location,carla_rotation(pm.T@ur))),
                           (lower_name,carla.Transform(lower.relative.location,carla_rotation(ur.T@lr)))])
            if end_name.startswith('crl_foot'):
                result.append((end_name,carla.Transform(end.relative.location,carla_rotation(lr.T@em[:3,:3]))))
    return result

class LeadDriver:
    def __init__(self,world,vehicle,profile='congestion'):
        self.actor=None
        self.model=DRIVER_MODELS[profile]
        if vehicle.type_id!='vehicle.nissan.micra':raise ValueError('Driver seat is calibrated only for Nissan Micra')
        bp=world.get_blueprint_library().find(self.model)
        bp.set_attribute('role_name','hongik_native_lead_driver')
        if bp.has_attribute('is_invincible'):bp.set_attribute('is_invincible','true')
        # Start clear of the vehicle; disable the decorative actor's collisions
        # before moving it into the cabin. Never disable vehicle/sensor collisions.
        actor=world.spawn_actor(bp,carla.Transform(carla.Location(z=3.)),attach_to=vehicle,attachment_type=carla.AttachmentType.Rigid)
        self.actor=actor
        try:
            actor.set_collisions(False);actor.set_simulate_physics(False);actor.set_enable_gravity(False)
            for _ in range(3):
                bones={b.name:b for b in actor.get_bones().bone_transforms}
                if 'crl_hips__C' in bones:break
                world.wait_for_tick(1.)
            actor.set_bones(carla.WalkerBoneControlIn(seated_pose(bones)));actor.show_pose()
            # Attached actors accept a parent-relative transform in this runtime.
            actor.set_transform(carla.Transform(carla.Location(x=SEAT.x,y=SEAT.y,z=SEAT.z)))
        except Exception:
            self.destroy();raise
    def destroy(self):
        if self.actor is not None:
            try:self.actor.destroy()
            except RuntimeError:pass
            self.actor=None
