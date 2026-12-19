"""Simulated RGB-D scene inventory and relative geometry, not open-world recognition."""
import math
import numpy as np
from simvla.visibility_recovery import search_visible_cube, BODY_ID_MASK
from simvla.language.parser import COLORS


def observed_bounds(frame, body_id):
    """Unproject visible pixels and report surface bounds, not hidden extents."""
    depth = np.asarray(frame.depth_buffer)
    seg = np.asarray(frame.segmentation)
    if depth.shape != (frame.height,frame.width) or seg.shape != depth.shape:
        return None
    valid = (seg >= 0) & ((seg.astype(np.int64)&BODY_ID_MASK)==int(body_id))
    valid &= np.isfinite(depth) & (depth >= 0) & (depth < .99999)
    y,x = np.where(valid)
    if len(x) < 10:
        return None
    # Bounded deterministic sampling of the mask.
    stride = max(1,len(x)//6000)
    x,y = x[::stride],y[::stride]
    clip = np.stack([2*(x+.5)/frame.width-1,1-2*(y+.5)/frame.height,
                     2*depth[y,x]-1,np.ones(len(x))])
    try:
        inverse = np.linalg.inv(np.asarray(frame.proj_matrix).reshape(4,4,order="F") @
                               np.asarray(frame.view_matrix).reshape(4,4,order="F"))
    except (ValueError,np.linalg.LinAlgError):
        return None
    world = inverse @ clip
    good = np.isfinite(world).all(axis=0) & (np.abs(world[3])>1e-9)
    if good.sum() < 10:
        return None
    xyz = (world[:3,good]/world[3,good]).T
    low,high = np.percentile(xyz,[2,98],axis=0)
    return {"visible_pixels":int(valid.sum()),"surface_min_xyz_m":low.tolist(),
            "surface_max_xyz_m":high.tolist(),"visible_span_xyz_m":(high-low).tolist()}


def cube_observations(env, detector):
    """Fresh camera localization of named cubes, never ground-truth cube poses."""
    result = {}
    for color in COLORS:
        name = color+"_cube"
        if name not in env.bodies:
            continue
        observation = search_visible_cube(env,detector,color,int(env.bodies[name]))
        detection = observation.detection
        if detection is not None:
            center = tuple(float(v) for v in detection.center_position)
            if len(center)==3 and all(math.isfinite(v) for v in center):
                result[color] = center
    return result


def describe_scene(env, detector):
    frame = env.capture()
    cubes = cube_observations(env,detector)
    entities = []
    for name, body in env.bodies.items():
        if not (name.endswith("_cube") or name.endswith("_container") or name.startswith("obstacle_")):
            continue
        kind = "cube" if name.endswith("_cube") else "container" if name.endswith("_container") else "obstacle"
        color = name.split("_")[0] if kind != "obstacle" else None
        bounds = observed_bounds(frame,body)
        entities.append({"name":name,"category":kind,"color":color,
                         "semantic_source":"known simulator entity class",
                         "visible":bounds is not None or (kind=="cube" and color in cubes),
                         "shape_prior":"box" if kind in {"cube","obstacle"} else "open box",
                         "nominal_cube_side_m":.04 if kind=="cube" else None,
                         "camera_center_xyz_m":cubes.get(color) if kind=="cube" else None,
                         "primary_view_surface":bounds})
    relationships = []
    for a,pa in cubes.items():
        for b,pb in cubes.items():
            if a==b: continue
            relationships.append({"subject":a+"_cube","object":b+"_cube",
                                  "left_of":pa[0]<pb[0]-.005,
                                  "distance_xy_m":math.dist(pa[:2],pb[:2])})
    return {"entities":entities,"cube_centers_xyz_m":cubes,"relationships":relationships,
            "limitations":"Known simulation classes; visible RGB-D surface extents, not unknown shape reconstruction."}
