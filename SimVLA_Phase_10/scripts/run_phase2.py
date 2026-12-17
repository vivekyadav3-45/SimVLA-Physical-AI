"""Phase 2 demo: load the arm, show status, move joints, cycle the gripper."""
import argparse
import logging
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simvla.config import SimConfig  # noqa: E402
from simvla.robot.arm import HOME_POSE  # noqa: E402
from simvla.sim import SimulationEnvironment  # noqa: E402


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
        arm = env.arm
        print("Home status:", arm.status())

        q = np.array(HOME_POSE)
        q[0] = 0.6
        arm.set_joint_targets(q)
        print("Swing joint 1 to 0.6 rad ->", "reached" if arm.wait_for_arm() else "TIMEOUT")
        print("  status:", arm.status())

        arm.close_gripper()
        print("Close gripper ->", "reached" if arm.wait_for_gripper() else "stalled/timeout",
              f"(width {arm.gripper_width():.4f} m)")
        arm.open_gripper()
        print("Open gripper  ->", "reached" if arm.wait_for_gripper() else "stalled/timeout",
              f"(width {arm.gripper_width():.4f} m)")

        arm.set_joint_targets(HOME_POSE)
        arm.wait_for_arm()
        print("Back home:", arm.status())

        frame = env.capture()
        out = Path("screenshots/phase2_camera.png")
        out.parent.mkdir(exist_ok=True)
        cv2.imwrite(str(out), cv2.cvtColor(frame.rgb, cv2.COLOR_RGB2BGR))
        print(f"Saved camera frame -> {out}")

        if cfg.gui:
            print("GUI open. Press Ctrl+C to exit.")
            try:
                while True:
                    env.step()
                    time.sleep(cfg.time_step)
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
