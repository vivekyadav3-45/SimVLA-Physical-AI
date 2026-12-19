from dataclasses import dataclass
from ..language.batch_schemas import BatchTaskSpec
from .task_planner import TaskPlan, build_plan


@dataclass(frozen=True)
class BatchPlan:
    tasks: tuple[TaskPlan, ...]


def build_batch_plan(batch: BatchTaskSpec) -> BatchPlan:
    return BatchPlan(tasks=tuple(build_plan(task) for task in batch.tasks))
