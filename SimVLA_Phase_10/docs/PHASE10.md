# SimVLA Phase 10 — Final Integration & Evaluation

Phase 10 is the final stage of the proposed 10-phase roadmap. It preserves the prior phase folders and adds a repeatable evaluation workflow on top of Phase 9.

## What is included
- A report aggregator for Phase 9 execution JSON files.
- Run success rate and step success rate.
- Counts of total, successful, and failed runs and completed/total steps.
- JSON output suitable for a portfolio report.
- Four unit tests for evaluation behavior and report validation.

## Workflow
1. Run the Phase 9 GUI task and save its report:
   ```powershell
   python scripts/run_phase9.py "Move the red cube to the blue container, then move the green cube to the red container." --gui --report-out reports/phase9_run_01.json
   ```
2. Run more trials, saving each report with a different filename (for example `phase9_run_02.json`).
3. Aggregate the reports:
   ```powershell
   python scripts/evaluate_phase10.py reports/phase9_run_01.json reports/phase9_run_02.json --out reports/phase10_evaluation.json
   ```

## Important interpretation
- A run is successful only when its Phase 9 report has `success: true`.
- Step success rate = sum(completed_steps) / sum(total_steps).
- Run success rate = successful_runs / total_runs.
- These are simulated PyBullet results, not physical robot performance.
- One successful run is a smoke test, not a statistically meaningful reliability estimate. Run multiple trials and report the sample size.
- Do not claim real-world safety, general language understanding, or hardware readiness from these metrics.

## Validation
```powershell
python -m pytest -v
```
Run the inherited test suite on the user's Windows environment. Then perform a Phase 9 GUI run and evaluate the generated JSON report. Phase 10's evaluator does not itself move the robot.
