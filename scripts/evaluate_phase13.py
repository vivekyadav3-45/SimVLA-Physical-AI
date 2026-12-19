"""Benchmark spatial selection AND real PyBullet pick-and-place."""

import argparse
import json
import math
from pathlib import Path

from simvla.language.spatial_parser import parse_spatial_instruction
from simvla.scene_layout import MAX_SEED


DEFAULT_COMMANDS = [
    "Move the nearest cube into the red container.",
    "Move the farthest cube into the blue container.",
    "Move the leftmost cube into the red container.",
    "Move the rightmost cube into the blue container.",
    "Move the two nearest cubes into the blue container and the remaining cubes into the red container.",
    "Move the cube closest to the red container into the blue container.",
]


def check_selection(query, decision, actual_cube_positions, reference_xy):
    """Independent simulated oracle, used only for scoring after selection.

    Camera XYZ estimates have finite accuracy. Allow a 10 mm true-distance
    margin at the cutoff while still detecting wrong rankings.
    """
    scores = {}
    for color, position in actual_cube_positions.items():
        x, y = position[:2]
        if query.relation == "leftmost":
            score = x
        elif query.relation == "rightmost":
            score = -x
        else:
            distance = math.hypot(x-reference_xy[0], y-reference_xy[1])
            score = distance if query.relation == "nearest" else -distance
        scores[color] = score
    # Independently validate destinations and every remaining-cube action.
    selected = list(decision.selected_colors)
    if len(set(selected)) != query.count or not set(selected) <= scores.keys():
        return False
    planned = [(step.object_color, step.destination_color) for step in decision.plan.steps]
    expected = {(color, query.destination) for color in selected}
    if query.remaining_destination:
        expected.update(
            (color, query.remaining_destination) for color in scores if color not in selected
        )
    if len(planned) != len(expected) or set(planned) != expected:
        return False
    rest = [score for color, score in scores.items() if color not in selected]
    return not rest or max(scores[color] for color in selected) <= min(rest) + 0.01


def summarize(rows):
    total = sum(row["total_steps"] for row in rows)
    completed = sum(row["completed_steps"] for row in rows)
    n = len(rows)
    return {
        "runs": n,
        "correct_selections": sum(bool(row["selection_success"]) for row in rows),
        "successful_runs": sum(bool(row["success"]) for row in rows),
        "completed_moves": completed,
        "total_requested_moves": total,
        "selection_success_rate": sum(bool(row["selection_success"]) for row in rows) / n if n else 0.0,
        "run_success_rate": sum(bool(row["success"]) for row in rows) / n if n else 0.0,
        "move_success_rate": completed / total if total else 0.0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=[12, 42, 99])
    parser.add_argument("--instruction", action="append",
                        help="Optional spatial instruction (repeat for multiple tests).")
    parser.add_argument("--output", type=Path, default=Path("reports/phase13_benchmark.json"))
    args = parser.parse_args()
    if any(not 0 <= seed <= MAX_SEED for seed in args.seeds):
        parser.error(f"Seeds must be between 0 and {MAX_SEED}")
    queries = [parse_spatial_instruction(text) for text in (args.instruction or DEFAULT_COMMANDS)]

    from simvla.config import SimConfig
    from simvla.sim import SimulationEnvironment
    from simvla.perception import ColorObjectDetector, VisionGuidedController
    from simvla.planning.spatial_planner import resolve_spatial_query
    from simvla.execution.phase9_executor import execute_phase9_plan
    from simvla.language.parser import COLORS

    rows = []
    with SimulationEnvironment(SimConfig(gui=False)) as env:
        for seed in args.seeds:
            for query in queries:
                print(f"Seed {seed}: {query.instruction}", flush=True)
                row = {"seed": seed, "instruction": query.instruction,
                       "selection_success": False, "success": False,
                       "completed_steps": 0, "total_steps": query.requested_moves}
                try:
                    env.reset(randomize_cubes=True, seed=seed)
                    # Ground from camera first; true cube positions are read
                    # only for independent testing, never passed to the planner.
                    decision = resolve_spatial_query(query, env, ColorObjectDetector())
                    row["spatial_grounding"] = decision.to_dict()
                    actual = {color: list(env.get_position(f"{color}_cube")) for color in COLORS}
                    reference = env.arm.base_position[:2] if query.reference == "robot" else (
                        env.get_position(query.reference)[:2] if query.reference.endswith("_container")
                        else None
                    )
                    row["oracle_cube_positions_xyz_m"] = actual
                    row["selection_success"] = check_selection(query, decision, actual, reference)
                    if row["selection_success"]:
                        controller = VisionGuidedController(env)
                        report = execute_phase9_plan(decision.plan, env, controller)
                        row.update(report.to_dict())
                    else:
                        row["error"] = "Independent spatial selection check failed; no motion attempted."
                except Exception as exc:
                    row["error"] = str(exc)
                print("  Selection:", "PASS" if row["selection_success"] else "FAIL",
                      f"| moves: {row['completed_steps']}/{row['total_steps']}",
                      "| PASS" if row["success"] else "| FAIL", flush=True)
                rows.append(row)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps({
                    "phase": 13, "summary": summarize(rows), "runs": rows,
                    "oracle_cutoff_tolerance_m": 0.01,
                }, indent=2), encoding="utf-8")
    print(json.dumps(summarize(rows), indent=2))
    print(f"Saved report: {args.output}")
    return 0 if all(row["success"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
