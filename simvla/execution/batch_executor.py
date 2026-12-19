from dataclasses import dataclass
from .phase4_adapter import Phase4Adapter
from ..planning.batch_planner import BatchPlan


@dataclass(frozen=True)
class StepExecution:
    index: int
    success: bool
    message: str
    object_body_id: int | None
    destination_body_id: int | None


@dataclass(frozen=True)
class BatchExecutionReport:
    success: bool
    completed_steps: int
    total_steps: int
    stopped_early: bool
    results: tuple[StepExecution, ...]


def execute_batch(plan: BatchPlan, adapter: Phase4Adapter) -> BatchExecutionReport:
    """Execute tasks in order and stop immediately on the first reported failure."""
    results = []
    for index, task_plan in enumerate(plan.tasks, start=1):
        report = adapter.execute_pick_and_place(
            task_plan.task.object.color,
            task_plan.task.destination.color,
        )
        success = bool(report.success)
        results.append(
            StepExecution(
                index=index,
                success=success,
                message=str(report.message),
                object_body_id=report.object_body_id,
                destination_body_id=report.destination_body_id,
            )
        )
        if not success:
            return BatchExecutionReport(
                success=False,
                completed_steps=index - 1,
                total_steps=len(plan.tasks),
                stopped_early=True,
                results=tuple(results),
            )
    return BatchExecutionReport(
        success=True,
        completed_steps=len(results),
        total_steps=len(plan.tasks),
        stopped_early=False,
        results=tuple(results),
    )
