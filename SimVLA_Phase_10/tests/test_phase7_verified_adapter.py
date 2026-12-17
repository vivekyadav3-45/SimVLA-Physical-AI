from types import SimpleNamespace
from simvla.execution.verified_adapter import VerifiedPhase4Adapter

class FakeEnv:
    def __init__(self, final_obj):
        self.bodies = {"red_cube": 1, "blue_container": 2}
        self.final_obj = final_obj
        self.stepped = 0
    def step(self, n=1):
        self.stepped += n
    def get_position(self, name):
        return self.final_obj if name == "red_cube" else (0.65, -0.25, 0.0)

class FakeController:
    def pick_color_and_place(self, color, destination):
        return SimpleNamespace(success=True, message="controller says success", reached_position=None)

def test_verified_adapter_accepts_correct_final_pose():
    env = FakeEnv((0.65, -0.25, 0.03))
    report = VerifiedPhase4Adapter(env, FakeController()).execute_pick_and_place("red", "blue")
    assert report.success
    assert "independently verified" in report.message
    assert env.stepped >= 120

def test_verified_adapter_rejects_false_success_pose():
    env = FakeEnv((0.35, 0.2, 0.03))
    report = VerifiedPhase4Adapter(env, FakeController()).execute_pick_and_place("red", "blue")
    assert not report.success
    assert "verification failed" in report.message
