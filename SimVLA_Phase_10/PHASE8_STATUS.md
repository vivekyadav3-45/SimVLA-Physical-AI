# SimVLA Phase 8 — Dependency-Aware Task Intelligence

Phase 8 builds on the Phase 7 scene-verified multi-task manipulation system.

## Added
- Dependency-aware task graph with explicit ordered prerequisites.
- Pre-execution plan validation and scene-object preflight checks.
- Sequential execution through the Phase 7 independently verified adapter.
- Fail-fast behavior: later tasks do not run after a failed prerequisite.
- JSON plan output via `--plan-out`.
- Dry-run mode that does not start PyBullet.

## Scope and limitations
This release uses deterministic parsing inherited from Phase 7; it does not call an LLM.
Instructions must use the supported Phase 7 grammar (`then`, `and then`, or semicolons).
Conditional natural-language clauses, arbitrary object names, repeated moves of the same
cube, and automatic recovery are not implemented. The task graph is linear because the
current simulated scene and executor are sequential.

## Verification
Run the commands below in the project virtual environment. A passing unit test suite does
not replace a GUI run. Live PyBullet execution must be verified on the target machine.
\n## Commands\n\n```powershell\npython -m pytest -v\npython scripts/run_phase8.py "Move the red cube to the blue container, then move the green cube to the red container." --dry-run\npython scripts/run_phase8.py "Move the red cube to the blue container, then move the green cube to the red container." --gui\n```\n