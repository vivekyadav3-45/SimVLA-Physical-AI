# SimVLA 22.1 — Unified Factory research preview
New additive launcher and shared-world lab. Requires the existing installed 22.0 and 17.0/11.0 project. Does not rewrite original source, releases, reports, MES, or the 8.1 gripper repair.

## Windows PowerShell
Close all SimVLA windows; copy the installer next to run_native220.py:
```powershell
Set-Location "$env:USERPROFILE\Downloads\SimVLA_LLM"
.\.venv\Scripts\python.exe simvla_221_factory_upgrade.py
.\.venv\Scripts\python.exe run_native221.py
```
The installer runs offline regression tests and backs up checked source. No dependencies downloaded by the installer. The existing Python environment needs PyBullet, NumPy and Tkinter.

## First run
1. Select **Factory sorting + cart**, **2** Panda arms, **1** cycle, **Fast**, **Active station**. Check Interactive 3D window. Uncheck Preloaded mobile cart for the first arm-only smoke test if you want to isolate sorting.
2. Click **Start factory**. Watch the existing Franka Panda URDF arms, indexed belt feed, RGB-D localization and physical grasp/release. A green/red painted cube represents nominal/defect quality; not real defect recognition. Robot tasks run sequentially with parked neighboring arms. Source uses existing FactoryController from the 8.1 repair; its contact-confirmed fixed grasp constraint is a simulation approximation.
3. Confirm `COMPLETE`, two placed and correct routes; inspect Measured results and Event log. On a failure the actual error is shown; do not ignore it. Stop/close 3D before another run.
4. Enable cart and repeat. It is a rectangular velocity-driven chassis with a separate preloaded physical cargo cube, supported by contact. It runs along the floor after all arms finish, not simultaneous handoff. Check cart arrivals and payload verified. Its wheels are decorative; it is not wheeled dynamics, A* navigation or arm-to-cart payload handoff.
5. Try 4 arms, then 6 only after smaller cases pass. Active station view zooms to the current arm; Factory overview shows all. Fast mode removes some real-time pacing only; speed gain depends on CPU/GPU; no robot limits changed. Camera snapshots are throttled, not a real-time video stream. The PyBullet window is interactive.

## Scope and validation
- The old 11.0 production GUI, 17.0 lab and 22.0 AI/navigation lab are directly accessible from the new console. They use their original code and separate processes. 22.0 YOLO and learning algorithms are NOT deployed in the new sorting policy. The new sorting policy uses two RGB-D views, simulator instance masks for object association, and RGB median for paint classification. No neural inference required.
- Local station conveyors move actual rigid parts via commanded linear velocity (no roller model). Belt visuals are not separate collision bodies; table supports the parts. Each arm has a designated station. No continuous shared conveyor or assembly operation; no autonomous cross-station scheduling. Station coordinates, bin footprint and actual settled placement are checked. No real hardware supported.
- The new factory is experimental. Offline tests cover station layout, paint classifier, stop and report preservation, and GUI import; old regression suites also run. A successful test does not prove physics performance on Windows. Do not use on physical robots.
- If the new lab fails, use the original 11.0 production or 17.0 factory research buttons; no changes to their sources. Send the `result.json` and `log.txt` from Open results for repair.
