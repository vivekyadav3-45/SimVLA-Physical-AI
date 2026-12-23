# SimVLA 11.0 – phases 81–90
Simulation only, additive release for SimVLA 10.0. Existing 1–80 and 8.1 gripper repair remain unchanged. The production dashboard uses the 10.0 worker, not experimental lab controllers.

## Windows PowerShell
Save `simvla_phase81_to_90.py` beside `run_native100.py`. Close running SimVLA windows and orders first. In PowerShell:
```powershell
Set-Location "$env:USERPROFILE\Downloads\SimVLA_LLM"
.\.venv\Scripts\python.exe simvla_phase81_to_90.py
.\.venv\Scripts\python.exe run_native110.py
```
If your folder is elsewhere use that path. Installer requires 10.0 source, snapshots required prior source to simvla_update_backups/native110_*, records hashes, adds files only, refuses to overwrite modified 11.0 files, and rolls back newly created files if offline tests fail. The older launcher remains usable.

## Phase scope
| Phase | Function | Scope |
|---|---|---|
|81|Paired two-arm motion|Real shared-client joint commands; measured simultaneous movement, inspection targets only|
|82|Sampled trajectory planner|Direct synchronized, raised waypoint and serial candidates checked in shadow world; not global optimal planning|
|83|Buffered handover|Same physical object A to buffer to B; no airborne exchange|
|84|Shared indexed feed|Physical cubes velocity-indexed one at a time, stationary pickup|
|85|Obstacle scenario|Static obstacle inserted between batches; simulation geometry, not learned sensor detection|
|86|Reallocation|Pre-motion rejection at home can reassign once; physical faults stop|
|87|Tabular Q-learning|Abstract scheduler training and held-out makespan; not physics RL|
|88|Vision/action command|Restricted six-command grammar and two RGB-D camera views with simulator instance masks; not LLM or trained VLA|
|89|Native GUI|Collaboration tab, scenario, 3D shared PyBullet window, stop, event/result logs, scheduler training|
|90|Benchmarking|Headless measured scenarios, CSV, JSON, timeout and stop; no invented outcomes|

## Test sequence
In Collaboration 11, select Parallel inspection, 4 motion jobs, click Run scenario. Expect 4 verified motion targets, simultaneous_steps > 0, zero inter_robot_contact_events and scene_contact_events, success true. Verify both arms are moving together. Close the 3D window only after the result or press Stop through the dashboard.
Next run Obstacle challenge (4 jobs minimum); rejected candidate paths count as blocked, a runtime clearance violation fails rather than passing. Detour is not guaranteed to be forced by the obstacle.
Then Vision transfer (1 object), Buffered handover (2 verified stages, 1 final object), Shared conveyor (2 final objects), Adaptive dispatch (4 motion jobs). Train scheduler then enable Learned dispatch and rerun Adaptive dispatch. Training scores are not guaranteed to improve.
Use Benchmark for all tests headless; output reports/collab110_benchmarks/<id>/benchmark.csv. Compare only comparable workloads. Production baseline is not a shared-motion workload.

CLI example:
```powershell
.\.venv\Scripts\python.exe collab110.py --mode parallel --gui --jobs 4 --output reports\parallel_test_01
.\.venv\Scripts\python.exe collab110.py --mode handover --gui --output reports\handover_test_01
.\.venv\Scripts\python.exe check_native110.py
```
Use a new output folder each time. Reports preserve real logs, measured result, and event trace. Physics, GUI display and full integration need validation on your Windows machine; offline policy and planner tests do not establish real collision-free operation. No hardware deployment or direct robot control.
