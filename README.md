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
