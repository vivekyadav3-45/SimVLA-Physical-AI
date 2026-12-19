"""Bounded RGB-D visibility recovery for the simulated four-cube scene."""
from dataclasses import dataclass
import math

import numpy as np


ALTERNATE_VIEWS = ("positive_y", "negative_y", "front", "rear")
BODY_ID_MASK = (1 << 24) - 1


@dataclass(frozen=True)
class RecoveredCube:
    color: str
    pixel: tuple[int, int]
    bbox: tuple[int, int, int, int]
    area: float
    body_id: int
    surface_position: tuple[float, float, float]
    center_position: tuple[float, float, float]


def _color_support(rgb, color):
    """Conservative RGB evidence, tolerant of darker visible cube surfaces."""
    r, g, b = rgb.astype(float).T
    if color == "red":
        return (r >= 55) & (r >= 1.35 * g) & (r >= 1.35 * b)
    if color == "blue":
        return (b >= 55) & (b >= 1.35 * r) & (b >= 1.35 * g)
    if color == "green":
        return (g >= 55) & (g >= 1.35 * r) & (g >= 1.35 * b)
    if color == "yellow":
        return (r >= 65) & (g >= 60) & (b <= 0.70 * np.minimum(r, g)) & (
            np.abs(r-g) <= 0.45 * np.maximum(r, g)
        )
    return np.zeros(len(rgb), dtype=bool)


def recover_body_cube(frame, color, body_id, cube_half_height=0.02):
    """Use only RGB, depth and visible segmentation pixels for a known cube ID.

    Require color evidence and a sufficiently complete visible horizontal top
    face before using its reconstructed centre. No simulator object pose or
    spawn-coordinate fallback is used.
    """
    rgb = np.asarray(frame.rgb)
    seg = np.asarray(frame.segmentation)
    depth = np.asarray(frame.depth_buffer)
    if rgb.shape != (frame.height, frame.width, 3) or seg.shape != depth.shape:
        return None
    if seg.shape != rgb.shape[:2]:
        return None
    body = (seg >= 0) & ((seg.astype(np.int64) & BODY_ID_MASK) == int(body_id))
    mask = body & np.isfinite(depth) & (depth >= 0) & (depth < 0.99999)
    ys, xs = np.where(mask)
    if len(xs) < 24:
        return None
    supported = _color_support(rgb[ys, xs], color)
    if int(supported.sum()) < max(10, math.ceil(len(xs) * 0.20)):
        return None

    # Vectorized OpenGL unprojection with the matrix from this exact camera.
    try:
        view = np.asarray(frame.view_matrix, dtype=float).reshape((4, 4), order="F")
        proj = np.asarray(frame.proj_matrix, dtype=float).reshape((4, 4), order="F")
        inv = np.linalg.inv(proj @ view)
    except (ValueError, np.linalg.LinAlgError):
        return None
    clip = np.stack((
        2.0 * (xs + 0.5) / frame.width - 1.0,
        1.0 - 2.0 * (ys + 0.5) / frame.height,
        2.0 * depth[ys, xs] - 1.0,
        np.ones(len(xs)),
    ), axis=0)
    world = inv @ clip
    valid = np.isfinite(world).all(axis=0) & (np.abs(world[3]) > 1e-9)
    if int(valid.sum()) < 24:
        return None
    points = (world[:3, valid] / world[3, valid]).T
    z_top = float(np.percentile(points[:, 2], 95))
    top = points[np.abs(points[:, 2] - z_top) <= 0.003]
    if len(top) < 16:
        return None
    lo = np.percentile(top[:, :2], 2, axis=0)
    hi = np.percentile(top[:, :2], 98, axis=0)
    span = hi - lo
    # A sliver behind the arm must not masquerade as the cube centre.
    if np.any(span < 0.65 * 2 * cube_half_height) or np.any(span > 0.065):
        return None
    surface = ((lo[0]+hi[0])/2, (lo[1]+hi[1])/2, float(np.median(top[:, 2])))
    center = (surface[0], surface[1], surface[2] - cube_half_height)
    if not all(math.isfinite(v) for v in center):
        return None
    return RecoveredCube(
        color=color, pixel=(int(np.median(xs)), int(np.median(ys))),
        bbox=(int(xs.min()), int(ys.min()), int(xs.max()-xs.min()+1), int(ys.max()-ys.min()+1)),
        area=float(len(xs)), body_id=int(body_id),
        surface_position=tuple(float(v) for v in surface),
        center_position=tuple(float(v) for v in center),
    )


@dataclass(frozen=True)
class VisibilitySearch:
    detection: object | None
    view: str | None
    method: str | None
    attempted_views: tuple[str, ...]

    def to_dict(self, color):
        return {
            "object_color": color, "found": self.detection is not None,
            "camera_view": self.view, "method": self.method,
            "attempted_views": list(self.attempted_views),
        }


def _valid_detection(detection, color, body_id):
    if detection is None or detection.color != color or detection.body_id != body_id:
        return False
    coords = np.asarray(detection.center_position, dtype=float)
    return coords.shape == (3,) and bool(np.isfinite(coords).all())


def search_visible_cube(env, detector, color, body_id):
    """Keep the proven primary detector; recover only when it fails."""
    attempted = ["primary"]
    frame = env.capture()
    detection = detector.find_color(frame, color, body_id=body_id)
    if _valid_detection(detection, color, body_id):
        return VisibilitySearch(detection, "primary", "original_color_detector", tuple(attempted))
    detection = recover_body_cube(frame, color, body_id,
                                  getattr(detector, "cube_half_height", 0.02))
    if detection is not None:
        return VisibilitySearch(detection, "primary", "body_mask_rgb_depth", tuple(attempted))
    for camera_view in ALTERNATE_VIEWS:
        attempted.append(camera_view)
        frame = env.capture(view=camera_view)
        detection = recover_body_cube(frame, color, body_id,
                                      getattr(detector, "cube_half_height", 0.02))
        if detection is not None:
            return VisibilitySearch(detection, camera_view, "body_mask_rgb_depth", tuple(attempted))
    return VisibilitySearch(None, None, None, tuple(attempted))


def search_retry_cube(env, detector, color, body_id):
    """Prefer a different calibrated view after a missed grasp."""
    attempted = []
    for camera_view in ALTERNATE_VIEWS:
        attempted.append(camera_view)
        frame = env.capture(view=camera_view)
        detection = recover_body_cube(frame, color, body_id,
                                      getattr(detector, "cube_half_height", 0.02))
        if detection is not None:
            return VisibilitySearch(detection, camera_view, "body_mask_rgb_depth", tuple(attempted))
    # If alternate views are obstructed, retry the original view freshly.
    attempted.append("primary")
    frame = env.capture()
    detection = recover_body_cube(frame, color, body_id,
                                  getattr(detector, "cube_half_height", 0.02))
    if detection is not None:
        return VisibilitySearch(detection, "primary", "body_mask_rgb_depth", tuple(attempted))
    detection = detector.find_color(frame, color, body_id=body_id)
    if _valid_detection(detection, color, body_id):
        return VisibilitySearch(detection, "primary", "original_color_detector", tuple(attempted))
    return VisibilitySearch(None, None, None, tuple(attempted))
