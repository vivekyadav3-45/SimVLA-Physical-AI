"""Camera-based color detection and depth unprojection for Phase 4."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass(frozen=True)
class ObjectDetection:
    color: str
    pixel: tuple[int, int]
    bbox: tuple[int, int, int, int]
    area: float
    body_id: Optional[int]
    surface_position: tuple[float, float, float]
    center_position: tuple[float, float, float]


class ColorObjectDetector:
    """Detect colored objects in RGB frames and recover their 3D positions."""

    # HSV ranges are deliberately broad for the fixed, brightly colored scene.
    _RANGES = {
        "red": (((0, 90, 65), (12, 255, 255)), ((168, 90, 65), (180, 255, 255))),
        "blue": (((90, 70, 45), (135, 255, 255)),),
        "green": (((36, 55, 45), (88, 255, 255)),),
        "yellow": (((18, 75, 70), (38, 255, 255)),),
    }

    def __init__(self, min_area: int = 35, cube_half_height: float = 0.02):
        if min_area < 1 or cube_half_height <= 0:
            raise ValueError(
                "min_area must be positive and cube_half_height must be positive"
            )
        self.min_area = int(min_area)
        self.cube_half_height = float(cube_half_height)

    @staticmethod
    def _depth_to_meters(depth_buffer: float, near: float, far: float) -> float:
        d = float(np.clip(depth_buffer, 0.0, 1.0))
        return (far * near) / (far - (far - near) * d)

    @staticmethod
    def _unproject(u: int, v: int, depth_buffer: float, frame) -> np.ndarray:
        """Convert one image pixel and its OpenGL depth value to world XYZ."""
        z_ndc = 2.0 * float(depth_buffer) - 1.0
        x_ndc = (2.0 * (float(u) + 0.5) / frame.width) - 1.0
        y_ndc = 1.0 - (2.0 * (float(v) + 0.5) / frame.height)
        clip = np.array([x_ndc, y_ndc, z_ndc, 1.0], dtype=float)

        # PyBullet returns OpenGL matrices in column-major order.
        view = np.asarray(frame.view_matrix, dtype=float).reshape((4, 4), order="F")
        proj = np.asarray(frame.proj_matrix, dtype=float).reshape((4, 4), order="F")
        world_h = np.linalg.inv(proj @ view) @ clip
        if abs(world_h[3]) < 1e-9:
            raise ValueError("invalid camera unprojection (homogeneous w is zero)")
        return world_h[:3] / world_h[3]

    def detect(
        self, frame, allowed_body_ids: Optional[set[int]] = None
    ) -> list[ObjectDetection]:
        rgb = np.asarray(frame.rgb)
        if rgb.ndim != 3 or rgb.shape[2] != 3:
            raise ValueError("frame.rgb must have shape (height, width, 3)")
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        detections: list[ObjectDetection] = []

        for color, ranges in self._RANGES.items():
            mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
            for lower, upper in ranges:
                mask |= cv2.inRange(
                    hsv, np.array(lower, np.uint8), np.array(upper, np.uint8)
                )
            kernel = np.ones((3, 3), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            contours, _ = cv2.findContours(
                mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )

            for contour in contours:
                area = float(cv2.contourArea(contour))
                if area < self.min_area:
                    continue
                x, y, w, h = cv2.boundingRect(contour)
                moments = cv2.moments(contour)
                if moments["m00"] <= 0:
                    continue
                u = int(round(moments["m10"] / moments["m00"]))
                v = int(round(moments["m01"] / moments["m00"]))

                # Resolve the contour to one physical body using segmentation.
                # PyBullet stores bodyUniqueId in the low 24 bits; -1 is background.
                region_mask = mask[y : y + h, x : x + w] > 0
                seg_region = np.asarray(frame.segmentation)[y : y + h, x : x + w]
                valid_seg = region_mask & (seg_region >= 0)
                if not np.any(valid_seg):
                    continue
                body_ids = seg_region[valid_seg] & ((1 << 24) - 1)
                ids, counts = np.unique(body_ids, return_counts=True)
                body_id = int(ids[int(np.argmax(counts))])
                if allowed_body_ids is not None and body_id not in allowed_body_ids:
                    continue

                # Restrict depth samples to pixels belonging to this body. For a
                # cube, the highest visible surface samples are its top face;
                # side pixels otherwise bias the reconstructed centre downward.
                body_mask = valid_seg & ((seg_region & ((1 << 24) - 1)) == body_id)
                depth_region = np.asarray(frame.depth_buffer)[y : y + h, x : x + w]
                ys, xs = np.where(body_mask)
                points = []
                for py, px in zip(
                    ys[:: max(1, len(ys) // 250)], xs[:: max(1, len(xs) // 250)]
                ):
                    d = float(depth_region[py, px])
                    if np.isfinite(d) and d < 0.99999:
                        points.append(
                            self._unproject(x + int(px), y + int(py), d, frame)
                        )
                if not points:
                    continue
                points = np.asarray(points, dtype=float)
                top_z = float(np.percentile(points[:, 2], 90))
                top_points = points[points[:, 2] >= top_z - 0.003]
                surface = np.median(top_points, axis=0)

                center = surface.copy()
                center[2] -= self.cube_half_height
                detections.append(
                    ObjectDetection(
                        color=color,
                        pixel=(u, v),
                        bbox=(x, y, w, h),
                        area=area,
                        body_id=body_id,
                        surface_position=tuple(float(a) for a in surface),
                        center_position=tuple(float(a) for a in center),
                    )
                )
        return sorted(detections, key=lambda item: item.area, reverse=True)

    def find_color(
        self, frame, color: str, body_id: Optional[int] = None
    ) -> Optional[ObjectDetection]:
        """Find a color, optionally requiring an exact PyBullet body ID.

        A scene can contain multiple objects with the same color (for example,
        a red cube and a red container). When body_id is supplied, segmentation
        is used to select the requested object rather than the largest contour.
        """
        allowed = {int(body_id)} if body_id is not None else None
        matches = [
            d for d in self.detect(frame, allowed_body_ids=allowed) if d.color == color
        ]
        return max(matches, key=lambda item: item.area) if matches else None
