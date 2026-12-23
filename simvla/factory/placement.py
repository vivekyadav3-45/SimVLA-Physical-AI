"""Pure geometry and verification for simulation-only placement."""
import math

# Start at tray center, then sides, then corners; still use nine distinct slots.
SLOTS=((0.,0.),(-.064,0.),(0.,-.064),(0.,.064),(.064,0.),
       (-.064,-.064),(-.064,.064),(.064,-.064),(.064,.064))
TRAY_FLOOR=.008
TRAY_RELEASE_BOTTOM=.045

def release_target(ee,low,high,xy,bottom):
    """Translate gripper so observed object bounds, not gripper, reach target."""
    values=tuple(ee)+tuple(low)+tuple(high)+tuple(xy)+(bottom,)
    if not all(math.isfinite(v) for v in values) or any(a>b for a,b in zip(low,high)):
        raise ValueError("Invalid placement geometry.")
    center=((low[0]+high[0])/2,(low[1]+high[1])/2)
    return [ee[0]+xy[0]-center[0],ee[1]+xy[1]-center[1],ee[2]+bottom-low[2]]

def fits_xy(low,high,xy,half,margin=0.):
    return all(math.isfinite(v) for v in (*low,*high,*xy,half,margin)) and all(
        xy[i]-half+margin<=low[i]<=high[i]<=xy[i]+half-margin for i in (0,1))

def motion_stable(linear,angular):
    return (len(linear)==3 and len(angular)==3 and all(math.isfinite(v) for v in (*linear,*angular))
            and math.sqrt(sum(v*v for v in linear))<=.025
            and math.sqrt(sum(v*v for v in angular))<=.35)

def floor_support_contacts(contacts,floor):
    # getContactPoints(bodyA=part, bodyB=tray): on-B point (6), normal on B (7).
    # A sidewall contact is not proof of support at the tray floor.
    return sum(1 for point in contacts
               if abs(float(point[6][2])-floor)<=.004 and float(point[7][2])>=.6)

def settled(low,high,linear,angular,xy,half,floor,contact):
    # Rotated collision-shape AABBs are conservative. Actual floor support
    # is independently required; no relaxation of linear/angular speed.
    return (fits_xy(low,high,xy,half) and floor-.012<=low[2]<=floor+.010
            and low[2]<=high[2]<=floor+.105
            and motion_stable(linear,angular) and bool(contact))

def grasp_constraint_frames(client,parent_pos,parent_orn,child_pos,child_orn):
    """Frames have equal world pose at creation; no enforced pose jump."""
    inv_pos,inv_orn=client.invertTransform(parent_pos,parent_orn)
    local_pos,local_orn=client.multiplyTransforms(inv_pos,inv_orn,child_pos,child_orn)
    return {"parentFramePosition":local_pos,"parentFrameOrientation":local_orn,
            "childFramePosition":[0,0,0],"childFrameOrientation":[0,0,0,1]}
