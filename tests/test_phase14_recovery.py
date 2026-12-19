"""Dependency-light Phase 14 tests. Physics is evaluated by evaluate_phase14."""
from dataclasses import dataclass
from types import SimpleNamespace
import unittest

from simvla.execution.recovery_policy import RecoveryPreparation, run_recovery
from simvla.execution.phase4_adapter import Phase4Adapter
from simvla.execution.phase9_executor import execute_phase9_plan
from simvla.visibility_recovery import search_retry_cube, ALTERNATE_VIEWS
from scripts.evaluate_phase14 import score_scenario
from test_visibility_recovery import FakeEnvironment, FakeDetector, frame
from test_phase9_executor import (
    FakeEnv, FakeAdapter, instruction,
    test_successful_execution_records_checkpoints,
    test_reconciles_failure_when_scene_confirms_target,
    test_stops_without_blind_retry_when_checkpoint_fails,
    test_skips_action_if_target_state_already_holds,
    test_missing_scene_entity_fails_preflight,
)


@dataclass(frozen=True)
class Outcome:
    success: bool
    message: str
    failure_code: str | None = None
    motion: object | None = None


class RecoveryTests(unittest.TestCase):
    def execute(self, outcomes, prepared=True, max_retries=1):
        attempts, preparations, records = [], [], []
        def attempt(i):
            attempts.append(i)
            return outcomes[i]
        def prepare(code):
            preparations.append(code)
            return RecoveryPreparation(prepared, "prep")
        result = run_recovery(attempt, prepare, max_retries=max_retries,
                              record=lambda *args: records.append(args))
        return result, attempts, preparations, records

    def test_success_first_try(self):
        result, attempts, prep, events = self.execute([Outcome(True, "done")])
        self.assertTrue(result.success)
        self.assertEqual(attempts, [0])
        self.assertFalse(prep)
        self.assertFalse(events)

    def test_retry_missed_grasp(self):
        result, attempts, prep, events = self.execute([
            Outcome(False, "miss", "grasp_missed"), Outcome(True, "done")])
        self.assertTrue(result.success)
        self.assertEqual(attempts, [0, 1])
        self.assertEqual(prep, ["grasp_missed"])
        self.assertEqual([e[0] for e in events], ["attempt_failed", "prepare_started",
                                               "prepare_succeeded", "retry_started", "retry_succeeded"])

    def test_retry_missing_vision(self):
        self.assertTrue(self.execute([
            Outcome(False, "miss", "vision_missing"), Outcome(True, "done")])[0].success)

    def test_block_unclassified_and_motion_faults(self):
        for code in (None, "motion_failed", "retreat_failed", "runtime_fault",
                     "gripper_open_failed", "gripper_reopen_failed", "placement_not_verified",
                     "invalid_detection", "unknown"):
            with self.subTest(code=code):
                result, attempts, prep, events = self.execute([Outcome(False, "fault", code)])
                self.assertFalse(result.success)
                self.assertEqual(attempts, [0])
                self.assertFalse(prep)
                self.assertEqual(events[-1][0], "safe_stop")

    def test_retry_exhausted(self):
        miss = Outcome(False, "miss", "grasp_missed")
        result, attempts, prep, events = self.execute([miss, miss])
        self.assertFalse(result.success)
        self.assertEqual(attempts, [0, 1])
        self.assertEqual(len(prep), 1)
        self.assertEqual(events[-1][0], "safe_stop")

    def test_no_retry_when_disabled(self):
        result, attempts, prep, events = self.execute(
            [Outcome(False, "miss", "grasp_missed")], max_retries=0)
        self.assertFalse(result.success)
        self.assertEqual(attempts, [0])
        self.assertFalse(prep)

    def test_failed_preparation(self):
        result, attempts, prep, events = self.execute(
            [Outcome(False, "miss", "vision_missing")], prepared=False)
        self.assertEqual(attempts, [0])
        self.assertEqual(result.failure_code, "recovery_preparation_failed")
        self.assertEqual(events[-1][0], "safe_stop")

    def test_exception_never_retries(self):
        calls = []
        def attempt(i):
            calls.append(i)
            raise RuntimeError("unexpected")
        with self.assertRaises(RuntimeError):
            run_recovery(attempt, lambda code: self.fail("unexpected preparation"),
                         max_retries=1, record=lambda *args: None)
        self.assertEqual(calls, [0])

    def test_invalid_budget_rejected(self):
        for budget in (-1, 2, True, 1.0):
            with self.assertRaises(ValueError):
                run_recovery(None, None, max_retries=budget, record=None)

    def test_fresh_camera_alternate_first(self):
        env = FakeEnvironment({"negative_y": frame()})
        result = search_retry_cube(env, FakeDetector(), "yellow", 7)
        self.assertEqual(result.view, "negative_y")
        self.assertEqual(env.called, ["positive_y", "negative_y"])

    def test_retry_camera_bounded(self):
        env = FakeEnvironment({})
        result = search_retry_cube(env, FakeDetector(), "yellow", 7)
        self.assertIsNone(result.detection)
        self.assertEqual(env.called, [*ALTERNATE_VIEWS, "primary"])

    def test_adapter_passes_code(self):
        env = FakeEnv()
        ctrl = SimpleNamespace(pick_color_and_place=lambda *a: Outcome(False, "collision", "motion_failed"))
        result = Phase4Adapter(env, ctrl).execute_pick_and_place("red", "blue")
        self.assertEqual(result.failure_code, "motion_failed")

    def test_classified_fault_blocks_next_even_if_cube_inside(self):
        env, calls = FakeEnv(), []
        class CollisionAdapter(FakeAdapter):
            def execute_pick_and_place(self, obj, dst):
                calls.append(obj)
                super().execute_pick_and_place(obj, dst)
                return Outcome(False, "collision", "motion_failed")
        report = execute_phase9_plan(instruction(), env, None, adapter_factory=CollisionAdapter)
        self.assertFalse(report.success)
        self.assertEqual(calls, ["red"])
        self.assertEqual(report.completed_steps, 0)
        self.assertEqual(report.results[0].failure_code, "motion_failed")

    def test_runtime_error_blocks_next_even_if_cube_inside(self):
        calls = []
        class ErrorAdapter(FakeAdapter):
            def execute_pick_and_place(self, obj, dst):
                calls.append(obj)
                super().execute_pick_and_place(obj, dst)
                raise RuntimeError("unexpected")
        report = execute_phase9_plan(instruction(), FakeEnv(), None, adapter_factory=ErrorAdapter)
        self.assertFalse(report.success)
        self.assertEqual(calls, ["red"])
        self.assertEqual(report.results[0].failure_code, "runtime_fault")

    def test_recovered_step_records_retry_count(self):
        controller = SimpleNamespace(recovery_events=[])
        class RecoveredAdapter(FakeAdapter):
            def execute_pick_and_place(self, obj, dst):
                if obj == "red":
                    controller.recovery_events.extend([
                        {"event": "retry_started"}, {"event": "retry_succeeded"}])
                return super().execute_pick_and_place(obj, dst)
        report = execute_phase9_plan(instruction(), FakeEnv(), controller, adapter_factory=RecoveredAdapter)
        self.assertTrue(report.success)
        self.assertEqual(report.results[0].status, "completed_after_recovery")
        self.assertEqual(report.results[1].status, "completed")
        self.assertEqual(len(report.to_dict()["recovery_events"]), 2)

    def test_benchmark_does_not_accept_uninjected_success(self):
        self.assertFalse(score_scenario({"success": True}, True, True))
        self.assertTrue(score_scenario({"success": True}, False, True))
        events = [{"event": "injected_missed_grasp"}, {"event": "retry_started"}, {"event": "retry_succeeded"}]
        self.assertTrue(score_scenario({"success": True, "recovery_events": events}, True, True))
        stopped = {"success": False, "results": [{"failure_code": "grasp_missed"}],
                   "recovery_events": [{"event": "injected_missed_grasp"}, {"event": "safe_stop"}]}
        self.assertTrue(score_scenario(stopped, True, False))
        self.assertFalse(score_scenario(stopped, True, True))

    def test_previous_executor_behavior(self):
        for test in (test_successful_execution_records_checkpoints,
                     test_reconciles_failure_when_scene_confirms_target,
                     test_stops_without_blind_retry_when_checkpoint_fails,
                     test_skips_action_if_target_state_already_holds,
                     test_missing_scene_entity_fails_preflight):
            with self.subTest(test=test.__name__):
                test()


if __name__ == "__main__":
    unittest.main()
