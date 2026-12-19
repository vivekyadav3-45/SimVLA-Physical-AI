"""Bounded recovery policy. Only explicitly classified pre-grasp failures retry."""
from dataclasses import dataclass, replace

RETRYABLE = frozenset({"vision_missing", "grasp_missed"})
MAX_ALLOWED_RETRIES = 1


@dataclass(frozen=True)
class RecoveryPreparation:
    success: bool
    message: str
    motion: object | None = None


def run_recovery(attempt, prepare, *, max_retries, record):
    """Attempt once; retry only after positive, collision-checked preparation.

    The caller supplies a fresh perception/manipulation attempt. Unexpected
    exceptions propagate instead of triggering an uncontrolled retry.
    """
    if type(max_retries) is not int or not 0 <= max_retries <= MAX_ALLOWED_RETRIES:
        raise ValueError("max_retries must be 0 or 1")
    for index in range(max_retries + 1):
        if index:
            record("retry_started", index + 1, None, "Fresh camera observation and grasp.")
        outcome = attempt(index)
        if outcome.success:
            if index:
                record("retry_succeeded", index + 1, None, outcome.message)
            return outcome
        code = outcome.failure_code
        record("attempt_failed", index + 1, code, outcome.message)
        if code not in RETRYABLE or index >= max_retries:
            record("safe_stop", index + 1, code, "No further automatic retry permitted.")
            return outcome
        record("prepare_started", index + 1, code, "Preparing safe observation/withdrawal.")
        prep = prepare(code)
        record("prepare_succeeded" if prep.success else "prepare_failed",
               index + 1, code, prep.message)
        if not prep.success:
            record("safe_stop", index + 1, "recovery_preparation_failed", "Recovery preparation failed; no further motion.")
            return replace(
                outcome, message=f"{outcome.message}; recovery preparation failed: {prep.message}",
                motion=prep.motion, failure_code="recovery_preparation_failed",
            )
    raise AssertionError("Recovery loop exhausted unexpectedly.")
