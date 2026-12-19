"""Phase 12: reproducible, collision-conscious starting layouts.

Only spawn positions are randomized. The perception/controller still has to
detect each cube from camera pixels and depth after the world is built.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import math
import random
import secrets


CUBE_SPAWNS: dict[str, tuple[float, float]] = {
    "red": (0.35, 0.20),
    "blue": (0.35, -0.20),
    "green": (0.50, 0.08),
    "yellow": (0.50, -0.08),
}
CONTAINER_SPAWNS: dict[str, tuple[float, float]] = {
    "red": (0.65, 0.25),
    "blue": (0.65, -0.25),
}
# Start with a conservative workspace: four known-reachable anchor regions.
# Randomize which colour occupies each region and jitter both axes by 2 cm.
JITTER_METRES = 0.02
MIN_CUBE_SPACING = 0.11
CONTAINER_CLEARANCE = 0.12
MAX_SEED = (1 << 32) - 1


@dataclass(frozen=True)
class SceneLayout:
    randomized: bool
    seed: int | None
    cube_positions: dict[str, tuple[float, float]]

    def to_dict(self) -> dict:
        return {
            "mode": "randomized" if self.randomized else "fixed",
            "seed": self.seed,
            "cube_spawns_xy_m": {
                color: list(position) for color, position in self.cube_positions.items()
            },
        }


def parse_seed(value: str) -> int | None:
    """An empty field means a new random seed; zero is a valid seed."""
    value = value.strip()
    if not value:
        return None
    try:
        seed = int(value)
    except ValueError as exc:
        raise ValueError(f"Seed must be a whole number from 0 to {MAX_SEED}.") from exc
    if not 0 <= seed <= MAX_SEED:
        raise ValueError(f"Seed must be between 0 and {MAX_SEED}.")
    return seed


def _clear_positions(positions: dict[str, tuple[float, float]]) -> bool:
    """Check geometric starting clearances (not a guarantee of motion success)."""
    if any(not (0.33 - 1e-9 <= x <= 0.52 + 1e-9 and -0.22 - 1e-9 <= y <= 0.22 + 1e-9)
           for x, y in positions.values()):
        return False
    if any(math.dist(a, b) < MIN_CUBE_SPACING
           for a, b in combinations(positions.values(), 2)):
        return False
    # Keep a cube centre outside the container's expanded square footprint.
    return all(
        abs(x - cx) >= CONTAINER_CLEARANCE or abs(y - cy) >= CONTAINER_CLEARANCE
        for x, y in positions.values()
        for cx, cy in CONTAINER_SPAWNS.values()
    )


def make_scene_layout(*, randomized: bool = False, seed: int | None = None) -> SceneLayout:
    if not randomized:
        return SceneLayout(False, None, dict(CUBE_SPAWNS))

    if seed is None:
        seed = secrets.randbits(32)
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise ValueError(f"Seed must be an integer between 0 and {MAX_SEED}.")
    rng = random.Random(seed)
    colors = list(CUBE_SPAWNS)
    anchors = list(CUBE_SPAWNS.values())
    for _ in range(100):
        rng.shuffle(anchors)
        positions = {
            color: (
                round(x + rng.uniform(-JITTER_METRES, JITTER_METRES), 6),
                round(y + rng.uniform(-JITTER_METRES, JITTER_METRES), 6),
            )
            for color, (x, y) in zip(colors, anchors)
        }
        if _clear_positions(positions):
            return SceneLayout(True, seed, positions)
    raise RuntimeError("Could not sample a clear randomized scene.")
