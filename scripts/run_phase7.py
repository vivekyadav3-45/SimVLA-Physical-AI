"""SimVLA Phase 7: scene-verified multi-task autonomous manipulation."""
from __future__ import annotations
import argparse
import json
import logging
import sys
import time
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simvla.config import SimConfig
from simvla.language.batch_parser import parse_batch_instruction
from simvla.language.parser import InstructionError
from simvla.planning.batch_planner import build_batch_plan
from simvla.perception import VisionGuidedController
from simvla.sim import SimulationEnvironment
from simvla.execution.verified_adapter import VerifiedPhase4Adapter
from simvla.execution.batch_executor import execute_batch

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instruction", help="Sequence tasks using 'then' or 'and then'.")
    parser.add_argument("--gui", action="store_true", help="Show the PyBullet GUI.")
    parser.add_argument("--dry-run", action="store_true", help="Parse and plan without starting PyBullet.")
    args = parser.parse_args()

    try:
        batch = parse_batch_instruction(args.instruction)
    except InstructionError as exc:
        parser.error(str(exc))

    plan = build_batch_plan(batch)
    print("PHASE 7 TASK QUEUE:")
    for i, task_plan in enumerate(plan.tasks, start=1):
        print(f"  {i}. {task_plan.task.object.color} cube -> {task_plan.task.destination.color} container")
    print("DETAILED PLAN:")
    print(json.dumps([
        {
            "task_number": i,
            "object": task.task.object.color + " cube",
            "destination": task.task.destination.color + " container",
            "actions": [asdict(a) for a in task.actions],
        }
        for i, task in enumerate(plan.tasks, start=1)
    ], indent=2))

    if args.dry_run:
        print("DRY RUN: no simulator started and no robot movement performed.")
        return 0

    logging.basicConfig(level=logging.INFO)
    base = SimConfig.from_env()
    cfg = SimConfig(
        gui=args.gui or base.gui,
        time_step=base.time_step,
        settle_steps=base.settle_steps,
        camera_width=base.camera_width,
        camera_height=base.camera_height,
    )

    with SimulationEnvironment(cfg) as env:
        controller = VisionGuidedController(env)
        adapter = VerifiedPhase4Adapter(env, controller)

        # Validate all requested entities exist before starting any motion.
        for task in batch.tasks:
            obj_name = f"{task.object.color}_cube"
            dst_name = f"{task.destination.color}_container"
            if obj_name not in env.bodies:
                print(f"PRECHECK FAILED: missing {obj_name}")
                return 2
            if dst_name not in env.bodies:
                print(f"PRECHECK FAILED: missing {dst_name}")
                return 2

        report = execute_batch(plan, adapter)
        print("PHASE 7 RESULT:", report)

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
