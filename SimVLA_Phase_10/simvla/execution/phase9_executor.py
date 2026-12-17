"""Phase 9 fault-aware execution with checkpoints and conservative recovery."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from ..verification.scene_verifier import verify_object_in_container
from ..planning.phase8_planner import Phase8Plan, validate_phase8_plan
from .verified_adapter import VerifiedPhase4Adapter


@dataclass(frozen=True)
class Phase9StepResult:
    step_id: str
    status: str
    success: bool
    message: str
    object_color: str
    destination_color: str
    object_position_before: tuple[float, float, float] | None = None
    object_position_after: tuple[float, float, float] | None = None
    destination_position_after: tuple[float, float, float] | None = None
    recovery_action: str = ""

@dataclass(frozen=True)
class Phase9ExecutionReport:
    success: bool
    completed_steps: int
    total_steps: int
    stopped_early: bool
    started_at: str
    finished_at: str
    results: tuple[Phase9StepResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": 9,
            "success": self.success,
            "completed_steps": self.completed_steps,
            "total_steps": self.total_steps,
            "stopped_early": self.stopped_early,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "results": [asdict(item) for item in self.results],
        }

def _position(env: Any, name: str) -> tuple[float, float, float] | None:
    if name not in env.bodies:
        return None
    values = tuple(float(v) for v in env.get_position(name))
    return values if len(values) == 3 else None

def execute_phase9_plan(
    plan: Phase8Plan,
    env: Any,
    controller: Any,
    *,
    adapter_factory: Callable[[Any, Any], Any] = VerifiedPhase4Adapter,
) -> Phase9ExecutionReport:
    """Execute with scene checkpoints; never blindly retry a failed manipulation.

    If a step appears to have reached its target despite a controller/verification
    failure, scene state is checked independently and the step is reconciled.
    Otherwise execution stops with a recovery instruction for human inspection.
    """
    validate_phase8_plan(plan)
    started = datetime.now(timezone.utc).isoformat()
    adapter = adapter_factory(env, controller)
    results: list[Phase9StepResult] = []
    completed: set[str] = set()

    for step in plan.steps:
        if not set(step.depends_on).issubset(completed):
            results.append(Phase9StepResult(
                step.step_id, "blocked", False,
                "Prerequisite checkpoint did not complete; later action was not attempted.",
                step.object_color, step.destination_color,
                recovery_action="Inspect the scene and resolve the prerequisite before restarting."
            ))
            break

        obj_name = f"{step.object_color}_cube"
        dst_name = f"{step.destination_color}_container"
        before = _position(env, obj_name)
        if before is None or _position(env, dst_name) is None:
            results.append(Phase9StepResult(
                step.step_id, "preflight_failed", False,
                "Required object or destination is missing from the simulation scene.",
                step.object_color, step.destination_color,
                object_position_before=before,
                recovery_action="Restore the missing scene entity; do not start manipulation."
            ))
            break

        # Idempotency guard: don't move an object a second time if the requested
        # target state is already true.
        initial_check = verify_object_in_container(env, step.object_color, step.destination_color)
        if initial_check.verified:
            results.append(Phase9StepResult(
                step.step_id, "already_satisfied", True,
                "Checkpoint found the cube already inside the requested container; action skipped.",
                step.object_color, step.destination_color, before,
                initial_check.object_position, initial_check.destination_position,
                "No recovery needed; the requested scene state already holds."
            ))
            completed.add(step.step_id)
            continue

        try:
            controller_report = adapter.execute_pick_and_place(step.object_color, step.destination_color)
            reported_success = bool(controller_report.success)
            message = str(controller_report.message)
        except Exception as exc:  # convert runtime faults into a safe stop
            reported_success = False
            message = f"Execution raised {type(exc).__name__}: {exc}"

        env.step(120)
        check = verify_object_in_container(env, step.object_color, step.destination_color)
        after = _position(env, obj_name)
        destination_after = _position(env, dst_name)

        if check.verified:
            status = "completed" if reported_success else "reconciled_after_reported_failure"
            results.append(Phase9StepResult(
                step.step_id, status, True,
                ("Controller and independent checkpoint succeeded: " if reported_success
                 else "Controller reported failure, but independent scene checkpoint confirms target state: ") + check.reason,
                step.object_color, step.destination_color, before, after, destination_after,
                "No retry performed; checkpoint confirms the requested final state."
            ))
            completed.add(step.step_id)
            continue

        results.append(Phase9StepResult(
            step.step_id, "failed", False,
            f"{message}; independent checkpoint failed: {check.reason}",
            step.object_color, step.destination_color, before, after, destination_after,
            "Execution stopped safely. Inspect the robot, cube, and container in the GUI; reset or manually recover the scene before rerunning. No automatic retry was attempted."
        ))
        break

    stopped = len(completed) < len(plan.steps)
    success = len(completed) == len(plan.steps)
    return Phase9ExecutionReport(
        success, len(completed), len(plan.steps), stopped,
        started, datetime.now(timezone.utc).isoformat(), tuple(results)
    )
