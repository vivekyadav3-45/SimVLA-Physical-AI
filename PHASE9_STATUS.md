# SimVLA Phase 9 — Fault-Aware Execution and Recovery

Phase 9 adds conservative fault handling on top of the Phase 8 task plan and Phase 7 scene verifier.

## Added
- Pre-action and post-action scene checkpoints for each task.
- Idempotency guard: skips a task if the requested cube is already inside its target container.
- Reconciliation: if the controller reports failure but the independent scene check confirms the target state, records the task as reconciled.
- Structured statuses: `completed`, `already_satisfied`, `reconciled_after_reported_failure`, `preflight_failed`, `failed`, and `blocked`.
- Safe fail-stop behavior and human-readable recovery instructions.
- Optional JSON execution report using `--report-out`.

## Safety design
Phase 9 deliberately does **not** blindly retry a failed pick-and-place. A controller failure can happen after partial movement, so repeating the action without inspecting the scene could make the state worse. When the checkpoint cannot confirm the requested target state, execution stops and asks for inspection/recovery.

## Scope and limitations
This remains a PyBullet simulation and uses the existing deterministic Phase 8 language grammar. Recovery guidance is diagnostic; it does not autonomously reset the robot, teleport objects, or perform physical-world recovery. Scene checks read simulated positions, not hardware sensors.

## Run (Windows PowerShell)
```powershell
python -m pytest -v
python scripts/run_phase9.py "Move the red cube to the blue container, then move the green cube to the red container." --dry-run
python scripts/run_phase9.py "Move the red cube to the blue container, then move the green cube to the red container." --gui --report-out reports/phase9_run.json
```
A passing test suite and dry run do not replace a live GUI run on the target machine.
