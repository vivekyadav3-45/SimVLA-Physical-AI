import numpy as np
import pytest

from simvla.config import SimConfig
from simvla.manipulation import ManipulationController, ManipulationError
from simvla.robot.arm import HOME_POSE, JointLimitError
from simvla.sim import SimulationEnvironment


@pytest.fixture()
def env():
    with SimulationEnvironment(SimConfig(gui=False, settle_steps=240)) as e:
        yield e


def test_controller_uses_existing_phase2_arm(env):
    controller = ManipulationController(env)
    assert controller.arm is env.arm
    assert controller.held_body is None


def test_ik_returns_seven_finite_joint_values_for_home_pose(env):
    controller = ManipulationController(env)
    pos, orn = env.arm.ee_pose()
    q = controller.solve_ik(pos, orn)
    assert q.shape == (7,)
    assert np.all(np.isfinite(q))


@pytest.mark.parametrize("position", [[0, 0], [0, 0, np.nan], [np.inf, 0, 0]])
def test_ik_rejects_invalid_positions(env, position):
    with pytest.raises(ValueError):
        ManipulationController(env).solve_ik(position)


def test_ik_rejects_targets_outside_conservative_workspace(env):
    with pytest.raises(ManipulationError):
        ManipulationController(env).solve_ik([3.0, 0.0, 0.5])


def test_joint_interpolation_rejects_invalid_joint_target(env):
    controller = ManipulationController(env)
    bad = list(HOME_POSE)
    bad[0] = 99
    with pytest.raises(JointLimitError):
        controller.move_joints(bad)


def test_named_object_and_container_are_validated(env):
    controller = ManipulationController(env)
    with pytest.raises(ValueError):
        controller.pick_and_place("purple_cube", "blue_container")
    with pytest.raises(ValueError):
        controller.pick_and_place("red_cube", "purple_container")


def test_held_object_state_starts_empty(env):
    assert ManipulationController(env).held_body is None
