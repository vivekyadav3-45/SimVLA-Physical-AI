"""Deterministic parsing for individual and grouped pick-and-place commands."""

import re

from .batch_schemas import BatchTaskSpec
from .parser import COLORS, CONTAINER_COLORS, InstructionError, parse_instruction
from .schemas import DestinationSpec, ObjectSpec, TaskSpec


class UnsupportedWording(InstructionError):
    """The deterministic grammar could not recognize the instruction's wording."""


_COLOR_LIST = re.compile(
    r"(?:red|blue|green|yellow)(?:\s*(?:,\s*(?:and\s+)?|\s+and\s+)\s*"
    r"(?:red|blue|green|yellow))*"
)
# Split after a complete destination, never inside a colour list or
# the phrase 'pick ... and place ...'.
_CLAUSE_BOUNDARY = re.compile(
    r"\s*;\s*|,?\s*\b(?:and\s+)?then\b\s*|"
    r"(?<=container)\s*(?:,\s*(?:and\s+)?|\s+and\s+)",
    re.IGNORECASE,
)
_CLAUSE = re.compile(
    r"(?:(?:move|put|place|drop|deposit|transfer)\s+)?"
    r"(?P<objects>.+?)\s+(?:inside\s+of|inside|into|in|to)\s+"
    r"(?:the\s+)?(?P<target>[a-z]+)\s+container$"
)
_PICK_CLAUSE = re.compile(
    r"(?:pick(?:\s+up)?|grab|take)\s+(?P<objects>.+?)\s+"
    r"(?:and\s+)?(?:put|place|drop|move)\s+(?:(?:it|them)\s+)?"
    r"(?:inside\s+of|inside|into|in|to)\s+(?:the\s+)?"
    r"(?P<target>[a-z]+)\s+container$"
)


def _named_colors(words: str) -> list[str]:
    # Accept 'red and blue cubes' as well as 'red cube and blue cube'.
    words = re.sub(r"\b(?:the|cubes?)\b", "", words).strip()
    words = re.sub(r"\s+", " ", words)
    if not _COLOR_LIST.fullmatch(words):
        raise InstructionError(
            "Specify cube colours (red, blue, green, yellow), all cubes, "
            "or remaining cubes. Each must have a clear destination."
        )
    return re.findall(r"\b(?:red|blue|green|yellow)\b", words)


def _expand_objects(phrase: str, seen: set[str]) -> list[str]:
    phrase = re.sub(r"^(?:the\s+)?", "", phrase.strip())
    remaining = set(COLORS) - seen

    # Same-run references: never refer to the previous GUI run.
    match = re.fullmatch(
        r"(?:(?:all\s+(?:(?:four|4|the)\s+)?)|(?:every\s+))?"
        r"(?:the\s+)?(?:remaining|other|rest\s+of\s+the)\s+cubes?",
        phrase,
    )
    if match or phrase in {"the rest", "rest", "remaining", "the remaining"}:
        selected = [color for color in COLORS if color in remaining]
    elif (match := re.fullmatch(
        r"(?:all(?:\s+(?:four|4|the))?|every)\s+cubes?"
        r"(?:\s+(?:except(?:\s+for)?|but)\s+(.+))?", phrase
    )):
        excluded = set(_named_colors(match.group(1))) if match.group(1) else set()
        selected = [color for color in COLORS if color not in excluded]
    else:
        if phrase.startswith("both "):
            selected = _named_colors(phrase[5:])
            if len(selected) != 2:
                raise InstructionError("'Both' must name exactly two distinct cubes.")
        else:
            selected = _named_colors(phrase)

    if not selected:
        raise InstructionError("No cubes remain for this part of the instruction.")
    if len(selected) != len(set(selected)) or seen.intersection(selected):
        raise InstructionError("Each cube may be moved only once per run.")
    return selected


def parse_batch_instruction(text: str) -> BatchTaskSpec:
    """Expand supported groups in order and reject ambiguous or invalid commands."""
    if not isinstance(text, str) or not text.strip():
        raise InstructionError("Instruction must be a non-empty string.")
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    normalized = re.sub(r"^please\s+", "", normalized)
    normalized = normalized.rstrip(" .!?")
    parts = [part.strip(" ,.!?") for part in _CLAUSE_BOUNDARY.split(normalized)]
    if not parts or any(not part for part in parts):
        raise InstructionError("An instruction part was empty; specify each move.")

    tasks = []
    seen = set()
    for index, part in enumerate(parts):
        part = re.sub(r"^please\s+", "", part)
        # Preserve old single-object grammar.
        try:
            task = parse_instruction(part)
        except InstructionError:
            task = None
        if task is not None:
            color = task.object.color
            if color in seen:
                raise InstructionError("Each cube may be moved only once per run.")
            tasks.append(task)
            seen.add(color)
            continue

        match = _PICK_CLAUSE.fullmatch(part) or _CLAUSE.fullmatch(part)
        if not match:
            if "respectively" in part or "respective" in part:
                raise InstructionError(
                    "There are only red and blue containers. Specify the "
                    "destination for every cube or group explicitly."
                )
            raise UnsupportedWording(
                "Unsupported wording. Example: 'Put the red and green cubes in "
                "the blue container, and the remaining cubes in the red container.'"
            )
        # In the first clause an explicit action is required. Later clauses
        # may inherit the preceding 'put' action.
        if index == 0 and not re.match(
            r"^(?:move|put|place|drop|deposit|transfer|pick|grab|take)\b", part
        ):
            raise UnsupportedWording("Start the instruction with a pick-and-place action.")
        dest = match.group("target")
        if dest not in CONTAINER_COLORS:
            raise InstructionError(
                f"Unsupported destination '{dest}'. Only red and blue containers exist."
            )
        colors = _expand_objects(match.group("objects"), seen)
        for color in colors:
            tasks.append(TaskSpec("pick_and_place", ObjectSpec(color),
                                  DestinationSpec(dest), text.strip()))
            seen.add(color)

    if not 1 <= len(tasks) <= len(COLORS):
        raise InstructionError("Expected 1–4 distinct cube moves.")
    return BatchTaskSpec(tasks=tuple(tasks), source_text=text.strip())
