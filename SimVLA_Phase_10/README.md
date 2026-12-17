# SimVLA – Vision-Language-Action Intelligent Robot

Simulation-based Physical AI project (PyBullet, CPU only, no hardware needed).

## Status
- Phase 1 complete: tabletop world, 4 cubes, 2 containers, virtual camera.
- Phase 2 complete: Franka Panda arm + parallel gripper (URDF bundled with PyBullet), joint position control with limit checks, gripper control, timeout-bounded waits.

## Setup (Windows 11, PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run Phase 1
```powershell
python scripts/run_phase1.py          # headless, saves screenshots\phase1_camera.png
python scripts/run_phase1.py --gui    # optional PyBullet 3D window
python scripts/run_phase2.py          # arm demo: joint swing, gripper cycle
pytest -v                             # expect 27 passed
```


## Phase 5
See `docs/PHASE5.md` for language-guided manipulation commands and setup.


## Phase 6 — Multi-Step Task Planning
See `docs/PHASE6.md` for multi-command planning, dry-run, and GUI execution.


## Phase 7 — Independent Scene-State Verification
See `docs/PHASE7.md` for the additional post-placement verification layer and run commands.
\n\n## Phase 8 — Dependency-aware task intelligence\n\nSee [PHASE8_STATUS.md](PHASE8_STATUS.md). Run `python scripts/run_phase8.py \"Move the red cube to the blue container, then move the green cube to the red container.\" --dry-run` to validate a plan without opening PyBullet.\n

## Phase 9 — Fault-Aware Execution and Recovery

See [PHASE9_STATUS.md](PHASE9_STATUS.md) for checkpoints, safe stop behavior, reconciliation, and run commands.


## Phase 10 — Final Integration & Evaluation

See [PHASE10_STATUS.md](PHASE10_STATUS.md) for evaluation metrics and the final workflow.
