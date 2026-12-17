import re
from .parser import parse_instruction, InstructionError
from .batch_schemas import BatchTaskSpec

def parse_batch_instruction(text: str) -> BatchTaskSpec:
    """Parse a sequence of supported single-task commands separated by then/and then/semicolons."""
    if not isinstance(text, str) or not text.strip():
        raise InstructionError("Instruction must be a non-empty string.")

    normalized = text.strip()
    # Split only on explicit sequencing phrases or semicolons, not the 'and' inside
    # "pick up ... and place it ..." grammar.
    parts = re.split(r"\s*(?:;\s*|\bthen\b|\band\s+then\b)\s*", normalized, flags=re.IGNORECASE)
    parts = [p.strip(" .,!") for p in parts if p.strip(" .,!")]
    if not parts:
        raise InstructionError("No tasks found in instruction.")
    tasks = tuple(parse_instruction(part) for part in parts)
    return BatchTaskSpec(tasks=tasks, source_text=text.strip())
