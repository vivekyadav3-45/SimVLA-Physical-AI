"""Franka Panda arm + parallel-jaw gripper wrapper (Phase 2)."""
from __future__ import annotations

import logging
from typing import Callable, Sequence

import numpy as np

log = logging.getLogger(__name__)

URDF_PATH = "franka_panda/panda.urdf"
ARM_JOINT_NAMES = [f"panda_joint{i}" for i in range(1, 8)]
FINGER_JOINT_NAMES = ["panda_finger_joint1", "panda_finger_joint2"]
EE_LINK_NAME = "panda_grasptarget"

HOME_POSE: tuple[float, ...] = (
    0.0, -0.948, 0.0, -2.399, 0.0, 1.451, 0.785
)

FINGER_MAX_OPENING = 0.04
FINGER_FORCE = 40.0

# Conservative controller tuning for the simulated Panda.
# A modest force multiplier helps the wrist joints track targets without
# changing the URDF limits or bypassing the physics simulation.
JOINT_FORCE_SCALE = 1.5
JOINT_POSITION_GAIN = 0.2
JOINT_VELOCITY_GAIN = 1.0
JOINT_VELOCITY_FRACTION = 0.8

IK_LIMIT_TOLERANCE = 0.02
JOINT_LIMIT_MARGIN = 1e-4


class JointLimitError(ValueError):
    """Raised when a commanded joint target violates URDF joint limits."""


