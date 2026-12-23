# SimVLA 9.0 | Phases 61–70 (simulation only)

Run the installer beside run_native80.py from the original project. The
installer requires the 8.1 release patch marker and preserves all old files.
It creates a source snapshot under simvla_update_backups. No external package
installation is required beyond the existing SimVLA dependencies.

    .\.venv\Scripts\python.exe simvla_phase61_to_70.py
    .\.venv\Scripts\python.exe run_native90.py

Select Baseline for the first two acceptance tests. Commands apply form
settings, then Start order runs the validated order.

    sort 4 parts with 50% defects on 1 arm
    sort 8 parts with 50% defects on 2 arms
    sort 8 parts with 50% defects on 2 arms at 0.12 m/s
    bin pick 4 parts
    machine 2 parts

One cell opens an interactive PyBullet window. Two cells are separate headless
physics processes. They do not share a physical scene or coordinate arm paths.

Intelligence tab shows allocation, observation, grasp candidates, completed
motion targets and selected tray slots. Initial planning is grammar-based.
Perception is the existing synthetic RGB-D multi-camera fusion with simulator
segmentation, not general learned object detection. The grasp uses existing
yaw-aligned connector logic and measured center. A single failed-contact retry
uses a newly measured pose and 2 mm lower grasp target in conveyor mode only.
Collision, unstable release and other failures remain faults. Static obstacle
planning predicts tool-center clearance only, and the original controller checks
actual contacts and joint limits. No object pose is teleported by this update.

Baseline retains the 8.0 allocation and tray rule. Adaptive opts into empirical
slot selection (Laplace-smoothed binary success rates) and historical successful
cycle-time workload allocation. At least three observations for each candidate
and the baseline are required before selecting a different slot; an alternative
must exceed the baseline by 0.10 and satisfy the existing clearance check.
Workload changes by at most one part from the default allocation and requires
four successful cycles per cell. This is small-data learning, not an LLM or
trained general-purpose robot policy. It does not guarantee improved results.

    .\.venv\Scripts\python.exe train_native90.py

Training is also fitted automatically from prior native90 session datasets at
order start. The command saves a readable model snapshot. Data files contain
observations, action attempts, path targets and final verified outcomes,
including unsuccessful and unprocessed parts. They are not RGB image datasets.
The engine's original 6.2 report version remains unchanged for compatibility.

    .\.venv\Scripts\python.exe check_native90.py
    .\.venv\Scripts\python.exe benchmark_native90.py --quick
    .\.venv\Scripts\python.exe benchmark_native90.py

Quick tests reproduce single/dual-cell acceptance with seed 42. Full benchmark
also exercises training seeds, matched baseline/adaptive tests on held-out
seeds, all-good/all-defective orders, bin and CNC. Reports are saved in a
separate benchmark directory and database. Failed tests are retained.
The benchmark trains on separate simulation runs, not the evaluation results.

To return to the previous version, close this GUI and run run_native80.py.
Existing files and reports are untouched. This update is simulation-only.
