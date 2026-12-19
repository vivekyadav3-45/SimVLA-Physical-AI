"""Dependency-free regression tests for Phase 12 spawn layouts."""

from itertools import combinations
import json
import math
import unittest
from unittest.mock import patch

from simvla.scene_layout import (
    CONTAINER_CLEARANCE, CONTAINER_SPAWNS, CUBE_SPAWNS,
    JITTER_METRES, MAX_SEED, MIN_CUBE_SPACING, make_scene_layout, parse_seed,
)


class Phase12LayoutTests(unittest.TestCase):
    def test_fixed_layout_is_unchanged(self):
        layout = make_scene_layout()
        self.assertFalse(layout.randomized)
        self.assertIsNone(layout.seed)
        self.assertEqual(layout.cube_positions, CUBE_SPAWNS)

    def test_fixed_layout_returns_independent_dict(self):
        layout = make_scene_layout()
        layout.cube_positions["red"] = (0, 0)
        self.assertEqual(make_scene_layout().cube_positions["red"], (0.35, 0.20))

    def test_seed_zero_valid_and_reproducible(self):
        self.assertEqual(make_scene_layout(randomized=True, seed=0),
                         make_scene_layout(randomized=True, seed=0))

    def test_reproducibility_for_multiple_seeds(self):
        for seed in (1, 12, 42, 999, MAX_SEED):
            with self.subTest(seed=seed):
                first = make_scene_layout(randomized=True, seed=seed)
                self.assertEqual(first, make_scene_layout(randomized=True, seed=seed))
                self.assertEqual(first.seed, seed)

    def test_seeds_generate_distinct_positions(self):
        layouts = {tuple(make_scene_layout(randomized=True, seed=s).cube_positions.values())
                   for s in range(100)}
        self.assertEqual(len(layouts), 100)

    def test_automatic_seed_is_reported(self):
        with patch("simvla.scene_layout.secrets.randbits", return_value=12345):
            automatic = make_scene_layout(randomized=True)
        self.assertEqual(automatic, make_scene_layout(randomized=True, seed=12345))

    def test_one_cube_per_anchor_and_clearances_1000_seeds(self):
        for seed in range(1000):
            layout = make_scene_layout(randomized=True, seed=seed)
            positions = layout.cube_positions
            self.assertEqual(set(positions), set(CUBE_SPAWNS))
            anchors = []
            for x, y in positions.values():
                in_region = [
                    anchor for anchor in CUBE_SPAWNS.values()
                    if abs(x-anchor[0]) <= JITTER_METRES + 1e-6
                    and abs(y-anchor[1]) <= JITTER_METRES + 1e-6
                ]
                self.assertEqual(len(in_region), 1)
                anchors.extend(in_region)
                for cx, cy in CONTAINER_SPAWNS.values():
                    self.assertTrue(
                        abs(x-cx) >= CONTAINER_CLEARANCE or abs(y-cy) >= CONTAINER_CLEARANCE
                    )
            self.assertEqual(len(set(anchors)), 4)
            for a, b in combinations(positions.values(), 2):
                self.assertGreaterEqual(math.dist(a, b), MIN_CUBE_SPACING)

    def test_color_assignments_shuffle(self):
        first = make_scene_layout(randomized=True, seed=42)
        self.assertTrue(any(math.dist(first.cube_positions[c], fixed) > 0.05
                            for c, fixed in CUBE_SPAWNS.items()))

    def test_seed_validation(self):
        for bad in (-1, MAX_SEED + 1, 1.5, True, "42"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    make_scene_layout(randomized=True, seed=bad)

    def test_parse_seed_field(self):
        self.assertIsNone(parse_seed(" "))
        self.assertEqual(parse_seed("0"), 0)
        self.assertEqual(parse_seed(" 42 "), 42)
        for bad in ("abc", "1.2", "-1", str(MAX_SEED+1)):
            with self.assertRaises(ValueError):
                parse_seed(bad)

    def test_serializable_metadata(self):
        layout = make_scene_layout(randomized=True, seed=42)
        data = json.loads(json.dumps(layout.to_dict()))
        self.assertEqual(data["mode"], "randomized")
        self.assertEqual(data["seed"], 42)
        self.assertEqual(data["cube_spawns_xy_m"]["red"], list(layout.cube_positions["red"]))


if __name__ == "__main__":
    unittest.main()
