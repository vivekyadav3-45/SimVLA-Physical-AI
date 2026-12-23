# SimVLA research studio — 17.0 preview for phases 91–150
This is a cumulative **research preview**, not a claim that 60 engineering phases are complete. Version 11.0 and all earlier production, GUI, physics and release code are unmodified. The launcher is new. No hardware commands, package installation, or modification of existing reports is performed by the installer.

## Install on Windows
Close existing SimVLA apps and put the installer beside run_native110.py.
```powershell
Set-Location "$env:USERPROFILE\Downloads\SimVLA_LLM"
.\.venv\Scripts\python.exe simvla_phase91_to_150.py
.\.venv\Scripts\python.exe run_native170.py
```
The installer will perform offline unit tests and create a source backup and hashes under simvla_update_backups. If it fails it rolls back new files. Existing 11.0 can be launched with run_native110.py or the legacy button. The installer does not run physics experiments automatically.

## Experiments
1. Multi-arm inspection: start with 2 arms, 1 cycle, then 3 and 4. Separate inspection stations share a physics client. New physical lab checks sampled joint paths in a separate shadow world and stops on measured inter-arm/scene proximity or contacts. Verify target errors, peak_moving_robots, zero contacts, and COMPLETE. This is not four-arm cooperative grasping.
2. Continuous feed: moving physical parts, velocity-indexed on a separate lane, exit gate verification, no moving robot pickup. Robots stay parked.
3. Unavailable station: inject a pre-motion unavailable flag; skip that station during a cycle. This is not automatic physical fault recovery or task reassignment.
4. Buffered handover and RGB-D transfer: unchanged proven 11.0 lab scenarios; handover is via buffer.
5. Train synthetic vision model: 16x16 generated circle/square classification, held-out test, neural network weights saved; not a trained factory detector or real VLA.
6. Compare workload schedules: abstraction, balanced vs round-robin, unavailable station; not real physics throughput.
7. Train physics slider RL: a PyBullet 1-axis force-driven body and tabular Q learning, held-out success rate. Completion means training finished, not necessarily learned well. Not Panda RL.
8. Export recorded telemetry: select a new factory lab trace.json; CSV and transport-neutral JSONL, no ROS node or bag.
9. Audit previous reports: index actual saved reports and source hashes; includes failures.
10. Benchmark: new and legacy lab scenarios headless, per-case timeout and measured results. Failed cases remain failed.
New lab snapshots include actual RGB, depth buffer (not metric distances), segmentation and camera matrices; trajectory trace includes joint positions, velocities and end-effector positions. GUI shows captured images, not a streamed camera in the main panel. Interactive window is the live view.

## Phase registry — development status
**Added** means code is included and offline-checked where feasible, not physics-validated. **Prototype** is limited scope. **Planned** is not delivered. **Reuse** uses prior 11.0 implementations unchanged.
| Phase | Feature | Status |
|---|---|---|
| 91 | Procedural factory floor, stations and rails | Added |
| 92 | Continuous velocity-driven feed and gate | Prototype (no moving grasp) |
| 93 | Three and four real simulated arms | Added (inspection poses) |
| 94 | Direct airborne handover | Planned; buffered handover reused |
| 95 | AI task planning | Prototype: abstract scheduler |
| 96 | Advanced object detection | Prototype: toy neural classifier; old RGB-D reused |
| 97 | Automated fault recovery | Prototype: pre-motion quarantine only |
| 98 | Physics reinforcement learning | Prototype: slider only |
| 99 | Native research GUI | Added |
| 100 | Integrated benchmark runner | Added |
| 101 | Simulation vision dataset RGB-D | Added |
| 102 | Camera segmentation export | Added |
| 103 | Camera intrinsics/extrinsics (projection/view matrices) | Added |
| 104 | Dataset train/test separation | Added for synthetic classifier |
| 105 | Supervised neural training | Prototype |
| 106 | Confusion matrix | Added for synthetic classifier |
| 107 | Real image object detector | Planned |
| 108 | Language-conditioned policy | Planned |
| 109 | Multimodal VLA training | Planned |
| 110 | VLA closed-loop evaluation | Planned |
| 111 | Joint telemetry capture | Added |
| 112 | End-effector XYZ capture | Added |
| 113 | Simulated clock and step trace | Added |
| 114 | CSV digital twin export | Added |
| 115 | Transport-neutral telemetry stream file | Added |
| 116 | ROS 2 joint-state publisher | Planned |
| 117 | ROS 2 TF tree | Planned |
| 118 | ROS 2 bag recording | Planned |
| 119 | ROS 2 motion planning integration | Planned |
| 120 | Live ROS 2 digital twin synchronization | Planned |
| 121 | Workload balance simulation | Added |
| 122 | Baseline round-robin comparator | Added |
| 123 | Availability-aware synthetic dispatch | Added |
| 124 | Estimated utilization | Added |
| 125 | Makespan comparison | Added |
| 126 | Live factory-wide scheduling | Planned |
| 127 | Multi-station material flow optimization | Planned |
| 128 | Shared moving-object pickup | Planned |
| 129 | Predictive maintenance | Planned |
| 130 | Factory-wide optimization in physics | Planned |
| 131 | Simulation-only deployment boundary | Added |
| 132 | Physics dataset metadata | Added |
| 133 | Policy evaluation on held-out episodes | Prototype: slider |
| 134 | Physical robot domain randomization | Planned |
| 135 | Sensor calibration | Planned |
| 136 | Hardware-in-loop | Planned |
| 137 | Real robot driver | Planned |
| 138 | Hardware emergency stop validation | Planned |
| 139 | Real-world policy validation | Planned |
| 140 | Sim-to-real deployment | Planned |
| 141 | Backups | Added |
| 142 | Prior source hashes | Added |
| 143 | Compatible additive installer | Added |
| 144 | Rollback on installation failure | Added |
| 145 | Regression tests | Added |
| 146 | Benchmark process timeout | Added |
| 147 | Cooperative cancellation | Added |
| 148 | Historical reports index | Added |
| 149 | Source report SHA-256 provenance | Added |
| 150 | Final deployment/acceptance certification | Planned; local physics/Windows tests required |

## Validation
Offline unit tests validate scheduler, synthetic model artifacts, trace schema, import and failure paths. PyBullet is not installed in the build host and the Windows GUI cannot be opened there; run experiments locally. No guarantee of zero collisions, four-arm motion or successful learning is made before measuring actual local results. The phase registry statuses are scope claims, not acceptance results.
