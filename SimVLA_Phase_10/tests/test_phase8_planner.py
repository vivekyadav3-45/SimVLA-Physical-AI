import pytest
from simvla.planning.phase8_planner import build_phase8_plan, validate_phase8_plan
from simvla.language.parser import InstructionError

def test_builds_ordered_dependency_graph():
    plan = build_phase8_plan(
        "Move the red cube to the blue container, then move the green cube to the red container."
    )
    assert len(plan.steps) == 2
    assert plan.steps[0].depends_on == ()
    assert plan.steps[1].depends_on == ("task_1",)
    validate_phase8_plan(plan)

def test_plan_json_is_serializable():
    import json
    plan = build_phase8_plan("Pick up the red cube and place it inside the blue container.")
    assert json.loads(json.dumps(plan.to_dict()))["phase"] == 8

def test_rejects_reusing_same_cube():
    with pytest.raises(InstructionError):
        build_phase8_plan(
            "Move the red cube to the blue container, then move the red cube to the green container."
        )

def test_rejects_empty_instruction():
    with pytest.raises(InstructionError):
        build_phase8_plan("   ")
