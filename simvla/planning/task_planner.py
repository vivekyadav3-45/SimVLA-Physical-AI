from dataclasses import dataclass
from ..language.schemas import TaskSpec


@dataclass(frozen=True)
class PlannedAction:
    step: int
    name: str
    target: str


@dataclass(frozen=True)
class TaskPlan:
    task: TaskSpec
    actions: tuple[PlannedAction, ...]


def build_plan(task: TaskSpec) -> TaskPlan:
    obj = f"{task.object.color} cube"
    dst = f"{task.destination.color} container"
    return TaskPlan(
        task,
        (
            PlannedAction(1, "detect_scene", "camera scene"),
            PlannedAction(2, "ground_object", obj),
            PlannedAction(3, "ground_destination", dst),
            PlannedAction(4, "pick", obj),
            PlannedAction(5, "place", dst),
            PlannedAction(6, "verify", f"{obj} inside {dst}"),
        ),
    )
