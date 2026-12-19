# Phase 13 — Spatial reasoning

## Supported GUI commands
- Pick the nearest cube and place it in the red container.
- Move the farthest cube from the robot into the blue container.
- Put the leftmost cube in the red container.
- Move the rightmost cube into the blue container.
- Move the two nearest cubes into the blue container.
- Move the cube closest to the red container into the blue container.
- Put the two nearest cubes in the red container and the remaining cubes in the blue container.

Every command needs an explicit red or blue destination. The bounded spatial grammar handles one ranking query of one to four cubes and optionally the remaining group. Other spatial requests are rejected rather than guessed by Ollama. Non-spatial color instructions continue to use the previous planning path.

Spatial selection is based on freshly observed RGB-D/segmentation cube centres; if any cube cannot be reliably located, the planner stops. Nearest/farthest use planar distances to the known robot base or static container centre. Left/right are relative to the primary overhead camera (world x), not the interactive PyBullet viewport. Scores within 5 mm are tied using the fixed colour order red, blue, green, yellow. The GUI resets to the chosen seed before camera grounding, then executes the same observed scene after confirmation, with no further reset. Each new run starts fresh.

The simulator's identity segmentation IDs are still used to distinguish objects. This is not a trained VLA model or general-purpose spatial language system.

The GUI report is reports/phase13_latest.json. It includes camera observations, spatial ranking, selected colours, plan, and execution result. Automated evaluation: python -m scripts.evaluate_phase13 --seeds 12 42 99. The benchmark uses true simulated cube locations only as an independent post-selection oracle and requires correct selection and verified placement for a successful run. It allows a 10 mm scoring tolerance at the selection cutoff. Results: reports/phase13_benchmark.json.

The parser and planner were tested with mocked camera observations. Actual physics and spatial grounding across real simulation seeds must be tested locally.
