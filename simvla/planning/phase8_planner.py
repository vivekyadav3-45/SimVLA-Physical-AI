"""Phase 8 dependency-aware task planning built on the Phase 7 parser."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any
from ..language.batch_parser import parse_batch_instruction
from ..language.parser import COLORS, CONTAINER_COLORS, InstructionError

@dataclass(frozen=True)
class PlannedStep:
    step_id: str
    task_index: int
    object_color: str
    destination_color: str
    depends_on: tuple[str, ...]
    action: str = "verified_pick_and_place"

@dataclass(frozen=True)
class Phase8Plan:
    source_text: str
    steps: tuple[PlannedStep, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": 8,
            "planner": "deterministic_dependency_planner",
            "source_text": self.source_text,
            "steps": [
                {**asdict(step), "depends_on": list(step.depends_on)}
                for step in self.steps
            ],
        }

def build_phase8_plan(instruction: str) -> Phase8Plan:
    """Convert a supported multi-task instruction into a validated linear DAG.

    The current world has one cube per colour. Reusing the same cube in
    multiple tasks is rejected because Phase 7's scene does not model
    repeated retrieval or a persistent symbolic world-state planner.
    """
    batch = parse_batch_instruction(instruction)
    seen_objects: set[str] = set()
    steps: list[PlannedStep] = []
    previous_id: str | None = None

    for index, task in enumerate(batch.tasks, start=1):
        obj = task.object.color.lower()
        dst = task.destination.color.lower()
        if obj in seen_objects:
            raise InstructionError(
                f"'{obj} cube' is requested more than once. Phase 8 currently "
                "supports one move per cube per run."
            )
        seen_objects.add(obj)
        step_id = f"task_{index}"
        steps.append(PlannedStep(
            step_id=step_id,
            task_index=index,
            object_color=obj,
            destination_color=dst,
            depends_on=(previous_id,) if previous_id else (),
        ))
        previous_id = step_id

    if not steps:
        raise InstructionError("The instruction did not produce any executable tasks.")
    return Phase8Plan(source_text=instruction.strip(), steps=tuple(steps))

def validate_phase8_plan(plan: Phase8Plan) -> None:
    """Fail closed on malformed dependencies or unsupported task references."""
    if not 1 <= len(plan.steps) <= len(COLORS):
        raise ValueError("Plan must contain 1–4 moves.")
    objects = [step.object_color for step in plan.steps]
    if len(objects) != len(set(objects)):
        raise ValueError("Each cube may be moved only once per run.")
    ids = [step.step_id for step in plan.steps]
    if len(ids) != len(set(ids)):
        raise ValueError("Plan contains duplicate step IDs.")
    completed: set[str] = set()
    for step in plan.steps:
        if step.object_color not in COLORS:
            raise ValueError(f"Unsupported cube colour: {step.object_color}")
        if step.destination_color not in CONTAINER_COLORS:
            raise ValueError(f"Unsupported container colour: {step.destination_color}")
        if any(dep not in completed for dep in step.depends_on):
            raise ValueError(f"Step {step.step_id} has a missing or forward dependency.")
        completed.add(step.step_id)
