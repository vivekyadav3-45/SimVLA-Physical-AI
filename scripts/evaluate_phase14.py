"""Run real simulated recovery trials with normal and explicitly injected faults."""
import argparse
import json
from pathlib import Path

from simvla.scene_layout import MAX_SEED
from simvla.planning.phase8_planner import build_phase8_plan

DEFAULT_INSTRUCTION = "Move the red cube into the blue container."


def score_scenario(row, injected, recovery_enabled):
    events = row.get("recovery_events", [])
    names = [e["event"] for e in events]
    if not injected:
        return bool(row["success"]) and "injected_missed_grasp" not in names
    if "injected_missed_grasp" not in names:
        return False
    if recovery_enabled:
        return bool(row["success"]) and "retry_succeeded" in names and names.count("retry_started") >= 1
    return (not row["success"] and "retry_started" not in names
            and "safe_stop" in names and
            any(r.get("failure_code") == "grasp_missed" for r in row.get("results", [])))


def summarize(rows):
    return {
        "runs": len(rows),
        "passed_scenarios": sum(r["scenario_pass"] for r in rows),
        "successful_executions": sum(r["success"] for r in rows),
        "injected_recovery_trials": sum(r["injected_missed_grasp"] and r["recovery_enabled"] for r in rows),
        "successful_injected_recovery_trials": sum(r["injected_missed_grasp"] and r["recovery_enabled"] and r["scenario_pass"] for r in rows),
        "scenario_pass_rate": sum(r["scenario_pass"] for r in rows) / len(rows) if rows else 0.0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, default=[12, 42, 99])
    parser.add_argument("--instruction", default=DEFAULT_INSTRUCTION)
    parser.add_argument("--output", type=Path, default=Path("reports/phase14_benchmark.json"))
    args = parser.parse_args()
    if any(not 0 <= seed <= MAX_SEED for seed in args.seeds):
        parser.error(f"Seeds must be between 0 and {MAX_SEED}")
    plan = build_phase8_plan(args.instruction)
    from simvla.config import SimConfig
    from simvla.sim import SimulationEnvironment
    from simvla.perception import VisionGuidedController
    from simvla.execution.phase9_executor import execute_phase9_plan

    rows = []
    with SimulationEnvironment(SimConfig(gui=False)) as env:
        for seed in args.seeds:
            for label, injected, enabled in (
                ("normal", False, True),
                ("missed_grasp_recovery", True, True),
                ("missed_grasp_no_retry", True, False),
            ):
                print(f"Seed {seed} | {label}...", flush=True)
                row = {"seed": seed, "scenario": label,
                       "injected_missed_grasp": injected, "recovery_enabled": enabled,
                       "success": False, "completed_steps": 0, "total_steps": len(plan.steps)}
                try:
                    env.reset(randomize_cubes=True, seed=seed)
                    row["scene_layout"] = env.scene_layout.to_dict()
                    controller = VisionGuidedController(
                        env, max_retries=int(enabled), simulate_missed_grasp=injected)
                    row.update(execute_phase9_plan(plan, env, controller).to_dict())
                except Exception as exc:
                    row["error"] = f"{type(exc).__name__}: {exc}"
                row["scenario_pass"] = score_scenario(row, injected, enabled)
                rows.append(row)
                print(f"  {'PASS' if row['scenario_pass'] else 'FAIL'} | "
                      f"verified moves {row['completed_steps']}/{row['total_steps']}", flush=True)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps({
                    "phase": 14, "instruction": args.instruction,
                    "fault_model": "Simulator deliberately skips the first gripper closure once.",
                    "summary": summarize(rows), "runs": rows,
                }, indent=2), encoding="utf-8")
    print(json.dumps(summarize(rows), indent=2))
    print(f"Saved report: {args.output}")
    return 0 if all(row["scenario_pass"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
