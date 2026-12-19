from dataclasses import dataclass
from .schemas import TaskSpec


@dataclass(frozen=True)
class BatchTaskSpec:
    tasks: tuple[TaskSpec, ...]
    source_text: str
