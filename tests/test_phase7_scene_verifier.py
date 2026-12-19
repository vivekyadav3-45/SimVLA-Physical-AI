from types import SimpleNamespace
from simvla.verification.scene_verifier import verify_object_in_container

def make_env(obj, dst):
    return SimpleNamespace(
        bodies={"red_cube": 1, "blue_container": 2},
        get_position=lambda name: obj if name == "red_cube" else dst,
    )

def test_verifies_cube_inside_container():
    result = verify_object_in_container(make_env((0.65, -0.25, 0.03), (0.65, -0.25, 0.0)), "red", "blue")
    assert result.verified

def test_rejects_cube_outside_xy_bounds():
    result = verify_object_in_container(make_env((0.9, -0.25, 0.03), (0.65, -0.25, 0.0)), "red", "blue")
    assert not result.verified
    assert "xy_ok=False" in result.reason

def test_rejects_cube_outside_height_bounds():
    result = verify_object_in_container(make_env((0.65, -0.25, 0.3), (0.65, -0.25, 0.0)), "red", "blue")
    assert not result.verified
    assert "z_ok=False" in result.reason

def test_missing_entity_fails_closed():
    env = SimpleNamespace(bodies={}, get_position=lambda name: (0, 0, 0))
    result = verify_object_in_container(env, "red", "blue")
    assert not result.verified