class RobotArm:
    def __init__(
        self,
        client,
        step_fn: Callable[[int], None],
        base_position: Sequence[float] = (0.0, 0.0, 0.0),
    ) -> None:
        self._c = client
        self._step = step_fn
        self.base_position = tuple(base_position)

        self.body_id: int = client.loadURDF(
            URDF_PATH,
            list(self.base_position),
            useFixedBase=True,
            flags=client.URDF_USE_SELF_COLLISION,
        )

        names = {}
        links = {}

        for i in range(client.getNumJoints(self.body_id)):
            info = client.getJointInfo(self.body_id, i)
            names[info[1].decode()] = i
            links[info[12].decode()] = i

        self.arm_joints = [names[n] for n in ARM_JOINT_NAMES]
        self.finger_joints = [names[n] for n in FINGER_JOINT_NAMES]
        self.ee_link = links[EE_LINK_NAME]

        infos = [client.getJointInfo(self.body_id, j) for j in self.arm_joints]
        self.lower = np.array([i[8] for i in infos], dtype=float)
        self.upper = np.array([i[9] for i in infos], dtype=float)
        self.max_force = [float(i[10]) for i in infos]
        self.max_velocity = [float(i[11]) for i in infos]

        for j in self.finger_joints:
            client.changeDynamics(
                self.body_id,
                j,
                lateralFriction=1.5,
                spinningFriction=0.05,
            )

        self._targets = np.array(HOME_POSE, dtype=float)
        self._gripper_target = FINGER_MAX_OPENING
        self.reset_to_home()

    # ---- State ------------------------------------------------------

    def get_joint_positions(self) -> np.ndarray:
        return np.array([
            self._c.getJointState(self.body_id, j)[0]
            for j in self.arm_joints
        ], dtype=float)

    def get_joint_velocities(self) -> np.ndarray:
        return np.array([
            self._c.getJointState(self.body_id, j)[1]
            for j in self.arm_joints
        ], dtype=float)

    def gripper_width(self) -> float:
        """Total jaw opening: 0.0 closed to 0.08 fully open."""
        return float(sum(
            self._c.getJointState(self.body_id, j)[0]
            for j in self.finger_joints
        ))

    def gripper_state(self) -> str:
        w = self.gripper_width()
        if w > 0.075:
            return "open"
        if w < 0.005:
            return "closed"
        return "partial"

    def ee_pose(self) -> tuple[np.ndarray, np.ndarray]:
        """Return end-effector position and quaternion."""
        ls = self._c.getLinkState(
            self.body_id,
            self.ee_link,
            computeForwardKinematics=True,
        )
        return np.array(ls[4]), np.array(ls[5])

    def ee_down_alignment(self) -> float:
        """1.0 means the gripper approach axis points down."""
        _, quat = self.ee_pose()
        rot = np.array(self._c.getMatrixFromQuaternion(quat)).reshape(3, 3)
        return float(-rot[2, 2])

    def status(self) -> dict:
        pos, _ = self.ee_pose()
        return {
            "joint_positions": [
                round(float(q), 4) for q in self.get_joint_positions()
            ],
            "gripper_width": round(self.gripper_width(), 4),
            "gripper_state": self.gripper_state(),
            "end_effector": [round(float(v), 4) for v in pos],
        }

    # ---- Commands ---------------------------------------------------

    def reset_to_home(self) -> None:
        """Instantly restore home configuration during reset only."""
        for j, q in zip(self.arm_joints, HOME_POSE):
            self._c.resetJointState(self.body_id, j, q)

        for j in self.finger_joints:
            self._c.resetJointState(self.body_id, j, FINGER_MAX_OPENING)

        self._targets = np.array(HOME_POSE, dtype=float)
        self._gripper_target = FINGER_MAX_OPENING
        self._apply_targets()

    def validate_joint_targets(self, q: Sequence[float]) -> np.ndarray:
        """Validate targets and correct only small IK limit overshoots."""
        q = np.asarray(q, dtype=float)

        if q.shape != (len(self.arm_joints),):
            raise JointLimitError(
                f"expected {len(self.arm_joints)} joint values, got {q.shape}"
            )
        if not np.all(np.isfinite(q)):
            raise JointLimitError("joint targets must be finite")

        below = self.lower - q
        above = q - self.upper
        overshoot = np.maximum(below, above)
        bad = np.where(overshoot > IK_LIMIT_TOLERANCE)[0]

        if bad.size:
            raise JointLimitError(
                "joint limit violated on joint(s): "
                + ", ".join(
                    f"{i + 1} ({q[i]:.3f} not in "
                    f"[{self.lower[i]:.3f}, {self.upper[i]:.3f}])"
                    for i in bad
                )
            )

        safe_lower = self.lower + JOINT_LIMIT_MARGIN
        safe_upper = self.upper - JOINT_LIMIT_MARGIN
        corrected = np.clip(q, safe_lower, safe_upper)

        if not np.allclose(q, corrected):
            log.warning(
                "Corrected small IK joint-limit overshoot: %s",
                np.round(q - corrected, 5).tolist(),
            )
        return corrected

    def set_joint_targets(self, q: Sequence[float]) -> None:
        """Command arm joints using tuned PyBullet position control."""
        self._targets = self.validate_joint_targets(q)
        self._apply_targets()

    def set_gripper_opening(self, width: float) -> None:
        """Command total jaw opening in metres."""
        if not 0.0 <= width <= 2 * FINGER_MAX_OPENING + 1e-9:
            raise ValueError(
                f"gripper width must be within [0, {2 * FINGER_MAX_OPENING}]"
            )
        self._gripper_target = width / 2.0
        self._apply_targets()

    def open_gripper(self) -> None:
        self.set_gripper_opening(2 * FINGER_MAX_OPENING)

    def close_gripper(self) -> None:
        self.set_gripper_opening(0.0)

    def _apply_targets(self) -> None:
        c = self._c
        for j, q, force, velocity in zip(
            self.arm_joints,
            self._targets,
            self.max_force,
            self.max_velocity,
        ):
            c.setJointMotorControl2(
                self.body_id,
                j,
                c.POSITION_CONTROL,
                targetPosition=float(q),
                force=max(1.0, force * JOINT_FORCE_SCALE),
                maxVelocity=max(0.01, velocity * JOINT_VELOCITY_FRACTION),
                positionGain=JOINT_POSITION_GAIN,
                velocityGain=JOINT_VELOCITY_GAIN,
            )

        for j in self.finger_joints:
            c.setJointMotorControl2(
                self.body_id,
                j,
                c.POSITION_CONTROL,
                targetPosition=self._gripper_target,
                force=FINGER_FORCE,
            )

    # ---- Waiting ----------------------------------------------------

    def wait_for_arm(
        self,
        tol: float = 0.012,
        max_steps: int = 2400,
        velocity_tol: float = 0.04,
        settle_steps: int = 4,
    ) -> bool:
        """Wait until joint position and velocity errors settle."""
        settled = 0
        for _ in range(max_steps):
            self._step(1)
            position_error = float(np.max(
                np.abs(self.get_joint_positions() - self._targets)
            ))
            velocity_error = float(np.max(np.abs(self.get_joint_velocities())))

            if position_error <= tol and velocity_error <= velocity_tol:
                settled += 1
                if settled >= settle_steps:
                    return True
            else:
                settled = 0
        return False

    def wait_for_gripper(
        self,
        tol: float = 0.002,
        max_steps: int = 480,
    ) -> bool:
        """Wait for gripper movement or detect a stalled gripper."""
        target_width = 2 * self._gripper_target
        still = 0
        last = self.gripper_width()

        for _ in range(max_steps):
            self._step(1)
            width = self.gripper_width()

            if abs(width - target_width) < tol:
                return True

            if abs(width - last) < 1e-5:
                still += 1
            else:
                still = 0

            last = width
            if still >= 30:
                return False
        return False
