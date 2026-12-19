from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class ExecutionReport:
    success: bool
    message: str
    object_body_id: int | None = None
    destination_body_id: int | None = None
    reached_position: tuple[float, float, float] | None = None
    failure_code: str | None = None

class Phase4Adapter:
    """Adapter to the actual Phase 4 VisionGuidedController API in this project."""

    def __init__(self, env: Any, controller: Any):
        self.env = env
        self.controller = controller

    def execute_pick_and_place(self, object_color: str, destination_color: str) -> ExecutionReport:
        object_name = f"{object_color}_cube"
        destination_name = f"{destination_color}_container"
        if object_name not in self.env.bodies:
            return ExecutionReport(False, f"Object not present in scene: {object_name}")
        if destination_name not in self.env.bodies:
            return ExecutionReport(False, f"Destination not present in scene: {destination_name}")

        object_id = int(self.env.bodies[object_name])
        destination_id = int(self.env.bodies[destination_name])
        result = self.controller.pick_color_and_place(object_color, destination_name)
        position = getattr(result, "reached_position", None)
        return ExecutionReport(
            success=bool(getattr(result, "success", False)),
            message=str(getattr(result, "message", "Phase 4 controller returned no message")),
            object_body_id=object_id,
            destination_body_id=destination_id,
            reached_position=tuple(float(v) for v in position) if position is not None else None,
            failure_code=getattr(result, 'failure_code', None),
        )
