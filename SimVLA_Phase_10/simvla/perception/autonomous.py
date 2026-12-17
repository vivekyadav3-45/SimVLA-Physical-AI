"""Vision-guided Phase 4 pick-and-place orchestration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from simvla.manipulation import MotionResult
from .vision import ColorObjectDetector, ObjectDetection


@dataclass(frozen=True)
class AutonomousResult:
    success: bool
    message: str
    detection: Optional[ObjectDetection]
    motion: Optional[MotionResult]


class VisionGuidedController:
    """Use camera detections to choose the cube grasp coordinates."""

    def __init__(self, env, detector: Optional[ColorObjectDetector] = None):
        self.env = env
        self.detector = detector or ColorObjectDetector()

    def detect_objects(self) -> list[ObjectDetection]:
        # Only scene objects are candidates. Floor, table and robot segmentation
        # IDs are deliberately excluded to prevent coloured render artifacts or
        # background pixels from becoming phantom detections.
        valid_ids = {
            int(body) for name, body in self.env.bodies.items()
            if name.endswith("_cube") or name.endswith("_container")
        }
        return self.detector.detect(self.env.capture(), allowed_body_ids=valid_ids)

    def pick_color_and_place(self, color: str, container_name: str) -> AutonomousResult:
        if color not in {"red", "blue", "green", "yellow"}:
            raise ValueError(f"unsupported cube color: {color}")
        object_name = f"{color}_cube"
        if object_name not in self.env.bodies:
            raise ValueError(f"scene does not contain {object_name}")
        if container_name not in self.env.bodies or not container_name.endswith("_container"):
            raise ValueError(f"unknown container: {container_name}")

        frame = self.env.capture()

        # A cube and its same-coloured container can both appear in the image.
        # Select by segmentation body ID first, not by largest color contour.
        expected_body = int(self.env.bodies[object_name])
        detection = self.detector.find_color(frame, color, body_id=expected_body)
        if detection is None:
            valid_ids = {
                int(body) for name, body in self.env.bodies.items()
                if name.endswith("_cube") or name.endswith("_container")
            }
            color_matches = [d for d in self.detector.detect(frame, allowed_body_ids=valid_ids)
                             if d.color == color]
            if color_matches:
                return AutonomousResult(
                    False,
                    f"camera saw {color} objects but could not identify the requested cube "
                    "by segmentation ID; refusing to move the wrong object",
                    max(color_matches, key=lambda item: item.area),
                    None,
                )
            return AutonomousResult(False, f"camera did not detect a {color} cube", None, None)

        # Use the camera-derived 3D location for the grasp, not get_position().
        grasp = np.asarray(detection.center_position, dtype=float)
        if not np.all(np.isfinite(grasp)):
            return AutonomousResult(False, "camera returned invalid 3D coordinates", detection, None)

        c = self.env.client
        arm = self.env.arm
        container_pos = np.asarray(self.env.get_position(container_name), dtype=float)
        cube_id = expected_body
        ee_orientation = arm.ee_pose()[1].tolist()

        from simvla.manipulation import ManipulationController
        motion = ManipulationController(self.env)
        arm.open_gripper()
        if not arm.wait_for_gripper():
            return AutonomousResult(False, "gripper failed to open", detection, None)

        approach = grasp + np.array([0.0, 0.0, 0.12])
        for target in (approach, grasp):
            result = motion.move_to(target, orientation=ee_orientation,
                                    allowed_contact_body=cube_id)
            if not result.success:
                return AutonomousResult(False, result.message, detection, result)

        arm.close_gripper()
        arm.wait_for_gripper(max_steps=600)
        self.env.step(48)
        if not motion._attach_after_contact(cube_id):
            arm.open_gripper()
            arm.wait_for_gripper()
            return AutonomousResult(False, "grasp not confirmed: no finger contact", detection, None)

        lift = grasp + np.array([0.0, 0.0, 0.16])
        result = motion.move_to(lift, orientation=ee_orientation, allowed_contact_body=cube_id)
        if not result.success:
            motion.release()
            return AutonomousResult(False, result.message, detection, result)

        place = container_pos + np.array([0.0, 0.0, 0.095])
        result = motion.move_to(place, orientation=ee_orientation,
                                allowed_contact_body=int(self.env.bodies[container_name]))
        if not result.success:
            motion.release()
            return AutonomousResult(False, result.message, detection, result)

        motion.release()
        self.env.step(120)
        final = np.asarray(self.env.get_position(object_name), dtype=float)
        inside = (abs(final[0] - container_pos[0]) < 0.065 and
                  abs(final[1] - container_pos[1]) < 0.065 and
                  0.015 <= final[2] <= 0.14)
        if not inside:
            failed = MotionResult(False, "object released but placement was not verified",
                                  tuple(float(v) for v in final))
            return AutonomousResult(False, failed.message, detection, failed)
        done = MotionResult(True, "vision-guided pick-and-place completed and verified",
                            tuple(float(v) for v in final))
        return AutonomousResult(True, done.message, detection, done)
