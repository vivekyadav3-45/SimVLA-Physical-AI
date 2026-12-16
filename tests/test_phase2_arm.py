import numpy as np
import pytest

from simvla.config import SimConfig
from simvla.robot.arm import ARM_JOINT_NAMES, FINGER_JOINT_NAMES, HOME_POSE, JointLimitError
from simvla.sim import SimulationEnvironment

OBJECTS = ["table", "red_cube", "blue_cube", "green_cube", "yellow_cube",
           "red_container", "blue_container"]


@pytest.fixture()
def env():
    with SimulationEnvironment(SimConfig(gui=False, settle_steps=240)) as e:
        yield e


def test_arm_registered_with_expected_joints(env):
    assert "robot" in env.bodies
    assert len(env.arm.arm_joints) == len(ARM_JOINT_NAMES) == 7
    assert len(env.arm.finger_joints) == len(FINGER_JOINT_NAMES) == 2


def test_home_pose_is_held_under_gravity(env):
    env.step(480)
    err = np.max(np.abs(env.arm.get_joint_positions() - np.array(HOME_POSE)))
    assert err < 0.01


def test_home_end_effector_points_down_over_workspace(env):
    pos, _ = env.arm.ee_pose()
    assert env.arm.ee_down_alignment() > 0.99
    assert 0.15 < pos[0] < 0.35 and 0.3 < pos[2] < 0.7   # folded back, clear of cubes


def test_no_contact_between_arm_and_scene_at_home(env):
    env.step(240)
    for name in OBJECTS:
        assert not env.client.getContactPoints(env.arm.body_id, env.bodies[name]), name


def test_cubes_undisturbed_by_arm(env):
    env.step(240)
    for color in ("red", "blue", "green", "yellow"):
        assert env.get_position(f"{color}_cube")[2] == pytest.approx(0.02, abs=0.005)


def test_joint_motion_reaches_target(env):
    q = np.array(HOME_POSE)
    q[0] = 0.5
    env.arm.set_joint_targets(q)
    assert env.arm.wait_for_arm()
    assert env.arm.get_joint_positions()[0] == pytest.approx(0.5, abs=0.02)


def test_joint_motion_is_gradual_not_teleported(env):
    q = np.array(HOME_POSE)
    q[0] = 1.0
    env.arm.set_joint_targets(q)
    env.step(5)
    assert abs(env.arm.get_joint_positions()[0]) < 0.5


def test_wait_times_out_instead_of_hanging(env):
    q = np.array(HOME_POSE)
    q[0] = 2.0
    env.arm.set_joint_targets(q)
    assert env.arm.wait_for_arm(max_steps=2) is False


@pytest.mark.parametrize("bad", [
    [4.0, 0, 0, -2, 0, 1.8, 0.8],        # joint 1 beyond limit
    [0, 0, 0, 0.5, 0, 1.8, 0.8],         # joint 4 must be <= 0
    [0, 0, 0],                           # wrong length
    [0, 0, 0, -2, 0, np.nan, 0],         # non-finite
])
def test_unsafe_joint_targets_rejected(env, bad):
    with pytest.raises(JointLimitError):
        env.arm.set_joint_targets(bad)


def test_rejected_command_leaves_arm_unmoved(env):
    with pytest.raises(JointLimitError):
        env.arm.set_joint_targets([4.0, 0, 0, -2, 0, 1.8, 0.8])
    env.step(120)
    assert np.max(np.abs(env.arm.get_joint_positions() - np.array(HOME_POSE))) < 0.01


def test_gripper_open_close_cycle(env):
    assert env.arm.gripper_state() == "open"
    env.arm.close_gripper()
    assert env.arm.wait_for_gripper()
    assert env.arm.gripper_state() == "closed"
    env.arm.open_gripper()
    assert env.arm.wait_for_gripper()
    assert env.arm.gripper_width() > 0.075


def test_gripper_partial_opening(env):
    env.arm.set_gripper_opening(0.04)
    assert env.arm.wait_for_gripper()
    assert env.arm.gripper_width() == pytest.approx(0.04, abs=0.003)
    assert env.arm.gripper_state() == "partial"


def test_gripper_rejects_out_of_range_width(env):
    with pytest.raises(ValueError):
        env.arm.set_gripper_opening(0.2)
    with pytest.raises(ValueError):
        env.arm.set_gripper_opening(-0.01)


def test_gripper_stalls_on_object_instead_of_closing_fully(env):
    """Place a cube between the open fingers and confirm closing is blocked by it."""
    arm = env.arm
    pos, _ = arm.ee_pose()
    # Hold the cube in the air at the grasp point; fixed in place so it cannot fall.
    c = env.client
    c.resetBasePositionAndOrientation(env.bodies["red_cube"], pos.tolist(), [0, 0, 0, 1])
    cid = c.createConstraint(env.bodies["red_cube"], -1, -1, -1, c.JOINT_FIXED,
                             [0, 0, 0], [0, 0, 0], pos.tolist())
    env.step(10)
    arm.close_gripper()
    arm.wait_for_gripper()
    assert 0.03 < arm.gripper_width() < 0.05     # cube is 0.04 m wide
    c.removeConstraint(cid)


def test_status_dictionary_is_complete(env):
    s = env.arm.status()
    assert set(s) == {"joint_positions", "gripper_width", "gripper_state", "end_effector"}
    assert len(s["joint_positions"]) == 7 and len(s["end_effector"]) == 3


def test_reset_restores_home_and_open_gripper(env):
    q = np.array(HOME_POSE)
    q[0] = 0.8
    env.arm.set_joint_targets(q)
    env.arm.close_gripper()
    env.arm.wait_for_arm()
    env.reset()
    assert np.max(np.abs(env.arm.get_joint_positions() - np.array(HOME_POSE))) < 0.01
    assert env.arm.gripper_state() == "open"


def test_arm_at_home_does_not_hide_any_cube_from_camera(env):
    """Regression: a previous home pose put the hand between camera and green cube."""
    seg = env.capture().segmentation
    for color in ("red", "blue", "green", "yellow"):
        assert np.count_nonzero(seg == env.bodies[f"{color}_cube"]) > 50, color
