"""Run actual simulated grouped placements without Ollama or desktop windows."""
import json

from simvla.config import SimConfig
from simvla.execution.phase9_executor import execute_phase9_plan
from simvla.language.llm_planner import plan_instruction
from simvla.perception import VisionGuidedController
from simvla.sim import SimulationEnvironment


def main():
    instructions = [
        "Put all four cubes in the red container.",
        "Put all four cubes in the blue container.",
        "Put red and green cubes in the blue container and the remaining cubes in the red container.",
    ]
    success = True
    with SimulationEnvironment(SimConfig(gui=False)) as env:
        for instruction in instructions:
            print(f"\nTesting: {instruction}", flush=True)
            env.reset()
            plan = plan_instruction(instruction)
            report = execute_phase9_plan(plan, env, VisionGuidedController(env))
            print(json.dumps(report.to_dict(), indent=2), flush=True)
            success = success and report.success
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
