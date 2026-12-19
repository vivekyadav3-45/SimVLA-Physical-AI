# SimVLA Phase 4 — Consolidated build

This package consolidates the Phase 4 source tree and aligns the robot arm,
manipulation controller, perception exports, demo script, and tests.

## Clean setup (Windows PowerShell)

1. Extract this ZIP into a NEW folder, for example `Downloads\SimVLA_Phase_04_CLEAN`.
2. Open that extracted folder in VS Code.
3. Create and activate a fresh environment:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Run the tests:

   ```powershell
   python -m pytest -v
   ```

5. Run the GUI demo:

   ```powershell
   python scripts/run_phase4.py --gui
   ```

## Important validation note

The package has been checked for Python syntax and internal import consistency.
The build environment used to assemble this ZIP does not have PyBullet installed,
so a live physics simulation and the full PyBullet test suite could not be run here.
A passing test suite does not by itself prove the end-to-end grasp-and-place demo.
The live GUI run remains the acceptance test.

## Current Phase 4 target

The camera must identify the requested cube by its PyBullet segmentation body ID,
the robot must approach and grasp it, lift it, place it in the selected container,
and verify the final object position.

Phase 4 is not considered complete until that complete GUI demonstration succeeds.
