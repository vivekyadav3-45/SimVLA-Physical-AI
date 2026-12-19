from dataclasses import dataclass
from .phase4_adapter import Phase4Adapter, ExecutionReport
from ..verification.scene_verifier import verify_object_in_container

class VerifiedPhase4Adapter:
    """Wrap Phase 4 execution with an independent post-action scene-state check."""
    def __init__(self, env, controller):
        self.env = env
        self.base = Phase4Adapter(env, controller)

    def execute_pick_and_place(self, object_color: str, destination_color: str) -> ExecutionReport:
        report = self.base.execute_pick_and_place(object_color, destination_color)
        if not report.success:
            return report

        # Let the simulation settle before inspecting the final object pose.
        self.env.step(120)
        check = verify_object_in_container(self.env, object_color, destination_color)
        if not check.verified:
            return ExecutionReport(
                success=False,
                message=f"controller reported success, but Phase 7 scene verification failed: {check.reason}",
                object_body_id=report.object_body_id,
                destination_body_id=report.destination_body_id,
                reached_position=check.object_position,
                failure_code='placement_not_verified',
            )
        return ExecutionReport(
            success=True,
            message=f"Phase 7 independently verified placement: {check.reason}",
            object_body_id=report.object_body_id,
            destination_body_id=report.destination_body_id,
            reached_position=check.object_position,
        )
