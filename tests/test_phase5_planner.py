from simvla.language.parser import parse_instruction
from simvla.planning.task_planner import build_plan

def test_plan_sequence():
    plan = build_plan(parse_instruction("Move the red cube to the blue container"))
    assert [a.name for a in plan.actions] == [
        "detect_scene", "ground_object", "ground_destination", "pick", "place", "verify"
    ]
