# SimVLA Phase 3 — Intelligent Manipulation

This phase adds a first-pass manipulation controller on top of the Phase 2 Franka Panda simulation.

## Features
- PyBullet inverse kinematics for the Panda grasp-target link.
- Joint-space interpolation with bounded simulation stepping.
- Basic robot-to-table/object/container contact checks.
- Named cube/container validation.
- Finger-contact-gated grasp attachment.
- Lift, transfer, release and placement verification.

## Run on Windows PowerShell

Open the **inner `SimVLA` project folder** (the folder containing `requirements.txt`).

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/run_phase3.py --gui
```

The demo attempts to pick `red_cube` and place it in `blue_container`.

Run automated tests:

```powershell
python -m pytest -v
```

Phase 2 had 27 tests. Phase 3 adds 7 controller tests, for a target total of 34.

## Important engineering note
This is a simulation prototype, not a validated industrial robot controller. The grasp uses a fixed physics constraint only after PyBullet reports contact between a gripper finger link and the selected cube. Collision checking is currently a basic contact check against the table and non-target scene objects; it is not a complete configuration-space motion planner. Validate all trajectories in simulation before considering hardware.


## Phase 3 controller correction

The corrected controller supplies IK limits, rest poses, and damping values for
all nine movable Panda joints (seven arm joints plus two fingers), maps the IK
solution back to the seven arm joints explicitly, and aligns the gripper with
the cube centre before closing. Run the full test suite and GUI demo locally;
passing unit tests alone does not guarantee a successful physical grasp.


### Collision-check update (FIXED v2)
The collision checker now ignores both the explicitly allowed target body and the object currently attached to the gripper. This prevents the carried cube from being reported as an unsafe robot collision during transfer to the container.
