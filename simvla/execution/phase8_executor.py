"""Execute a Phase 8 plan through the independently verified Phase 7 adapter."""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from ..planning.phase8_planner import Phase8Plan, validate_phase8_plan
from ..execution.verified_adapter import VerifiedPhase4Adapter


@dataclass(frozen=True)
class Phase8StepResult:
    step_id: str
    success: bool
    message: str
    object_body_id: int | None = None
    destination_body_id: int | None = None


@dataclass(frozen=True)
class Phase8ExecutionReport:
    success: bool
    completed_steps: int
    total_steps: int
    stopped_early: bool
    results: tuple[Phase8StepResult, ...]


def execute_phase8_plan(
    plan: Phase8Plan, env: Any, controller: Any
) -> Phase8ExecutionReport:
    validate_phase8_plan(plan)
    adapter = VerifiedPhase4Adapter(env, controller)
    results: list[Phase8StepResult] = []
    completed: set[str] = set()

    for step in plan.steps:
        # Dependencies must have completed successfully before this action.
        if not set(step.depends_on).issubset(completed):
            results.append(
                Phase8StepResult(
                    step.step_id, False, "Blocked: prerequisite step did not complete."
                )
            )
            return Phase8ExecutionReport(
                False, len(completed), len(plan.steps), True, tuple(results)
            )

        obj_name = f"{step.object_color}_cube"
        dst_name = f"{step.destination_color}_container"
        missing = [name for name in (obj_name, dst_name) if name not in env.bodies]
        if missing:
            results.append(
                Phase8StepResult(
                    step.step_id,
                    False,
                    "Preflight failed; missing scene object(s): " + ", ".join(missing),
                )
            )
            return Phase8ExecutionReport(
                False, len(completed), len(plan.steps), True, tuple(results)
            )

        report = adapter.execute_pick_and_place(
            step.object_color, step.destination_color
        )
        results.append(
            Phase8StepResult(
                step.step_id,
                bool(report.success),
                report.message,
                report.object_body_id,
                report.destination_body_id,
            )
        )
        if not report.success:
            return Phase8ExecutionReport(
                False, len(completed), len(plan.steps), True, tuple(results)
            )
        completed.add(step.step_id)

    return Phase8ExecutionReport(
        True, len(completed), len(plan.steps), False, tuple(results)
    )
