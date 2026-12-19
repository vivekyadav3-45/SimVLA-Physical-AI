"""Phase 13 grammar, ranking, fail-closed and independent oracle tests."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scripts.evaluate_phase13 import check_selection, summarize
from simvla.language.llm_planner import plan_instruction
from simvla.language.parser import COLORS, InstructionError
from simvla.language.spatial_parser import is_spatial_instruction, parse_spatial_instruction
from simvla.planning.spatial_planner import resolve_spatial_query
from simvla.visibility_recovery import VisibilitySearch


class FakeEnv:
    def __init__(self):
        self.arm = SimpleNamespace(base_position=(0, 0, 0))
        self.bodies = {f"{c}_cube": i+1 for i,c in enumerate(COLORS)}
        self.bodies.update(red_container=10, blue_container=11)

    def get_position(self, name):
        if name == "red_container":
            return (0.65, 0.25, 0)
        if name == "blue_container":
            return (0.65, -0.25, 0)
        raise AssertionError("The spatial planner must not use ground-truth cube positions.")


POSITIONS = {
    "red": (0.34, 0.18, 0.02),
    "blue": (0.36, -0.20, 0.02),
    "green": (0.51, 0.08, 0.02),
    "yellow": (0.49, -0.08, 0.02),
}


def resolve(instruction, positions=None, missing=()):
    positions = positions or POSITIONS

    def search(env, detector, color, body_id):
        detected = None if color in missing else SimpleNamespace(
            color=color, body_id=body_id, center_position=positions[color]
        )
        return VisibilitySearch(detected, "primary" if detected else None,
                                "original_color_detector" if detected else None, ("primary",))
    with patch("simvla.planning.spatial_planner.search_visible_cube", side_effect=search):
        return resolve_spatial_query(parse_spatial_instruction(instruction), FakeEnv(), object())


class SpatialTests(unittest.TestCase):
    def test_pick_nearest(self):
        self.assertEqual(resolve(
            "Pick the nearest cube and place it in the red container."
        ).selected_colors, ("red",))

    def test_farthest(self):
        self.assertEqual(resolve("Move the farthest cube into the blue container.").selected_colors, ("green",))

    def test_leftmost_rightmost(self):
        self.assertEqual(resolve("Put the leftmost cube in the red container.").selected_colors, ("red",))
        self.assertEqual(resolve("Move the right-most cube to the blue container.").selected_colors, ("green",))

    def test_two_nearest(self):
        decision = resolve("Move the two nearest cubes into the blue container.")
        self.assertEqual(decision.selected_colors, ("red", "blue"))
        self.assertEqual(decision.plan.steps[1].depends_on, ("task_1",))

    def test_remaining_group(self):
        decision = resolve("Put the two nearest cubes in the red container and the remaining cubes in the blue container.")
        self.assertEqual([(s.object_color, s.destination_color) for s in decision.plan.steps],
                         [("red", "red"), ("blue", "red"), ("yellow", "blue"), ("green", "blue")])
        self.assertEqual(decision.query.requested_moves, 4)

    def test_closest_to_red_container(self):
        decision = resolve("Pick the cube closest to the red container and place it in the blue container.")
        self.assertEqual(decision.selected_colors, ("green",))
        self.assertEqual(decision.reference_xy_m, (0.65, 0.25))

    def test_farthest_from_robot_alias(self):
        query = parse_spatial_instruction("Move the furthest cube from the robot base to the blue container.")
        self.assertEqual((query.relation, query.reference), ("farthest", "robot"))

    def test_randomized_selection_changes(self):
        positions = dict(POSITIONS)
        positions["red"], positions["green"] = positions["green"], positions["red"]
        self.assertEqual(resolve("Move the nearest cube to the red container.", positions).selected_colors, ("green",))

    def test_missing_cube_fails_closed(self):
        with self.assertRaisesRegex(InstructionError, "yellow"):
            resolve("Move the nearest cube to the red container.", missing=("yellow",))

    def test_tie_rule_is_explicit_and_deterministic(self):
        positions = dict(POSITIONS)
        positions["blue"] = (0.34, -0.18, 0.02)
        result = resolve("Move the nearest cube to the red container.", positions)
        self.assertEqual(result.selected_colors, ("red",))
        self.assertTrue(result.tie_at_cutoff)

    def test_invalid_instruction_rejected(self):
        for text in ("Pick the nearest cube.", "Move the nearest cube to the green container.",
                     "Move the five nearest cubes into the red container.",
                     "Move the nearest cubes into the blue container.",
                     "Move the cube on the left into the red container.",
                     "Put the four nearest cubes in the red container and the remaining cubes in the blue container."):
            with self.subTest(text=text), self.assertRaises(InstructionError):
                parse_spatial_instruction(text)

    def test_llm_cannot_guess_spatial_target(self):
        self.assertTrue(is_spatial_instruction("Move the nearest cube into the blue container."))
        self.assertFalse(is_spatial_instruction("Put all four cubes in the red container."))
        with patch("simvla.language.llm_planner.urlopen", side_effect=AssertionError("Do not call LLM")):
            with self.assertRaises(InstructionError):
                plan_instruction("Move the nearest cube into the blue container.")

    def test_nonfinite_observation_fails(self):
        positions = dict(POSITIONS)
        positions["red"] = (float("nan"), 0.2, 0.02)
        with self.assertRaises(InstructionError):
            resolve("Move the nearest cube to the red container.", positions)

    def test_plan_and_metadata_are_json_serializable(self):
        decision = resolve("Put the two nearest cubes into the red container.")
        data = json.loads(json.dumps(decision.to_dict()))
        self.assertEqual(data["selected_colors"], ["red", "blue"])
        self.assertEqual(len(data["ranking"]), 4)
        self.assertEqual(decision.plan.source_text, decision.query.instruction)

    def test_oracle_detects_wrong_selection(self):
        decision = resolve("Move the nearest cube into the red container.")
        self.assertTrue(check_selection(decision.query, decision, POSITIONS, (0,0)))
        modified = dict(POSITIONS)
        modified["red"] = (0.90, 0.90, 0.02)
        self.assertFalse(check_selection(decision.query, decision, modified, (0,0)))

    def test_oracle_validates_remaining_group(self):
        decision = resolve("Put the two nearest cubes in the red container and the remaining cubes in the blue container.")
        self.assertTrue(check_selection(decision.query, decision, POSITIONS, (0,0)))

    def test_benchmark_summary(self):
        row = {"selection_success": True, "success": True, "completed_steps": 1, "total_steps": 1}
        bad = {"selection_success": False, "success": False, "completed_steps": 0, "total_steps": 2}
        s = summarize([row, bad])
        self.assertEqual(s["correct_selections"], 1)
        self.assertAlmostEqual(s["move_success_rate"], 1/3)


if __name__ == "__main__":
    unittest.main()
