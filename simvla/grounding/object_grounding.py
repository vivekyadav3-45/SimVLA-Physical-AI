from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class Detection:
    color: str
    kind: str
    body_id: int
    position: tuple[float, float, float]


class GroundingError(LookupError):
    pass


def find_unique_detection(
    detections: Iterable[Detection], color: str, kind: str
) -> Detection:
    matches = [d for d in detections if d.color == color and d.kind == kind]
    if not matches:
        raise GroundingError(f"No {color} {kind} detected.")
    if len(matches) > 1:
        raise GroundingError(
            f"Ambiguous {color} {kind}: matching body IDs {[d.body_id for d in matches]}"
        )
    return matches[0]
