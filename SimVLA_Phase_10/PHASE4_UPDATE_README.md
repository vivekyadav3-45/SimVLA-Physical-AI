# SimVLA Phase 4 update package

## What is updated in this package

This package is based on `SimVLA_Phase_04_CLEAN_REBUILD` and contains a focused Phase 4 perception correction:

- Corrected camera unprojection matrix composition for PyBullet's column-major OpenGL matrices: `inverse(projection @ view)`.
- Detection can be restricted to known scene body IDs from segmentation.
- Vision-guided object listing filters out the floor, table, and robot by allowing only cube/container body IDs.
- Surface localization uses the upper visible depth samples for a more top-face-oriented cube estimate.
- Added `tests/test_phase4_camera_unprojection_order.py` to guard against reintroducing the matrix-order bug.

## Important scope and verification disclosure

This is **not** the complete advanced implementation described in the separate Claude report. The archive did not contain Claude's new `manipulation/kinematics.py`, its four additional test modules, or its updated controller/arm implementation. Those changes have not been reconstructed or represented as complete here.

In particular, the following remain unimplemented/unverified in this package:

- Forward-kinematics validation and bounded IK retries.
- Joint-path self-collision checks and the reported trajectory/stall diagnostics.
- Two-finger and jaw-width grasp validation, container-floor placement verification, and recovery enhancements from the report.
- The reported 78-test suite and live DIRECT-mode colour/container matrix.
- A full GUI run on the user's Windows machine.

The existing controller is retained from the supplied clean rebuild. Its previous joint-motion timeout/collision behavior may therefore still occur. Do not treat this package as a verified full Phase 4 fix.

## Local verification

From the extracted project root in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m compileall simvla scripts tests
python -m pytest -v
python scripts/run_phase4.py --gui
```

The current build environment used to prepare this archive did not have PyBullet installed, so the full simulation and project test suite could not be executed here. Run the commands above locally before treating this package as stable.
