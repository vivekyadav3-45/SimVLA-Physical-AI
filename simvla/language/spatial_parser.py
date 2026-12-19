"""Phase 13: bounded grammar for spatial pick-and-place instructions."""

from dataclasses import asdict, dataclass
import re

from .parser import CONTAINER_COLORS, InstructionError


_SPATIAL_TERMS = re.compile(
    r"\b(?:nearest|closest|farthest|furthest|leftmost|rightmost|left-most|right-most|"
    r"left|right|near|far|frontmost|backmost)\b", re.I
)
_RELATION = r"(?:inside\s+of|inside|into|in|to)"
_DESTINATION = rf"\s+{_RELATION}\s+(?:the\s+)?(?P<target>[a-z]+)\s+container"
_PICK = re.compile(
    rf"^(?:pick(?:\s+up)?|grab|take)\s+(?P<object>.+?)\s+"
    rf"(?:and\s+)?(?:put|place|drop|move)(?:\s+(?:it|them))?"
    rf"{_DESTINATION}$"
)
_MOVE = re.compile(
    rf"^(?:move|put|place|drop|transfer)\s+(?P<object>.+?){_DESTINATION}$"
)
_COUNT = r"(?:one|two|three|four|[1-4])"
_RANK = r"(?:nearest|closest|farthest|furthest|leftmost|rightmost)"
_REFERENCE = r"(?:the\s+)?(robot(?:\s+base)?|red\s+container|blue\s+container)"
_SELECTOR = re.compile(
    rf"^(?:(?:the)\s+)?(?:(?P<count>{_COUNT})\s+)?"
    rf"(?P<rank>{_RANK})\s+(?P<noun>cubes?)"
    rf"(?:\s+(?:to|from)\s+{_REFERENCE})?$"
)
_POST_SELECTOR = re.compile(
    rf"^(?:(?:the)\s+)?(?:(?P<count>{_COUNT})\s+)?"
    rf"(?P<noun>cubes?)\s+(?P<rank>{_RANK})"
    rf"(?:\s+(?:to|from)\s+{_REFERENCE})?$"
)
_REMAINING = re.compile(
    rf"^(?:and\s+)?(?:(?:move|put|place)\s+)?(?:the\s+)?"
    rf"(?:remaining|other)\s+cubes?{_DESTINATION}$"
)
_COUNT_VALUES = {"one": 1, "two": 2, "three": 3, "four": 4,
                 "1": 1, "2": 2, "3": 3, "4": 4}
_ALIASES = {"closest": "nearest", "furthest": "farthest"}


@dataclass(frozen=True)
class SpatialQuery:
    instruction: str
    relation: str
    count: int
    reference: str
    destination: str
    remaining_destination: str | None = None

    @property
    def requested_moves(self):
        return 4 if self.remaining_destination else self.count

    def to_dict(self):
        return asdict(self)


def is_spatial_instruction(text):
    return isinstance(text, str) and bool(_SPATIAL_TERMS.search(text))


def parse_spatial_instruction(text):
    if not isinstance(text, str) or not text.strip():
        raise InstructionError("Enter a spatial pick-and-place instruction.")
    normalized = re.sub(r"\s+", " ", text.strip().lower()).rstrip(" .!?")
    normalized = re.sub(r"^please\s+", "", normalized)
    normalized = normalized.replace("left-most", "leftmost").replace("right-most", "rightmost")

    # Optional second group is explicitly the unselected remaining cubes.
    # Do not split the 'and place it' in a pick-and-place phrase.
    parts = re.split(
        r"\s*(?:;\s*|,?\s+and\s+(?:then\s+)?|,?\s+then\s+)"
        r"(?=(?:(?:move|put|place)\s+)?(?:the\s+)?(?:remaining|other)\s+cubes?\b)",
        normalized,
    )
    if len(parts) > 2:
        raise InstructionError("Only one spatial selection plus an optional remaining group is supported.")
    match = _PICK.fullmatch(parts[0]) or _MOVE.fullmatch(parts[0])
    if not match:
        raise InstructionError(
            "Use a complete spatial pick-and-place command, such as "
            "'Pick the nearest cube and place it in the red container.'"
        )
    dst = match.group("target")
    if dst not in CONTAINER_COLORS:
        raise InstructionError("Only red and blue containers exist.")

    selector = match.group("object").strip()
    selected = _SELECTOR.fullmatch(selector) or _POST_SELECTOR.fullmatch(selector)
    if not selected:
        raise InstructionError(
            "Unsupported spatial selection. Use nearest, farthest, leftmost or rightmost "
            "with a cube count from one to four and an explicit destination."
        )
    # The reference is the only unnamed capture, always the final group.
    count_text = selected.group("count")
    count = _COUNT_VALUES[count_text] if count_text else 1
    noun = selected.group("noun")
    if (count == 1 and noun == "cubes") or (count > 1 and noun != "cubes"):
        raise InstructionError("Use 'cube' for one object or a count with 'cubes'.")
    relation = _ALIASES.get(selected.group("rank"), selected.group("rank"))
    ref = selected.groups()[-1]
    if relation in ("leftmost", "rightmost"):
        if ref:
            raise InstructionError("Leftmost/rightmost are relative to the primary overhead camera.")
        reference = "primary_camera"
    else:
        reference = "robot" if not ref or ref.startswith("robot") else ref.replace(" ", "_")
    rest = None
    if len(parts) == 2:
        remaining = _REMAINING.fullmatch(parts[1].strip())
        if remaining is None or remaining.group("target") not in CONTAINER_COLORS:
            raise InstructionError("Specify a red or blue container for the remaining cubes.")
        if count == 4:
            raise InstructionError("No cubes remain after selecting four cubes.")
        rest = remaining.group("target")
    return SpatialQuery(text.strip(), relation, count, reference, dst, rest)
