import pytest
from simvla.language.parser import parse_instruction, InstructionError

@pytest.mark.parametrize("text,obj,dst", [
    ("Pick up the red cube and place it inside the blue container.", "red", "blue"),
    ("Move the green cube to the red container", "green", "red"),
    ("Put the yellow cube in the blue container.", "yellow", "blue"),
    ("Grab blue cube and place it into red container", "blue", "red"),
])
def test_supported_commands(text, obj, dst):
    task = parse_instruction(text)
    assert task.object.color == obj
    assert task.destination.color == dst

def test_rejects_unavailable_container_color():
    with pytest.raises(InstructionError):
        parse_instruction("Move the red cube into the green container")

def test_rejects_unsupported_action():
    with pytest.raises(InstructionError):
        parse_instruction("Dance with the red cube")

def test_rejects_empty():
    with pytest.raises(InstructionError):
        parse_instruction("")
