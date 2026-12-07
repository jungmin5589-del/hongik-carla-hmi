"""Localized rear-surface reflection for the lab RGB cameras during S1 high beams."""
import math
import numpy as np

def rear_panel(transform,box):
    # Use the central painted panel below the rear glass; all points are in CARLA world coordinates.
    import carla
    extent=box.extent
    local_pose=carla.Transform(box.location,box.rotation)
    pose=np.asarray(transform.get_matrix()) @ np.asarray(local_pose.get_matrix())
    corners=np.array([[-extent.x,side*extent.y*.75,height*extent.z,1.] for side,height in
                      [(-1,-.48),(1,-.48),(1,.14),(-1,.14)]])
    return corners @ pose.T

def illuminate(rgb,inverse_camera,fov,panel):
    """Project a soft-edged reflected beam; pixels outside the panel retain sensor exposure."""
    h,w=rgb.shape[:2]
    local=panel @ np.asarray(inverse_camera).T
    if np.min(local[:,0])<=.1:return rgb
    focal=w/(2*math.tan(math.radians(fov)/2))
    points=np.column_stack((w/2+focal*local[:,1]/local[:,0],h/2-focal*local[:,2]/local[:,0]))
    left,top=np.maximum([0,0],np.floor(points.min(axis=0))).astype(int)
    right,bottom=np.minimum([w,h],np.ceil(points.max(axis=0))).astype(int)
    if right<=left or bottom<=top:return rgb
    # Surface coordinates on the projected rear panel. Restrict work to its image rectangle.
    center=points.mean(axis=0)
    horizontal=(points[1]+points[2]-points[0]-points[3])*.25
    vertical=(points[2]+points[3]-points[0]-points[1])*.25
    det=horizontal[0]*vertical[1]-horizontal[1]*vertical[0]
    if abs(det)<1:return rgb
    yy,xx=np.ogrid[top:bottom,left:right]
    u=((xx-center[0])*vertical[1]-(yy-center[1])*vertical[0])/det
    v=((yy-center[1])*horizontal[0]-(xx-center[0])*horizontal[1])/det
    edge=np.clip((1-u*u)*3,0,1)*np.clip((1-v*v)*2,0,1)
    lobes=np.exp(-((np.abs(u)-.44)/.52)**2-v*v*.9)
    strength=edge*(.38+.62*lobes)/(1+(local[:,0].mean()/18)**2)
    result=rgb.copy()
    patch=rgb[top:bottom,left:right].astype(np.float32)/255.
    # Diffuse plus retroreflective return. Roll off toward white and retain paint detail.
    glow=(1-np.exp(-2.25*strength))[...,None]
    result[top:bottom,left:right]=np.rint(255*(patch+(1-patch)*glow*np.array([1.,.98,.93])))
    return result
