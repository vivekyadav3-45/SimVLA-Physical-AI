from types import SimpleNamespace

from simvla.execution.phase9_executor import execute_phase9_plan
from simvla.planning.phase8_planner import build_phase8_plan


class FakeEnv:
    def __init__(self):
        self.bodies = {"red_cube": 1, "blue_container": 2,
                       "green_cube": 3, "red_container": 4}
        self.positions = {
            "red_cube": (0.0, 0.0, 0.03),
            "blue_container": (0.4, 0.0, 0.02),
            "green_cube": (0.0, 0.2, 0.03),
            "red_container": (0.4, 0.2, 0.02),
        }
    def get_position(self, name):
        return self.positions[name]
    def step(self, count=1):
        return None

class FakeAdapter:
    def __init__(self, env, controller):
        self.env = env
    def execute_pick_and_place(self, obj, dst):
        self.env.positions[f"{obj}_cube"] = self.env.positions[f"{dst}_container"]
        return SimpleNamespace(success=True, message="fake controller success")

class FailingButMovedAdapter:
    def __init__(self, env, controller):
        self.env = env
    def execute_pick_and_place(self, obj, dst):
        self.env.positions[f"{obj}_cube"] = self.env.positions[f"{dst}_container"]
        return SimpleNamespace(success=False, message="simulated controller warning")

class FailingAdapter:
    def __init__(self, env, controller):
        self.env = env
    def execute_pick_and_place(self, obj, dst):
        return SimpleNamespace(success=False, message="simulated grasp failure")


def instruction():
    return build_phase8_plan(
        "Move the red cube to the blue container, then move the green cube to the red container."
    )

def test_successful_execution_records_checkpoints():
    env = FakeEnv()
    report = execute_phase9_plan(instruction(), env, None, adapter_factory=FakeAdapter)
    assert report.success
    assert report.completed_steps == 2
    assert [r.status for r in report.results] == ["completed", "completed"]

def test_reconciles_failure_when_scene_confirms_target():
    env = FakeEnv()
    report = execute_phase9_plan(instruction(), env, None, adapter_factory=FailingButMovedAdapter)
    assert report.success
    assert report.results[0].status == "reconciled_after_reported_failure"

def test_stops_without_blind_retry_when_checkpoint_fails():
    env = FakeEnv()
    report = execute_phase9_plan(instruction(), env, None, adapter_factory=FailingAdapter)
    assert not report.success
    assert report.stopped_early
    assert report.completed_steps == 0
    assert report.results[0].status == "failed"
    assert "No automatic retry" in report.results[0].recovery_action

def test_skips_action_if_target_state_already_holds():
    env = FakeEnv()
    env.positions["red_cube"] = env.positions["blue_container"]
    report = execute_phase9_plan(instruction(), env, None, adapter_factory=FakeAdapter)
    assert report.results[0].status == "already_satisfied"
    assert report.completed_steps == 2

def test_missing_scene_entity_fails_preflight():
    env = FakeEnv()
    del env.bodies["red_cube"]
    report = execute_phase9_plan(instruction(), env, None, adapter_factory=FakeAdapter)
    assert not report.success
    assert report.results[0].status == "preflight_failed"
