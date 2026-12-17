"""Phase 5: language-guided pick-and-place using the Phase 4 PyBullet controller."""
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
from simvla.language.parser import parse_instruction, InstructionError
from simvla.planning.task_planner import build_plan
from simvla.perception import VisionGuidedController
from simvla.sim import SimulationEnvironment
from simvla.execution.phase4_adapter import Phase4Adapter
from simvla.execution.task_executor import execute_plan

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instruction", help="e.g. 'Pick up the red cube and place it inside the blue container'")
    parser.add_argument("--gui", action="store_true", help="show the PyBullet GUI")
    parser.add_argument("--dry-run", action="store_true", help="parse and plan without starting PyBullet")
    args = parser.parse_args()

    try:
        task = parse_instruction(args.instruction)
    except InstructionError as exc:
        parser.error(str(exc))

    plan = build_plan(task)
    print("PARSED TASK:")
    print(json.dumps(asdict(task), indent=2))
    print("PLAN:")
    print(json.dumps([asdict(a) for a in plan.actions], indent=2))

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
        vision_controller = VisionGuidedController(env)
        detections = vision_controller.detect_objects()
        print("GROUNDING CANDIDATES:")
        for d in detections:
            kind = "cube" if d.body_id in {
                int(v) for k, v in env.bodies.items() if k.endswith("_cube")
            } else "container"
            print(f"  {d.color} {kind}: body_id={d.body_id}, xyz={tuple(round(x, 4) for x in d.center_position)}")

        adapter = Phase4Adapter(env, vision_controller)
        report = execute_plan(plan, adapter)
        print("PHASE 5 RESULT:", report)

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
