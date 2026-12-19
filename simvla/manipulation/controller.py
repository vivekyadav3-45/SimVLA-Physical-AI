"""Phase 3: Cartesian IK, interpolated joint motion, collision checks and pick/place.

The controller uses PyBullet's built-in Panda model and physics contacts.
It never teleports the arm or the cube. A fixed constraint is created only
after finger-to-object contact has been observed, to model a stable grasp.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np

from simvla.robot.arm import HOME_POSE, JointLimitError
from simvla.advanced.obstacles import obstacle_boxes, plan_route


class ManipulationError(RuntimeError):
    """A requested manipulation could not be completed safely."""


@dataclass(frozen=True)
class MotionResult:
    success: bool
    message: str
    reached_position: tuple[float, float, float]


class ManipulationController:
    def __init__(self, env, *, waypoint_count: int = 24,
                 steps_per_waypoint: int = 8, position_tolerance: float = 0.025):
        if waypoint_count < 2 or steps_per_waypoint < 1:
            raise ValueError("waypoint_count must be >= 2 and steps_per_waypoint >= 1")
        self.env = env
        self.arm = env.arm
        self.client = env.client
        self.waypoint_count = int(waypoint_count)
        self.steps_per_waypoint = int(steps_per_waypoint)
        self.position_tolerance = float(position_tolerance)
        self._active_constraint: Optional[int] = None
        self._held_body: Optional[int] = None
        self._last_collision: Optional[str] = None
        self._orientation = self.arm.ee_pose()[1].tolist()

    @property
    def held_body(self) -> Optional[int]:
        return self._held_body

    def solve_ik(self, position: Sequence[float],
                 orientation: Optional[Sequence[float]] = None) -> np.ndarray:
        """Return a validated 7-joint IK solution for an end-effector pose."""
        target = np.asarray(position, dtype=float)
        if target.shape != (3,) or not np.all(np.isfinite(target)):
            raise ValueError("position must contain three finite numbers")
        if np.linalg.norm(target - np.asarray(self.arm.base_position)) > 1.15:
            raise ManipulationError("target is outside the conservative robot workspace")
        orn = list(orientation if orientation is not None else self._orientation)
        if len(orn) != 4 or not np.all(np.isfinite(np.asarray(orn, dtype=float))):
            raise ValueError("orientation must be a finite quaternion [x, y, z, w]")
        c = self.client
        # PyBullet's IK arrays must cover every movable DOF in the URDF,
        # including the two gripper fingers (9 DOF total for Panda).
        movable_joints = sorted(self.arm.arm_joints + self.arm.finger_joints)
        infos = [c.getJointInfo(self.arm.body_id, j) for j in movable_joints]
        lower = [float(info[8]) for info in infos]
        upper = [float(info[9]) for info in infos]
        ranges = [max(1e-6, hi - lo) for lo, hi in zip(lower, upper)]
        rest = [float(c.getJointState(self.arm.body_id, j)[0]) for j in movable_joints]
        result = c.calculateInverseKinematics(
            self.arm.body_id, self.arm.ee_link,
            target.tolist(), orn,
            lowerLimits=lower,
            upperLimits=upper,
            jointRanges=ranges,
            restPoses=rest,
            jointDamping=[0.08] * len(movable_joints),
            maxNumIterations=300,
            residualThreshold=1e-5,
        )
        # IK returns values in movable-joint order; explicitly map them back
        # to the seven arm joints rather than relying on tuple slicing.
        values_by_joint = dict(zip(movable_joints, result))
        q = np.asarray([values_by_joint[j] for j in self.arm.arm_joints], dtype=float)
        return self.arm.validate_joint_targets(q)

    def _scene_collision(self, allowed_body: Optional[int] = None) -> Optional[str]:
        """Check robot contacts with table and scene objects; ignore intended grasp target."""
        c = self.client
        # Bodies that are intentionally in contact with the gripper must not
        # be treated as obstacles. During approach/descent this is the target
        # cube; after attachment it is also the object currently being carried.
        ignored_bodies = set()
        if allowed_body is not None:
            ignored_bodies.add(int(allowed_body))
        if self._held_body is not None:
            ignored_bodies.add(int(self._held_body))

        checks = [("table", self.env.bodies["table"])]
        for name, body in self.env.bodies.items():
            if name.endswith("_cube") or name.endswith("_container") or name.startswith("obstacle_"):
                if int(body) not in ignored_bodies:
                    checks.append((name, body))
        for name, body in checks:
            if c.getContactPoints(bodyA=self.arm.body_id, bodyB=body):
                return name
        if self._held_body is not None:
            for name, body in self.env.bodies.items():
                if name.startswith("obstacle_") and c.getContactPoints(bodyA=self._held_body, bodyB=body):
                    return f"held cube with {name}"
        return None


    def move_joints(
        self,
        target: Sequence[float],
        *,
        allowed_contact_body: Optional[int] = None,
        joint_tolerance: float = 0.02,
        max_steps_per_waypoint: int = 1200,
    ) -> MotionResult:
        """Move through joint-space waypoints using feedback-controlled settling.

        Each waypoint is allowed time to converge before the next one is sent.
        This avoids commanding the entire trajectory faster than the simulated
        Panda can physically follow it. Collision checks run during settling.
        """
        if joint_tolerance <= 0:
            raise ValueError("joint_tolerance must be positive")
        if max_steps_per_waypoint < 1:
            raise ValueError("max_steps_per_waypoint must be >= 1")

        goal = self.arm.validate_joint_targets(target)
        start = np.asarray(self.arm.get_joint_positions(), dtype=float)
        if start.shape != goal.shape:
            raise ValueError(
                f"joint state shape {start.shape} does not match target shape {goal.shape}"
            )

        self._last_collision = None

        for index in range(1, self.waypoint_count + 1):
            alpha = index / self.waypoint_count
            waypoint = start + alpha * (goal - start)
            self.arm.set_joint_targets(waypoint)

            settled = False
            for _ in range(max_steps_per_waypoint):
                self.env.step(1)

                collision = self._scene_collision(allowed_contact_body)
                if collision is not None:
                    self._last_collision = collision
                    # Hold the measured joint position instead of continuing
                    # toward the colliding waypoint during later settling.
                    self.arm.set_joint_targets(self.arm.get_joint_positions())
                    current = tuple(float(v) for v in self.arm.ee_pose()[0])
                    return MotionResult(False, f"collision with {collision}", current)

                current_joints = np.asarray(self.arm.get_joint_positions(), dtype=float)
                if current_joints.shape != waypoint.shape:
                    current = tuple(float(v) for v in self.arm.ee_pose()[0])
                    return MotionResult(
                        False,
                        "robot joint-state shape changed during motion",
                        current,
                    )

                if float(np.max(np.abs(current_joints - waypoint))) <= joint_tolerance:
                    settled = True
                    break

            if not settled:
                current_joints = np.asarray(self.arm.get_joint_positions(), dtype=float)
                self.arm.set_joint_targets(current_joints)
                max_error = float(np.max(np.abs(current_joints - waypoint)))
                position = tuple(float(v) for v in self.arm.ee_pose()[0])
                return MotionResult(
                    False,
                    f"joint motion timed out at waypoint {index}/{self.waypoint_count}; "
                    f"maximum joint error={max_error:.4f} rad",
                    position,
                )

        position = tuple(float(v) for v in self.arm.ee_pose()[0])
        final_joints = np.asarray(self.arm.get_joint_positions(), dtype=float)
        final_error = float(np.max(np.abs(final_joints - goal)))
        if final_error > joint_tolerance:
            return MotionResult(
                False,
                f"joint motion did not settle; maximum joint error={final_error:.4f} rad",
                position,
            )

        return MotionResult(True, "joint motion completed", position)

    def move_to(self, position: Sequence[float], *,
                orientation: Optional[Sequence[float]] = None,
                allowed_contact_body: Optional[int] = None) -> MotionResult:
        """Solve IK then execute a smooth, bounded joint-space trajectory."""
        boxes = obstacle_boxes(self.env)
        if not boxes:
            return self._move_to_direct(position, orientation, allowed_contact_body)
        start = tuple(float(v) for v in self.arm.ee_pose()[0])
        route = plan_route(start, position, boxes)
        event = {"start": start, "target": list(position), "waypoints": route,
                 "detour": route is not None and len(route) > 1,
                 "success": False}
        if hasattr(self.env, "motion_routes"):
            self.env.motion_routes.append(event)
        if route is None:
            return MotionResult(False, "No conservative route around obstacle", start)
        for waypoint in route:
            result = self._move_to_direct(waypoint, orientation, allowed_contact_body)
            if not result.success:
                return result
        event["success"] = True
        return result

    def _move_to_direct(self, position, orientation, allowed_contact_body):
        q = self.solve_ik(position, orientation)
        result = self.move_joints(q, allowed_contact_body=allowed_contact_body)
        if result.success:
            actual = np.asarray(result.reached_position)
            if np.linalg.norm(actual - np.asarray(position, dtype=float)) > self.position_tolerance:
                return MotionResult(False, "IK target tolerance not met", result.reached_position)
        return result

    def _finger_contact(self, body_id: int) -> bool:
        contacts = self.client.getContactPoints(bodyA=self.arm.body_id, bodyB=body_id)
        finger_links = set(self.arm.finger_joints)
        return any(point[3] in finger_links for point in contacts)

    def _attach_after_contact(self, body_id: int) -> bool:
        """Create a grasp constraint only after a finger has physically contacted the object."""
        if not self._finger_contact(body_id):
            return False
        c = self.client
        ee_pos, ee_orn = self.arm.ee_pose()
        obj_pos, obj_orn = c.getBasePositionAndOrientation(body_id)
        inv_pos, inv_orn = c.invertTransform(ee_pos.tolist(), ee_orn.tolist())
        local_pos, local_orn = c.multiplyTransforms(
            inv_pos, inv_orn, obj_pos, obj_orn)
        self._active_constraint = c.createConstraint(
            parentBodyUniqueId=self.arm.body_id,
            parentLinkIndex=self.arm.ee_link,
            childBodyUniqueId=body_id,
            childLinkIndex=-1,
            jointType=c.JOINT_FIXED,
            jointAxis=[0, 0, 0],
            parentFramePosition=[0, 0, 0],
            childFramePosition=local_pos,
            parentFrameOrientation=[0, 0, 0, 1],
            childFrameOrientation=local_orn,
        )
        self._held_body = body_id
        return True

    def release(self) -> None:
        if self._active_constraint is not None:
            self.client.removeConstraint(self._active_constraint)
        self._active_constraint = None
        self._held_body = None
        self.arm.open_gripper()
        self.arm.wait_for_gripper()

    def pick_and_place(self, object_name: str, container_name: str) -> MotionResult:
        """Pick a named cube and place it in a named open-top container."""
        if object_name not in self.env.bodies or not object_name.endswith("_cube"):
            raise ValueError(f"unknown cube: {object_name}")
        if container_name not in self.env.bodies or not container_name.endswith("_container"):
            raise ValueError(f"unknown container: {container_name}")
        if self._held_body is not None:
            raise ManipulationError("gripper is already holding an object")

        c = self.client
        cube_id = self.env.bodies[object_name]
        container_id = self.env.bodies[container_name]
        cube_pos = np.asarray(self.env.get_position(object_name), dtype=float)
        container_pos = np.asarray(self.env.get_position(container_name), dtype=float)

        self.arm.open_gripper()
        if not self.arm.wait_for_gripper():
            return MotionResult(False, "gripper failed to open", tuple(self.arm.ee_pose()[0]))

        # The Panda grasp target frame is positioned at the cube centre for a
        # parallel-jaw grasp. Approach from above, then descend vertically.
        # Align the finger gap with the cube's vertical centre. The previous
        # +25 mm offset put the fingers above the cube and prevented contact.
        grasp = cube_pos + np.array([0.0, 0.0, 0.002])
        approach = grasp + np.array([0.0, 0.0, 0.12])
        for target in (approach, grasp):
            result = self.move_to(target, allowed_contact_body=cube_id)
            if not result.success:
                return result

        self.arm.close_gripper()
        # A blocked gripper is expected when it has secured the cube; contact
        # verification below is the authoritative grasp check.
        self.arm.wait_for_gripper(max_steps=600)
        self.env.step(48)
        if not self._attach_after_contact(cube_id):
            self.arm.open_gripper()
            self.arm.wait_for_gripper()
            return MotionResult(False, "grasp not confirmed: no finger contact with cube",
                                tuple(self.arm.ee_pose()[0]))

        lift = grasp + np.array([0.0, 0.0, 0.16])
        result = self.move_to(lift, allowed_contact_body=cube_id)
        if not result.success:
            self.release()
            return result

        # Place over the container centre, then lower into its open cavity.
        place = container_pos + np.array([0.0, 0.0, 0.095])
        result = self.move_to(place, allowed_contact_body=container_id)
        if not result.success:
            self.release()
            return result
        self.release()
        self.env.step(120)
        final = np.asarray(self.env.get_position(object_name))
        inside = (abs(final[0] - container_pos[0]) < 0.065 and
                  abs(final[1] - container_pos[1]) < 0.065 and
                  0.015 <= final[2] <= 0.14)
        if not inside:
            return MotionResult(False, "object released but placement was not verified",
                                tuple(float(v) for v in final))
        return MotionResult(True, "pick-and-place completed and placement verified",
                            tuple(float(v) for v in final))
