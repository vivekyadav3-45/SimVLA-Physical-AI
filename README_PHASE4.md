# SimVLA Phase 4 — Vision-Based Autonomous Robotics

Phase 4 extends the completed Phase 1–3 project with camera-driven color perception
and depth-based 3D localization. It keeps the earlier code and tests intact.

## Setup (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -v
```

## Run the camera-guided demo

```powershell
python scripts/run_phase4.py --gui
```

Optional arguments:

```powershell
python scripts/run_phase4.py --gui --color green --container red_container
```

The detector uses RGB color masks, depth-buffer unprojection, and segmentation IDs.
When several objects share a color (for example, a red cube and red container), the
controller now selects the requested cube by its exact PyBullet segmentation body ID,
not by choosing the largest color contour. If segmentation cannot identify that cube,
the controller fails safely instead of moving a different object.
The autonomous controller uses the detected 3D cube position as its grasp target.
The container destination remains a known scene target in this phase.

## Important

The Phase 4 files are a first integrated implementation. Passing unit tests does not
guarantee a successful grasp in every scene or camera configuration. Verify the
printed camera detections and `PHASE 4 RESULT` on your machine. If the grasp fails,
share the complete terminal output so the calibration can be corrected.


## Phase 4 bug-fix update

- Fixed same-color object ambiguity: the target cube is selected by segmentation body ID.
- Added a regression test where the same-color container has a larger image contour than the cube.
- Removed cached Python bytecode from the distributable project.
