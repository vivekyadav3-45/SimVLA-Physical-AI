from dataclasses import dataclass
from typing import Literal

Color = Literal["red", "blue", "green", "yellow"]
ContainerColor = Literal["red", "blue"]


@dataclass(frozen=True)
class ObjectSpec:
    color: Color
    kind: Literal["cube"] = "cube"


@dataclass(frozen=True)
class DestinationSpec:
    color: ContainerColor
    kind: Literal["container"] = "container"


@dataclass(frozen=True)
class TaskSpec:
    action: Literal["pick_and_place"]
    object: ObjectSpec
    destination: DestinationSpec
    source_text: str
