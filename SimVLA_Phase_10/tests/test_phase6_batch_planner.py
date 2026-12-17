from simvla.language.batch_parser import parse_batch_instruction
from simvla.planning.batch_planner import build_batch_plan

def test_batch_plan_preserves_order():
    batch = parse_batch_instruction(
        "Move the red cube to the blue container, then move the green cube to the red container"
    )
    plan = build_batch_plan(batch)
    assert len(plan.tasks) == 2
    assert plan.tasks[0].task.object.color == "red"
    assert plan.tasks[1].task.object.color == "green"
