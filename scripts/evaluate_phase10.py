"""Aggregate Phase 9 execution reports into Phase 10 evaluation metrics."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simvla.evaluation.phase10_evaluator import evaluate_reports, load_reports, write_summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", help="One or more Phase 9 JSON report paths.")
    parser.add_argument("--out", default="reports/phase10_evaluation.json",
                        help="Output JSON summary path.")
    args = parser.parse_args()
    try:
        summary = evaluate_reports(load_reports(args.reports))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output = write_summary(summary, args.out)
    print("PHASE 10 EVALUATION SUMMARY:")
    print(json.dumps(summary.to_dict(), indent=2))
    print(f"Summary saved: {output.resolve()}")
    if summary.total_runs == 0:
        return 2
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
