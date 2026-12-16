import numpy as np
import pytest

from simvla.config import SimConfig
from simvla.sim import SimulationEnvironment
from simvla.sim.environment import CUBE_HALF, CUBE_SPAWNS


@pytest.fixture()
def env():
    cfg = SimConfig(gui=False, settle_steps=240)
    with SimulationEnvironment(cfg) as e:
        yield e


def test_all_bodies_created(env):
    expected = {"floor", "table", "red_cube", "blue_cube", "green_cube",
                "yellow_cube", "red_container", "blue_container"}
    assert expected <= set(env.bodies)


def test_cubes_rest_on_table_under_gravity(env):
    for color in CUBE_SPAWNS:
        z = env.get_position(f"{color}_cube")[2]
        assert z == pytest.approx(CUBE_HALF, abs=0.005), color


def test_cubes_stay_near_spawn(env):
    for color, (x, y) in CUBE_SPAWNS.items():
        px, py, _ = env.get_position(f"{color}_cube")
        assert abs(px - x) < 0.01 and abs(py - y) < 0.01, color


def test_containers_are_static(env):
    before = env.get_position("blue_container")
    env.step(240)
    assert env.get_position("blue_container") == before


def test_camera_frame_shape(env):
    f = env.capture()
    assert f.rgb.shape == (480, 640, 3) and f.rgb.dtype == np.uint8
    assert f.depth_buffer.shape == (480, 640)
    assert f.segmentation.shape == (480, 640)


def _count(rgb, cond):
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    return int(np.count_nonzero(cond(r, g, b)))


def test_camera_sees_every_cube_colour(env):
    rgb = env.capture().rgb
    masks = {
        "red": lambda r, g, b: (r > g + 60) & (r > b + 60),
        "green": lambda r, g, b: (g > r + 60) & (g > b + 60),
        "blue": lambda r, g, b: (b > r + 60) & (b > g + 60),
        "yellow": lambda r, g, b: (r > 150) & (g > 150) & (b < 80),
    }
    for color, m in masks.items():
        assert _count(rgb, m) > 50, f"{color} not visible"


def test_reset_is_deterministic(env):
    before = {n: env.get_position(n) for n in env.bodies if n.endswith("cube")}
    env.step(500)
    env.reset()
    for n, pos in before.items():
        assert np.allclose(pos, env.get_position(n), atol=1e-3)
