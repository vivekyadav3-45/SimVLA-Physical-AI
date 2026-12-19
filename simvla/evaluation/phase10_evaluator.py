"""Structured evaluation and run-to-run metrics for SimVLA Phase 10."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Iterable
import json
from pathlib import Path


@dataclass(frozen=True)
class EvaluationSummary:
    total_runs: int
    successful_runs: int
    failed_runs: int
    total_steps: int
    completed_steps: int
    step_success_rate: float
    run_success_rate: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_reports(reports: Iterable[dict[str, Any]]) -> EvaluationSummary:
    """Aggregate Phase 9 JSON reports; rates are fractions in [0, 1]."""
    rows = list(reports)
    successful = sum(bool(row.get("success")) for row in rows)
    total_steps = sum(int(row.get("total_steps", 0)) for row in rows)
    completed_steps = sum(int(row.get("completed_steps", 0)) for row in rows)
    failed = len(rows) - successful
    return EvaluationSummary(
        total_runs=len(rows),
        successful_runs=successful,
        failed_runs=failed,
        total_steps=total_steps,
        completed_steps=completed_steps,
        step_success_rate=(completed_steps / total_steps if total_steps else 0.0),
        run_success_rate=(successful / len(rows) if rows else 0.0),
    )


def load_reports(paths: Iterable[str | Path]) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    for path in paths:
        file_path = Path(path)
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or "success" not in payload:
            raise ValueError(f"Not a Phase 9 execution report: {file_path}")
        reports.append(payload)
    return reports


def write_summary(summary: EvaluationSummary, output_path: str | Path) -> Path:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(summary.to_dict(), indent=2), encoding="utf-8")
    return target
