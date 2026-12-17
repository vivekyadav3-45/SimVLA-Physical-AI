# SimVLA Phase 6 — Multi-Step Autonomous Task Planning

## Goal
Accept a sequence of supported pick-and-place instructions, convert it into an ordered task queue,
pre-check all requested scene entities, execute each task through the Phase 5/Phase 4 adapter, and
stop safely at the first reported failure.

## Example
```text
Move the red cube to the blue container, then move the green cube to the red container.
```

## Run in PowerShell
```powershell
python -m pytest -v
python scripts/run_phase6.py --dry-run "Move the red cube to the blue container, then move the green cube to the red container."
python scripts/run_phase6.py --gui "Move the red cube to the blue container, then move the green cube to the red container."
```

## Behavior and limits
- Supported task phrases use the existing Phase 5 single-task grammar.
- Separate tasks with `then`, `and then`, or semicolons.
- All requested object/container names are checked before motion begins.
- Tasks execute sequentially; the executor stops after the first controller-reported failure.
- This is sequential planning, not yet dynamic rearrangement, collision-aware global scheduling,
  or recovery planning.
- The GUI run must be observed locally before claiming end-to-end success.
