from types import SimpleNamespace
from simvla.execution.phase4_adapter import Phase4Adapter
from simvla.execution.task_executor import execute_plan
from simvla.language.parser import parse_instruction
from simvla.planning.task_planner import build_plan

def test_adapter_calls_phase4_controller():
    env = SimpleNamespace(bodies={"red_cube": 10, "blue_container": 20})
    controller = SimpleNamespace(
        pick_color_and_place=lambda color, container: SimpleNamespace(
            success=True, message="completed", reached_position=(0.1, 0.2, 0.03)
        )
    )
    report = execute_plan(
        build_plan(parse_instruction("Put the red cube in the blue container")),
        Phase4Adapter(env, controller),
    )
    assert report.success is True
    assert report.object_body_id == 10
    assert report.destination_body_id == 20
