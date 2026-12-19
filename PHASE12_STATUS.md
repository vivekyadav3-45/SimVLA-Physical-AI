# Phase 12: Adaptive scene layout

The previous grouped-command and verified placement behavior is retained. Fixed layout is the default. Random scenes shuffle the four colors between the original four anchor regions and jitter both axes by up to 2 cm. Containers remain fixed. This is controlled variation, not unrestricted random sampling or a guarantee of reachable motion.

## GUI
1. Run python run_gui.py.
2. Select Randomize cube positions.
3. Click New random scene to choose and display a fresh seed; or type a seed (0–4294967295) and click Preview scene.
4. Enter an instruction and select Plan and execute. Confirm the plan.
5. The selected seed recreates the previewed starting scene. Clear the seed to generate a fresh one on each execution. Uncheck randomization for the original fixed scene.

Each run resets the scene; no persistent state is introduced. The controller still uses RGB/depth/segmentation to select the cube position, rather than spawn coordinates.

## Validation
- Dependency-free grouped instruction regressions: python -m unittest discover -s tests -p test_grouped_commands.py -v
- Layout tests: python -m unittest discover -s tests -p test_phase12_layout.py -v
- Actual physics evaluation: python -m scripts.evaluate_phase12 --seeds 12 42 99
- GUI reports: reports/phase12_latest.json and reports/llm_latest.json.
- Benchmark report: reports/phase12_benchmark.json.

The spawn layout and deterministic planner tests were executed during packaging. Actual randomized PyBullet runs must be verified locally. If a movement fails, record the seed and the first failed step instead of disabling collision or verification checks.
