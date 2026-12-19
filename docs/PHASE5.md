# SimVLA Phase 5 — Language-Guided Manipulation

## What Phase 5 adds
- Deterministic natural-language instruction parsing.
- Typed task schema.
- Explicit task plan generation.
- Phase 4 adapter connected to the real `VisionGuidedController.pick_color_and_place()` API.
- GUI and dry-run command-line modes.
- Unit tests for parser, planner and adapter.

## Supported commands
- Pick up / grab / take a red, blue, green or yellow cube and place it in a red or blue container.
- Move / put / place a colored cube into a red or blue container.

Container colors are limited to red and blue because those are the containers defined by the current Phase 4 environment.

## Run
```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -v
python scripts/run_phase5.py --dry-run "Pick up the red cube and place it inside the blue container."
python scripts/run_phase5.py --gui "Pick up the red cube and place it inside the blue container."
```

## Safety and scope
The parser only accepts a small explicit grammar. It rejects unsupported or ambiguous commands.
The executor calls the Phase 4 vision-guided controller; it does not bypass perception or invent a
successful result. A successful CLI result is only the success flag reported by Phase 4.
GUI observation is still required to verify the physical-looking behavior visually.
