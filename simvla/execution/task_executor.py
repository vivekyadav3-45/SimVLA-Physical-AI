from ..planning.task_planner import TaskPlan
from .phase4_adapter import Phase4Adapter, ExecutionReport


def execute_plan(plan: TaskPlan, adapter: Phase4Adapter) -> ExecutionReport:
    return adapter.execute_pick_and_place(
        plan.task.object.color,
        plan.task.destination.color,
    )
