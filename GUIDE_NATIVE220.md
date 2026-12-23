# SimVLA 22.0 — phases 151–200 research preview
This is an additive research preview, not completion of every phase. Requires the previous 17.0 installer and its source. Existing 1–150 project files, production logic and reports are preserved.

## Windows setup
Close SimVLA and copy the installer into the same folder as run_native170.py:
```powershell
Set-Location "$env:USERPROFILE\Downloads\SimVLA_LLM"
.\.venv\Scripts\python.exe simvla_phase151_to_200.py
.\.venv\Scripts\python.exe run_native220.py
```
The installer backs up prior required source, records hashes, adds files, runs offline regression tests, and rolls back new files if tests fail. It installs no third-party libraries or model weights. Python 3.10+ and the existing NumPy/Tk/PyBullet environment are expected. The previous GUI can be opened via the new app's 17.0 button.

## Run order
1. Route planner (offline): use the Factory layout tab to edit obstacle cells and preview a route. Default command is `deliver cargo from dock to assembly`. Also valid: inspect by navigation to the named station using `navigate from dock to inspection`. Only these finite command patterns are accepted. There is no LLM. Green stations are protected. Save/load layouts as JSON.
2. Mobile robot delivery: use the default map and checked 3D window. The body is a simulated velocity-driven cylinder with no wheel model or physical cargo handling. It travels between station positions, checks obstacles every physics step, and reports measured arrival. Range scans use actual simulated raycasts. This is known-map navigation, not SLAM or physical mobile-robot control.
3. Blocked route/replan: adds a new obstacle on the initially planned path before movement, uses A* again, then executes the alternate path. This is a controlled pre-motion blockage, not in-motion obstacle discovery. If no alternate route exists it fails.
4. RGB inspection/tracking: moves six color-coded parts, generates actual PyBullet RGB/depth/segmentation frames, uses RGB connected components (not simulator IDs) for detection, matches tracks by centroid and color, and evaluates against simulation masks with IoU. Red is a painted defect proxy, not real defect recognition. Per-frame snapshots and NPZ camera data are saved. Precision/recall are measured on this simple simulated scene.
5. YOLO local image inference: select an existing trusted local .pt or .onnx checkpoint and image. Requires the optional ultralytics package and its runtime in the selected Python environment. The installer never installs or downloads these automatically. Do not open untrusted checkpoints; .pt may execute code through deserialization. Single-image CPU detection, not real-time stream or trained factory model; no local model/runtime was available to test. API reference: https://docs.ultralytics.com/modes/predict
6. Learn from route demonstrations: trains a small neural classifier from A* trajectories over synthetic maps. Reports held-out action accuracy and learned-only vs guarded goal rates. Guarded runs use A* fallback so are not a measure of learned-only success. No physics-trained policy and no VLA. Metrics tab plots the held-out accuracy curve.
7. Export ROS-shaped telemetry: select a 17.0 trace.json, export JointState-style JSONL and a simple AMR cylinder URDF. This is offline interchange only; no ROS 2 node, TF, MoveIt, network publishing or live synchronization.
8. Benchmark new experiments: runs route planning, physical navigation, RGB tracking and imitation as separate subprocesses with timeouts. Reports failures honestly, no mixed-scenario speed comparisons.

The Camera/scene tab shows actual captured snapshots, not live streamed video. The separate PyBullet window is interactive during physics runs. Training uses Metrics & learning, not a blank camera view. The first run should be the offline route planner, then real physics mobile delivery.

## Phase registry
Added = source implemented, local physics/Windows verification still required as applicable. Prototype = reduced scope. Optional = adapter needs explicit dependencies/input. Planned = not delivered.
| Phase | Function | Status |
|---|---|---|
|151|YOLO object detection|Optional, single local image only|
|152|Object segmentation|Prototype, RGB connected components|
|153|Multi-object tracking|Prototype, nearest centroid and color|
|154|6D object pose estimation|Planned|
|155|Depth-based obstacle detection|Planned; range scans are separate|
|156|Automatic grasp-point prediction|Planned|
|157|Defect detection|Prototype, painted red proxy|
|158|Multi-camera calibration|Planned|
|159|Synthetic datasets|Added, real simulation camera frames and labels|
|160|Vision benchmarking|Added, IoU/precision/recall and detector time|
|161|Natural language commands|Prototype, finite navigation grammar|
|162|LLM task decomposition|Planned|
|163|VLA integration|Planned|
|164|Intelligent grasp selection|Planned|
|165|Imitation learning|Prototype, synthetic grid A* demonstrations|
|166|Deep reinforcement learning|Planned|
|167|Autonomous task planning|Added, grid A* known map|
|168|Failure detection/replanning|Prototype, pre-motion obstacle injection and runtime stops|
|169|Robot skill library|Planned|
|170|Autonomous evaluation|Added, held-out action/goal metrics|
|171|Multiple production lines|Planned|
|172|Autonomous mobile robots|Prototype, one velocity-driven AMR|
|173|Warehouse automation|Prototype, station-to-station navigation|
|174|Material transportation|Prototype, navigation without physical pickup|
|175|Robotic assembly|Planned|
|176|Machine loading/unloading|Planned|
|177|Inventory management|Planned|
|178|Production bottleneck detection|Planned|
|179|Predictive maintenance|Planned|
|180|Factory-wide optimization|Planned|
|181|ROS 2 communication|Planned; offline message format only|
|182|URDF customization|Prototype, simple cylinder model export|
|183|MoveIt 2 integration|Planned|
|184|Robot trajectory synchronization|Planned in this stage; previous lab retained|
|185|Real-time digital twin|Planned; offline recorded messages only|
|186|Sensor simulation|Added, RGB-D capture and range raycasts|
|187|LiDAR integration|Prototype, simulated 36 horizontal rays|
|188|SLAM/navigation|Prototype, navigation only|
|189|Robot fleet management|Planned|
|190|Hardware-in-loop|Planned|
|191|Professional desktop GUI|Added, native Tk|
|192|Advanced interactive viewport|Prototype, external PyBullet and snapshots|
|193|Factory layout editor|Added, grid obstacle editor|
|194|Drag-and-drop robot configuration|Planned; click-to-edit obstacles only|
|195|Analytics dashboard|Added, measured metrics and learning curve|
|196|Performance optimization|Prototype, throttled snapshot polling; no measured speed gain|
|197|GPU acceleration|Planned|
|198|API/SDK|Prototype, importable planner and CLI modules|
|199|Testing/documentation|Added, regression tests and guide|
|200|Validated platform release|Planned; research preview only|

No external service, real factory equipment, or robot control interface is enabled. Live PyBullet/YOLO/Windows validation remains pending because those dependencies/display were unavailable on the build host. Offline tests passing does not prove collision-free physical behavior, model accuracy on real data, or phase completion.
