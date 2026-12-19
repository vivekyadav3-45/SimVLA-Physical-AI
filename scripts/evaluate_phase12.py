"""Evaluate actual randomized PyBullet runs; no GUI or Ollama needed for defaults."""

import argparse
import json
from pathlib import Path

from simvla.scene_layout import MAX_SEED
from simvla.planning.phase8_planner import build_phase8_plan


def summarize(results):
    completed = sum(row["completed_steps"] for row in results)
    total = sum(row["total_steps"] for row in results)
    successes = sum(bool(row["success"]) for row in results)
    return {
        "runs": len(results),
        "successful_runs": successes,
        "completed_moves": completed,
        "total_requested_moves": total,
        "run_success_rate": successes / len(results) if results else 0.0,
        "move_success_rate": completed / total if total else 0.0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=[12, 42, 99])
    parser.add_argument("--instruction", default="Put all four cubes in the red container.")
    parser.add_argument("--output", type=Path, default=Path("reports/phase12_benchmark.json"))
    args = parser.parse_args()
    if any(not 0 <= seed <= MAX_SEED for seed in args.seeds):
        parser.error(f"Seeds must be between 0 and {MAX_SEED}")
    # Keep evaluation deterministic: do not call Ollama for the benchmark.
    plan = build_phase8_plan(args.instruction)
    from simvla.config import SimConfig
    from simvla.sim import SimulationEnvironment
    from simvla.perception import VisionGuidedController
    from simvla.execution.phase9_executor import execute_phase9_plan

    results = []
    with SimulationEnvironment(SimConfig(gui=False)) as env:
        for seed in args.seeds:
            print(f"Testing seed {seed}...", flush=True)
            try:
                env.reset(randomize_cubes=True, seed=seed)
                scene = env.scene_layout.to_dict()
                initial = {
                    name: list(env.get_position(name))
                    for name in env.bodies if name.endswith("_cube")
                }
                report = execute_phase9_plan(plan, env, VisionGuidedController(env))
                row = report.to_dict()
                row.update({"seed": seed, "scene_layout": scene, "initial_cube_positions_xyz_m": initial})
            except Exception as exc:
                row = {
                    "seed": seed, "success": False, "completed_steps": 0,
                    "total_steps": len(plan.steps), "error": str(exc),
                }
            print(f"Seed {seed}: {row['completed_steps']}/{row['total_steps']} moves verified"
                  f" ({'PASS' if row['success'] else 'FAIL'})", flush=True)
            results.append(row)
            payload = {
                "phase": 12, "instruction": args.instruction,
                "summary": summarize(results), "runs": results,
            }
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(summarize(results), indent=2))
    print(f"Saved report: {args.output}")
    return 0 if all(row["success"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
