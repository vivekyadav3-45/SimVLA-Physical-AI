"""Central configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class SimConfig:
    gui: bool = False
    time_step: float = 1.0 / 240.0
    settle_steps: int = 240
    camera_width: int = 640
    camera_height: int = 480

    @classmethod
    def from_env(cls) -> "SimConfig":
        env = os.environ
        return cls(
            gui=env.get("SIMVLA_GUI", "0") == "1",
            time_step=float(env.get("SIMVLA_TIME_STEP", 1.0 / 240.0)),
            settle_steps=int(env.get("SIMVLA_SETTLE_STEPS", 240)),
            camera_width=int(env.get("SIMVLA_CAMERA_WIDTH", 640)),
            camera_height=int(env.get("SIMVLA_CAMERA_HEIGHT", 480)),
        )
