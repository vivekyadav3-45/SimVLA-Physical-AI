"""Phase 1 demo: build the world, print object poses, save a camera frame."""
import argparse
import logging
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simvla.config import SimConfig
from simvla.sim import SimulationEnvironment


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gui", action="store_true", help="open PyBullet 3D window")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    base = SimConfig.from_env()
    cfg = SimConfig(gui=args.gui or base.gui, time_step=base.time_step,
                    settle_steps=base.settle_steps,
                    camera_width=base.camera_width, camera_height=base.camera_height)

    with SimulationEnvironment(cfg) as env:
        for name in env.bodies:
            if name not in ("floor", "table", "robot"):
                print(f"{name:18s} {tuple(round(v, 4) for v in env.get_position(name))}")
        frame = env.capture()
        out = Path("screenshots/phase1_camera.png")
        out.parent.mkdir(exist_ok=True)
        cv2.imwrite(str(out), cv2.cvtColor(frame.rgb, cv2.COLOR_RGB2BGR))
        print(f"Saved camera frame -> {out} ({frame.width}x{frame.height})")
        if cfg.gui:
            print("GUI open. Close the window or press Ctrl+C to exit.")
            try:
                while True:
                    env.step()
                    time.sleep(cfg.time_step)
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
