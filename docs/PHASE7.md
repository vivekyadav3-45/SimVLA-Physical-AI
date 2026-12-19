# SimVLA Phase 7 — Independent Scene-State Verification

## Goal
Phase 7 adds a second verification layer after each Phase 4 pick-and-place operation.
The controller's success flag is no longer sufficient by itself: the cube's final simulated
position is checked against the intended container region before the batch executor proceeds.

## New behavior
- Reuses Phase 6 natural-language batch parser and ordered planner.
- Executes each task through a Phase 7 verified adapter.
- Waits for the simulation to settle after a reported success.
- Reads the cube and destination positions from the simulator.
- Checks horizontal containment tolerance and a configured cube-height range.
- Converts a false-positive controller success into a failed task report.
- Phase 6 stop-on-first-failure behavior therefore also stops after a failed Phase 7 verification.

## Run
```powershell
python -m pytest -v
python scripts/run_phase7.py --dry-run "Move the red cube to the blue container, then move the green cube to the red container."
python scripts/run_phase7.py --gui "Move the red cube to the blue container, then move the green cube to the red container."
```

## Limits
This is simulator-state verification, not physical-robot sensing. The configured XY/Z bounds are
specific to the current tabletop container geometry. Inspect the final GUI scene and report before
claiming a live run is successful.
