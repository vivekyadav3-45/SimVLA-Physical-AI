# SimVLA 9.1 | Native live 3D cameras

Install in the working 9.0 project beside run_native90.py. Close old dashboard
and simulation windows first. No new packages are required. In PowerShell:

    .\.venv\Scripts\python.exe simvla_91_visualization.py
    .\.venv\Scripts\python.exe run_native91.py

The Live 3D tab opens automatically for new orders. Set Parts=8, Cells=2,
Defects=50, Seed=42, Belt=0.15, Policy=Baseline and click Start order.
Both images come directly from each worker's PyBullet camera. They represent
two independent physics clients, not two robots sharing one physical scene.
The old Digital twin, Intelligence, Insights, Inspection, Activity, Queue,
Final report, MES history and Fault log remain available.

Camera: Orbit, Front, Side, Top. Expand 3D opens a separate native Tk window;
it mirrors the current real camera data. Fast limits renders to roughly 2–3
frames per second, Smooth targets up to 5 frames per second before render
overhead, Off stops extra camera work. This is not a 60 FPS video stream.
The engine advances normally between snapshots. Display rendering consumes
CPU time, so throughput can be lower than a headless 9.0 order.
Native window enables the old interactive OpenGL PyBullet window on the next
one-cell run. Dual workers remain headless but visible through real RGB images.
The checkbox can be cleared for a one-cell camera-only run. It is not an
interactive OpenGL viewport for two robots and does not enable free mouse orbit.
Final camera snapshots (all four angles) are saved before the worker disconnects,
unless rendering was Off or there was a camera error. They stay visible until
the next order. Camera failures are separately reported, not physics faults.
Camera frames overwrite the latest view, not a video recording.

Train AI invokes the existing 9.0 empirical learning model on recorded transfer
outcomes. No deep-learning model or new robot policy is installed. Adaptive
selection and benchmarking use existing native90 datasets and scripts.

    .\.venv\Scripts\python.exe check_native91.py
    .\.venv\Scripts\python.exe check_native91.py --physics
    .\.venv\Scripts\python.exe run_native91.py --check-window

The first command is offline. The second tests real PyBullet DIRECT camera
output from a Panda model. The third requires a desktop display. To verify the
upgrade, run the one-cell four-part and two-cell eight-part orders and check
100% routing, full verification, zero contact events and correct final images.
Then change the camera after completion and confirm saved angles appear.
For a baseline comparison, run the same orders via run_native90.py.

The installer does not modify existing 9.0 source, engine, 8.1 repair, history
or existing MES data. Only new files are added; a source snapshot documents
compatibility. To revert, close 9.1 and launch run_native90.py. Do not delete
reports if you want to keep training data. Simulation only.
