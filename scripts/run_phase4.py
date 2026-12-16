"""Phase 4 demo: detect a cube with the camera, then pick and place it."""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simvla.config import SimConfig
from simvla.perception.autonomous import VisionGuidedController
from simvla.sim import SimulationEnvironment


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui", action="store_true", help="show the PyBullet 3D window")
    parser.add_argument("--color", choices=("red", "blue", "green", "yellow"), default="red")
    parser.add_argument("--container", choices=("red_container", "blue_container"),
                        default="blue_container")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    base = SimConfig.from_env()
    cfg = SimConfig(gui=args.gui or base.gui, time_step=base.time_step,
                    settle_steps=base.settle_steps,
                    camera_width=base.camera_width, camera_height=base.camera_height)

    with SimulationEnvironment(cfg) as env:
        controller = VisionGuidedController(env)
        detections = controller.detect_objects()
        print("CAMERA DETECTIONS:")
        for item in detections:
            print(f"  {item.color:6s} pixel={item.pixel} "
                  f"3D={tuple(round(v, 4) for v in item.center_position)} "
                  f"body_id={item.body_id}")
        result = controller.pick_color_and_place(args.color, args.container)
        print("PHASE 4 RESULT:", result)
        if cfg.gui:
            print("GUI open. Close the window or press Ctrl+C in this terminal to exit.")
            try:
                while True:
                    env.step()
                    time.sleep(cfg.time_step)
            except KeyboardInterrupt:
                pass
        if not result.success:
            raise SystemExit(2)


if __name__ == "__main__":
    main()
