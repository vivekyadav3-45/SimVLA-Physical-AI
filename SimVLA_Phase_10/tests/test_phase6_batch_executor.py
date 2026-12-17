from types import SimpleNamespace
from simvla.language.batch_parser import parse_batch_instruction
from simvla.planning.batch_planner import build_batch_plan
from simvla.execution.batch_executor import execute_batch

class FakeAdapter:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.calls = []
    def execute_pick_and_place(self, obj, dst):
        self.calls.append((obj, dst))
        ok = next(self.outcomes)
        return SimpleNamespace(
            success=ok, message="ok" if ok else "simulated failure",
            object_body_id=1, destination_body_id=2
        )

def _plan():
    return build_batch_plan(parse_batch_instruction(
        "Move the red cube to the blue container, then move the green cube to the red container"
    ))

def test_batch_executor_runs_all_successful_tasks():
    adapter = FakeAdapter([True, True])
    report = execute_batch(_plan(), adapter)
    assert report.success
    assert report.completed_steps == 2
    assert len(adapter.calls) == 2

def test_batch_executor_stops_after_failure():
    adapter = FakeAdapter([False, True])
    report = execute_batch(_plan(), adapter)
    assert not report.success
    assert report.stopped_early
    assert report.completed_steps == 0
    assert len(adapter.calls) == 1
