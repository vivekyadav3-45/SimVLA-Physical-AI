import pytest
from simvla.language.batch_parser import parse_batch_instruction
from simvla.language.parser import InstructionError

def test_parse_two_tasks():
    batch = parse_batch_instruction(
        "Move the red cube to the blue container, then move the green cube to the red container."
    )
    assert len(batch.tasks) == 2
    assert batch.tasks[0].object.color == "red"
    assert batch.tasks[1].object.color == "green"

def test_parse_three_tasks_with_and_then():
    batch = parse_batch_instruction(
        "Put the red cube in the blue container and then put the yellow cube in the red container."
    )
    assert len(batch.tasks) == 2
    assert batch.tasks[1].object.color == "yellow"

def test_reject_bad_task_in_sequence():
    with pytest.raises(InstructionError):
        parse_batch_instruction("Move the red cube to the blue container, then dance")

def test_reject_empty_batch():
    with pytest.raises(InstructionError):
        parse_batch_instruction(" ")
