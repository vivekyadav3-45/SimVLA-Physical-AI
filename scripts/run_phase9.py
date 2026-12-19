"""SimVLA Phase 9: fault-aware, checkpointed multi-task execution."""
from __future__ import annotations
import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simvla.language.parser import InstructionError
from simvla.planning.phase8_planner import build_phase8_plan, validate_phase8_plan

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instruction", help="A supported multi-step pick-and-place instruction.")
    parser.add_argument("--gui", action="store_true", help="Show the PyBullet GUI.")
    parser.add_argument("--dry-run", action="store_true", help="Validate the plan without starting PyBullet.")
    parser.add_argument("--report-out", help="Optional JSON path for the execution checkpoint report.")
    args = parser.parse_args()

    try:
        plan = build_phase8_plan(args.instruction)
        validate_phase8_plan(plan)
    except (InstructionError, ValueError) as exc:
        parser.error(str(exc))

    print("PHASE 9 FAULT-AWARE PLAN:")
    print(json.dumps(plan.to_dict(), indent=2))
    if args.dry_run:
        print("DRY RUN: plan validated; no simulator started and no robot movement performed.")
        return 0

    from simvla.config import SimConfig
    from simvla.sim import SimulationEnvironment
    from simvla.perception import VisionGuidedController
    from simvla.execution.phase9_executor import execute_phase9_plan

    logging.basicConfig(level=logging.INFO)
    base = SimConfig.from_env()
    cfg = SimConfig(gui=args.gui or base.gui, time_step=base.time_step,
                    settle_steps=base.settle_steps, camera_width=base.camera_width,
                    camera_height=base.camera_height)
    with SimulationEnvironment(cfg) as env:
        controller = VisionGuidedController(env)
        report = execute_phase9_plan(plan, env, controller)
        payload = report.to_dict()
        print("PHASE 9 EXECUTION REPORT:")
        print(json.dumps(payload, indent=2))
        if args.report_out:
            destination = Path(args.report_out)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(f"Execution report saved: {destination.resolve()}")
        if cfg.gui:
            print("GUI open. Close the window or press Ctrl+C to exit.")
            try:
                while True:
                    env.step()
                    time.sleep(cfg.time_step)
            except KeyboardInterrupt:
                pass
        return 0 if report.success else 2

if __name__ == "__main__":
    raise SystemExit(main())
