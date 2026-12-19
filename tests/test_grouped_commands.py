"""No Ollama, GUI, or PyBullet needed for these regression tests."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from simvla.execution.phase9_executor import execute_phase9_plan
from simvla.language.llm_planner import decode_plan, plan_instruction
from simvla.language.parser import InstructionError
from simvla.planning.phase8_planner import build_phase8_plan
from simvla.planning.placement_layout import build_placement_offsets


def moves(plan):
    return [(step.object_color, step.destination_color) for step in plan.steps]


class GroupedCommandTests(unittest.TestCase):
    def checked_plan(self, instruction):
        with patch.dict(os.environ, {"SIMVLA_LLM": "1"}):
            with patch("simvla.language.llm_planner.urlopen",
                       side_effect=AssertionError("Should not need Ollama")):
                plan = plan_instruction(instruction)
        self.assertEqual(plan.source_text, instruction.strip())
        for i, step in enumerate(plan.steps):
            self.assertEqual(step.depends_on, (f"task_{i}",) if i else ())
        return plan

    def test_screenshot_command(self):
        plan = self.checked_plan(
            "Put the red, blue, green and yellow cubes in the red container."
        )
        self.assertEqual(moves(plan), [(c, "red") for c in
                                      ("red", "blue", "green", "yellow")])

    def test_all_four(self):
        for phrase in ("all cubes", "all four cubes", "all 4 cubes",
                       "every cube", "all the cubes"):
            with self.subTest(phrase=phrase):
                self.assertEqual(len(self.checked_plan(f"Put {phrase} in the red container.").steps), 4)

    def test_two_groups(self):
        plan = self.checked_plan(
            "Put the red and green cubes in the blue container, and "
            "the yellow and blue cubes in the red container."
        )
        self.assertEqual(moves(plan), [
            ("red", "blue"), ("green", "blue"), ("yellow", "red"), ("blue", "red")
        ])

    def test_remaining(self):
        plan = self.checked_plan(
            "Put the red and blue cubes in the red container and "
            "the remaining cubes in the blue container."
        )
        self.assertEqual(moves(plan), [
            ("red", "red"), ("blue", "red"), ("green", "blue"), ("yellow", "blue")
        ])

    def test_exclusion(self):
        self.assertEqual(moves(self.checked_plan("Move all cubes except red to the blue container.")),
                         [("blue", "blue"), ("green", "blue"), ("yellow", "blue")])

    def test_both(self):
        self.assertEqual(moves(self.checked_plan("Put both red and blue cubes in the blue container.")),
                         [("red", "blue"), ("blue", "blue")])

    def test_previous_explicit_commands(self):
        self.assertEqual(moves(self.checked_plan(
            "Move red cube to blue container; move green cube to red container."
        )), [("red", "blue"), ("green", "red")])
        self.assertEqual(moves(self.checked_plan(
            "Pick yellow cube and place it in the blue container."
        )), [("yellow", "blue")])
        self.assertEqual(moves(self.checked_plan(
            "Move red cube to blue container, then move green cube to red container."
        )), [("red", "blue"), ("green", "red")])

    def test_grouped_pick(self):
        self.assertEqual(moves(self.checked_plan(
            "Pick up the red and blue cubes and place them in the red container."
        )), [("red", "red"), ("blue", "red")])

    def test_bad_commands_fail_without_llm(self):
        errors = [
            "",
            "Put all four cubes in the yellow container.",
            "Put the purple cube in the red container.",
            "Put red and red cubes in the blue container.",
            "Put red cube in red container; put red cube in blue container.",
            "Put all cubes in their respective containers.",
            "Put all cubes in the red container and the remaining cubes in the blue container.",
        ]
        for command in errors:
            with self.subTest(command=command):
                with patch("simvla.language.llm_planner.urlopen",
                           side_effect=AssertionError("Must reject without guessing")):
                    with self.assertRaises(InstructionError):
                        plan_instruction(command)

    def test_model_schema(self):
        plan = decode_plan({"steps": [{"object": "red", "target": "blue"}]})
        self.assertEqual(moves(plan), [("red", "blue")])
        for obj, dst in [("all", "red"), ("red", "yellow"), (["red"], "blue")]:
            with self.subTest(obj=obj, dst=dst), self.assertRaises(InstructionError):
                decode_plan({"steps": [{"object": obj, "target": dst}]})

    def test_llm_fallback_source_text(self):
        from io import StringIO
        response = StringIO(json.dumps({"message": {"content": json.dumps({
            "steps": [{"object": "red", "target": "blue"}], "error": None
        })}}))
        with patch.dict(os.environ, {"SIMVLA_LLM": "1"}):
            with patch("simvla.language.llm_planner.urlopen", return_value=response):
                plan = plan_instruction("Could you relocate the crimson block?")
        self.assertEqual(plan.source_text, "Could you relocate the crimson block?")
        self.assertEqual(moves(plan), [("red", "blue")])

    def test_llm_can_be_disabled(self):
        with patch.dict(os.environ, {"SIMVLA_LLM": "0"}):
            with self.assertRaises(InstructionError):
                plan_instruction("Could you relocate the crimson block?")

    def test_crowded_container_slots(self):
        plan = self.checked_plan("Put all four cubes in the red container.")
        offsets = build_placement_offsets(plan)
        self.assertEqual(len(offsets), 4)
        self.assertEqual(len(set(offsets.values())), 4)
        self.assertTrue(all(abs(x) + 0.02 < 0.07 and abs(y) + 0.02 < 0.07
                            for x, y in offsets.values()))
        self.assertEqual(build_placement_offsets(self.checked_plan(
            "Put red and blue cubes in the red container and the remaining cubes in the blue container."
        )), {})


class FakeEnv:
    def __init__(self):
        self.positions = {"red_container": (0.4, 0.0, 0.0),
                          "blue_container": (0.4, 0.3, 0.0)}
        for i, color in enumerate(("red", "blue", "green", "yellow")):
            self.positions[f"{color}_cube"] = (0.0, 0.1 * i, 0.03)
        self.bodies = {name: i for i, name in enumerate(self.positions)}

    def get_position(self, name):
        return self.positions[name]

    def step(self, n):
        pass


class FakeAdapter:
    def __init__(self, env, controller):
        self.env = env

    def execute_pick_and_place(self, obj, dst):
        x, y, _ = self.env.positions[f"{dst}_container"]
        self.env.positions[f"{obj}_cube"] = (x, y, 0.03)
        return SimpleNamespace(success=True, message="mock placement")


class DisturbingAdapter(FakeAdapter):
    def execute_pick_and_place(self, obj, dst):
        result = super().execute_pick_and_place(obj, dst)
        if obj == "yellow":
            self.env.positions["red_cube"] = (0.0, 0.0, 0.03)
        return result


class FinalVerificationTests(unittest.TestCase):
    def test_all_four_mock_execution(self):
        plan = build_phase8_plan("Put all four cubes in the red container.")
        report = execute_phase9_plan(plan, FakeEnv(), None, adapter_factory=FakeAdapter)
        self.assertTrue(report.success)
        self.assertEqual(report.completed_steps, 4)

    def test_later_disturbance_fails_final_check(self):
        plan = build_phase8_plan("Put all four cubes in the red container.")
        report = execute_phase9_plan(
            plan, FakeEnv(), None, adapter_factory=DisturbingAdapter
        )
        self.assertFalse(report.success)
        self.assertEqual(report.completed_steps, 3)
        self.assertEqual(report.results[0].status, "final_verification_failed")


if __name__ == "__main__":
    unittest.main()
