"""Vision-guided Phase 4 pick-and-place orchestration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from simvla.manipulation import ManipulationController, MotionResult
from simvla.planning.placement_layout import build_placement_offsets
from simvla.visibility_recovery import search_visible_cube, search_retry_cube
from simvla.execution.recovery_policy import RecoveryPreparation, run_recovery
from simvla.robot.arm import HOME_POSE
from .vision import ColorObjectDetector, ObjectDetection


@dataclass(frozen=True)
class AutonomousResult:
    success: bool
    message: str
    detection: Optional[ObjectDetection]
    motion: Optional[MotionResult]
    failure_code: Optional[str] = None


class VisionGuidedController:
    """Use camera detections to choose the cube grasp coordinates."""

    def __init__(self, env, detector: Optional[ColorObjectDetector] = None, *,
                 max_retries: int = 1, simulate_missed_grasp: bool = False):
        self.env = env
        self.detector = detector or ColorObjectDetector()
        self._previous_cube = None
        self._placement_offsets = {}
        self.visibility_observations = []
        if type(max_retries) is not int or max_retries not in (0, 1):
            raise ValueError("max_retries must be 0 or 1")
        self.max_retries = max_retries
        self.simulate_missed_grasp = bool(simulate_missed_grasp)
        self._fault_pending = self.simulate_missed_grasp
        self.recovery_events = []

    def configure_plan(self, plan):
        """Configure the placement layout before a freshly reset run."""
        self._previous_cube = None
        self._placement_offsets = build_placement_offsets(plan)
        self.visibility_observations = []
        self.recovery_events = []
        self._fault_pending = self.simulate_missed_grasp

    def detect_objects(self) -> list[ObjectDetection]:
        # Only scene objects are candidates. Floor, table and robot segmentation
        # IDs are deliberately excluded to prevent coloured render artifacts or
        # background pixels from becoming phantom detections.
        valid_ids = {
            int(body) for name, body in self.env.bodies.items()
            if name.endswith("_cube") or name.endswith("_container")
        }
        return self.detector.detect(self.env.capture(), allowed_body_ids=valid_ids)

    def _record_recovery(self, color, event, attempt, failure_code, message):
        row = {
            "object_color": color, "event": event, "attempt": attempt,
            "failure_code": failure_code, "message": message,
        }
        self.recovery_events.append(row)
        print(f"Recovery [{color}] {event}: {message}", flush=True)

    def _prepare_retry(self, color, failure_code):
        arm = self.env.arm
        motion = ManipulationController(self.env)
        target_id = int(self.env.bodies[f"{color}_cube"])
        allowed = target_id if failure_code == "grasp_missed" else None
        # Retry is allowed only before the grasp constraint is created.
        # Verify the gripper and unexpected contacts before any withdrawal.
        if motion._scene_collision(allowed) is not None:
            return RecoveryPreparation(False, "Unexpected scene contact; no recovery movement.")
        arm.open_gripper()
        if not arm.wait_for_gripper():
            return RecoveryPreparation(False, "Gripper could not be confirmed open.")
        if motion._scene_collision(allowed) is not None:
            return RecoveryPreparation(False, "Unexpected contact while opening gripper.")

        if failure_code == "grasp_missed":
            position, orientation = arm.ee_pose()
            retreat = np.asarray(position, dtype=float).copy()
            retreat[2] += 0.12
            result = motion.move_to(retreat, orientation=orientation.tolist(),
                                    allowed_contact_body=target_id)
        elif failure_code == "vision_missing":
            # Move through the existing feedback-controlled joint motion,
            # never reset or teleport the arm during an active run.
            result = motion.move_joints(HOME_POSE)
        else:
            return RecoveryPreparation(False, "Failure category is not eligible for recovery.")
        if not result.success:
            return RecoveryPreparation(False, result.message, result)
        if motion._scene_collision(None) is not None:
            return RecoveryPreparation(False, "Unexpected contact after retreat.", result)
        self.env.step(48)
        if motion._scene_collision(None) is not None:
            return RecoveryPreparation(False, "Unexpected contact during recovery settling.", result)
        return RecoveryPreparation(True, "Safe retreat/observation pose reached.", result)

    def pick_color_and_place(self, color: str, container_name: str) -> AutonomousResult:
        return run_recovery(
            lambda index: self._attempt_pick_and_place(color, container_name, retry=index > 0),
            lambda code: self._prepare_retry(color, code),
            max_retries=self.max_retries,
            record=lambda event, attempt, code, message:
                self._record_recovery(color, event, attempt, code, message),
        )

    def _attempt_pick_and_place(self, color: str, container_name: str, *, retry=False) -> AutonomousResult:
        if color not in {"red", "blue", "green", "yellow"}:
            raise ValueError(f"unsupported cube color: {color}")
        object_name = f"{color}_cube"
        if object_name not in self.env.bodies:
            raise ValueError(f"scene does not contain {object_name}")
        if container_name not in self.env.bodies or not container_name.endswith("_container"):
            raise ValueError(f"unknown container: {container_name}")

        arm = self.env.arm
        motion = ManipulationController(self.env)

        # Retain the previously working retreat fix: leave the last cube
        # vertically before approaching the next object or capturing its image.
        if self._previous_cube is not None:
            position, orientation = arm.ee_pose()
            retreat = np.asarray(position, dtype=float).copy()
            retreat[2] += 0.15
            result = motion.move_to(
                retreat,
                orientation=orientation.tolist(),
                allowed_contact_body=self._previous_cube,
            )
            if not result.success:
                return AutonomousResult(
                    False, f"Retreat failed: {result.message}", None, result, "retreat_failed"
                )
            self._previous_cube = None

        # When the usual view cannot identify a cube, use body-specific
        # RGB-D pixels and up to four alternate calibrated camera views.
        # No robot motion is attempted without a valid detection.
        expected_body = int(self.env.bodies[object_name])
        search = search_retry_cube if retry else search_visible_cube
        visibility = search(self.env, self.detector, color, expected_body)
        self.visibility_observations.append(visibility.to_dict(color))
        detection = visibility.detection
        if detection is None:
            return AutonomousResult(
                False,
                f"Camera could not reliably detect a {color} cube in "
                f"{len(visibility.attempted_views)} views; refusing to guess its position",
                None, None, "vision_missing",
            )
        if visibility.method != "original_color_detector":
            print(f"Vision recovery: {color} cube detected using {visibility.view} "
                  f"({visibility.method})", flush=True)
            # Preserve the public ObjectDetection result type.
            detection = ObjectDetection(
                color=detection.color, pixel=detection.pixel, bbox=detection.bbox,
                area=detection.area, body_id=detection.body_id,
                surface_position=detection.surface_position,
                center_position=detection.center_position,
            )

        # Use the camera-derived 3D location for the grasp, not get_position().
        grasp = np.asarray(detection.center_position, dtype=float)
        if not np.all(np.isfinite(grasp)):
            return AutonomousResult(False, "camera returned invalid 3D coordinates", detection, None, "invalid_detection")

        container_pos = np.asarray(self.env.get_position(container_name), dtype=float)
        cube_id = expected_body
        ee_orientation = arm.ee_pose()[1].tolist()

        arm.open_gripper()
        if not arm.wait_for_gripper():
            return AutonomousResult(False, "gripper failed to open", detection, None, "gripper_open_failed")

        approach = grasp + np.array([0.0, 0.0, 0.12])
        for target in (approach, grasp):
            result = motion.move_to(target, orientation=ee_orientation,
                                    allowed_contact_body=cube_id)
            if not result.success:
                return AutonomousResult(False, result.message, detection, result, "motion_failed")

        injected = self._fault_pending
        if injected:
            # Explicit simulator-only fault: skip the initial closing action.
            # No fake contacts, constraints, or cube movement are introduced.
            self._fault_pending = False
            self._record_recovery(color, "injected_missed_grasp", 1, "grasp_missed",
                                  "Test mode skipped the first gripper closure.")
            attached = False
        else:
            arm.close_gripper()
            arm.wait_for_gripper(max_steps=600)
            self.env.step(48)
            attached = motion._attach_after_contact(cube_id)
        if not attached:
            if motion._scene_collision(cube_id) is not None:
                return AutonomousResult(False, "Unexpected contact after missed grasp",
                                        detection, None, "motion_failed")
            arm.open_gripper()
            if not arm.wait_for_gripper():
                return AutonomousResult(False, "Gripper failed to reopen after missed grasp",
                                        detection, None, "gripper_reopen_failed")
            return AutonomousResult(False, "grasp not confirmed: no finger contact",
                                    detection, None, "grasp_missed")

        lift = grasp + np.array([0.0, 0.0, 0.16])
        result = motion.move_to(lift, orientation=ee_orientation, allowed_contact_body=cube_id)
        if not result.success:
            motion.release()
            return AutonomousResult(False, result.message, detection, result, "motion_failed")

        # With 3–4 cubes in one container, use separate slots rather than
        # dropping every cube on the same stack. The elevated release leaves
        # more clearance for the gripper over previously placed cubes.
        container_id = int(self.env.bodies[container_name])
        if color in self._placement_offsets:
            dx, dy = self._placement_offsets[color]
            place = container_pos + np.array([dx, dy, 0.13])
            above = place + np.array([0.0, 0.0, 0.08])
            result = motion.move_to(
                above, orientation=ee_orientation, allowed_contact_body=container_id
            )
            if not result.success:
                motion.release()
                return AutonomousResult(False, result.message, detection, result, "motion_failed")
        else:
            place = container_pos + np.array([0.0, 0.0, 0.095])

        result = motion.move_to(
            place, orientation=ee_orientation, allowed_contact_body=container_id
        )
        if not result.success:
            motion.release()
            return AutonomousResult(False, result.message, detection, result, "motion_failed")

        motion.release()
        self._previous_cube = cube_id
        self.env.step(120)

        final = np.asarray(self.env.get_position(object_name), dtype=float)
        inside = (abs(final[0] - container_pos[0]) < 0.065 and
                  abs(final[1] - container_pos[1]) < 0.065 and
                  0.015 <= final[2] <= 0.14)
        if not inside:
            failed = MotionResult(False, "object released but placement was not verified",
                                  tuple(float(v) for v in final))
            return AutonomousResult(False, failed.message, detection, failed, "placement_not_verified")
        done = MotionResult(True, "vision-guided pick-and-place completed and verified",
                            tuple(float(v) for v in final))
        return AutonomousResult(True, done.message, detection, done)
