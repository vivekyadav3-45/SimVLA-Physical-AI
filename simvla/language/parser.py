import re
from .schemas import TaskSpec, ObjectSpec, DestinationSpec


class InstructionError(ValueError):
    """Raised when a command is not supported by the current Phase 5 grammar."""


COLORS = ("red", "blue", "green", "yellow")
CONTAINER_COLORS = ("red", "blue")

_PATTERNS = (
    re.compile(
        r"^(?:pick up|grab|take)\s+(?:the\s+)?"
        r"(red|blue|green|yellow)\s+cube\s+"
        r"(?:and\s+)?(?:put|place|drop|move)\s+(?:it\s+)?"
        r"(?:inside|into|in|to)\s+(?:the\s+)?(red|blue)\s+container$"
    ),
    re.compile(
        r"^(?:move|put|place)\s+(?:the\s+)?"
        r"(red|blue|green|yellow)\s+cube\s+"
        r"(?:inside|into|in|to)\s+(?:the\s+)?(red|blue)\s+container$"
    ),
)


def parse_instruction(text: str) -> TaskSpec:
    if not isinstance(text, str) or not text.strip():
        raise InstructionError("Instruction must be a non-empty string.")
    normalized = re.sub(r"[.!?]+$", "", text.strip().lower())
    match = next(
        (p.fullmatch(normalized) for p in _PATTERNS if p.fullmatch(normalized)), None
    )
    if match is None:
        raise InstructionError(
            "Unsupported command. Example: 'Pick up the red cube and place it "
            "inside the blue container.' Available cubes: red, blue, green, yellow. "
            "Available containers: red, blue."
        )
    object_color, destination_color = match.groups()
    return TaskSpec(
        action="pick_and_place",
        object=ObjectSpec(color=object_color),
        destination=DestinationSpec(color=destination_color),
        source_text=text.strip(),
    )
