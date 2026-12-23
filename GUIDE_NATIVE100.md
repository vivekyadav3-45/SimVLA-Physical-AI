# SimVLA 10.0 | Phases 71–80
Simulation only; additive installer. Previous native GUI, factory physics,
defect inspection, learned policy, MES and 8.1 gripper recovery remain intact.

    .\.venv\Scripts\python.exe simvla_phase71_to_80.py
    .\.venv\Scripts\python.exe run_native100.py

## Production
Start the previously successful seed 42, 8 parts, 50% defects, 2 cells,
0.15 m/s, Baseline. Live 3D renders both actual independent cells. Fast uses
320×240, Smooth 400×300, Detail 640×480. Fast and Smooth have target cadences
around 11 and 15 fps before compute limits, but adaptive render budgeting
may reduce the actual rate significantly. Render acquisition runs on the
physics thread, PNG encoding and writing run on a bounded worker thread.
Stale frames are dropped. The expanded window avoids duplicate decoding.
The new Performance tab reports observed render time, average published FPS,
dropped frames, simulated/wall time ratio and actual report KPIs.
Final images are retained at four angles if rendering was enabled.

No motor limits, belt bounds, collision checks, settling checks or tolerances
were loosened. Reduced visualization overhead is an optimization target,
not a measured speedup. Single-cell native interactive window stays optional.

## Shared factory lab (experimental)
Select Shared factory lab → Run shared motion. A separate native OpenGL
PyBullet window opens with two Panda arms in ONE physical client, a common
table and an exclusive shared station. Four inspection-position jobs are
allocated dynamically, one robot at a time through the shared zone.
The arm must reach the target and return home before the token is released.
A shadow physics client samples joint paths for inter-arm and table
clearance. Actual physics checks inter-arm contact/proximity each step.
A plan rejected while both arms are still at home can be reassigned once
to the other eligible robot. Other faults stop the lab; no unsafe retry.

After motion passes, Run transfer test executes two fixed-fixture cube
pick-and-place jobs. This reuses the original contact-confirmed grasp,
relative-pose attachment, 8.1 release repair and settled-placement checks.
The cubes are known simulated fixture objects, NOT perception-driven factory
sorting; this is an experimental shared-workspace integration.
Actual arm contact, proximity, scene collision or failed verification aborts
the lab; no task is marked successful solely on a planned path.
The lab is deliberately serialized in the shared zone, not simultaneous
collaborative motion. It does not write production MES records or pretend
to be a shared version of the certified production sorting pipeline.
The interactive lab can be stopped using Stop lab. Native window remains
open up to 10 seconds after completion.

## Phases
71 bounded camera pipeline; 72 adaptive render budget and fast GUI refresh;
73 shared physics lab; 74 joint path and runtime inter-robot checks;
75 shared-zone reservation and task scheduler; 76 workload-aware dispatch;
77 measured performance panel; 78 shared table/station and transfer trial;
79 bounded pre-motion reassignment plus existing production grasp recovery;
80 matched-seed benchmark and regression suite.

## Tests
    .\.venv\Scripts\python.exe check_native100.py
    .\.venv\Scripts\python.exe run_native100.py --check-window
    .\.venv\Scripts\python.exe shared100.py --output reports/shared100_test --jobs 2
    .\.venv\Scripts\python.exe benchmark_native100.py

Use a NEW output folder per shared lab CLI test. For transfer test:
    .\.venv\Scripts\python.exe shared100.py --transfer --output reports/shared100_transfer_test

Benchmarks compare 9.0 headless, 9.1 Fast, 10.0 Fast and 10.0 Smooth on
seed 42, two cells, isolated SQLite database. --full adds seeds and one-cell
trials. No benchmark measurements are supplied until run on your machine.
9.1 does not collect mean camera FPS; that field is blank in its rows.
Previous reports are unaffected. To return to 9.1, run run_native91.py.
