"""Phase 3 demo: command the Panda to pick the red cube and place it in the blue bin."""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simvla.config import SimConfig
from simvla.manipulation import ManipulationController
from simvla.sim import SimulationEnvironment


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui", action="store_true", help="show the PyBullet 3D window")
    parser.add_argument("--object", default="red_cube", help="cube body name, e.g. red_cube")
    parser.add_argument("--container", default="blue_container", help="container body name")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    base = SimConfig.from_env()
    cfg = SimConfig(gui=args.gui or base.gui, time_step=base.time_step,
                    settle_steps=base.settle_steps,
                    camera_width=base.camera_width, camera_height=base.camera_height)

    with SimulationEnvironment(cfg) as env:
        controller = ManipulationController(env)
        print("Initial robot status:", env.arm.status())
        result = controller.pick_and_place(args.object, args.container)
        print("PHASE 3 RESULT:", result)
        print("Final robot status:", env.arm.status())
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
