# Phase 14 — Bounded intelligent failure recovery

Phase 14 preserves grouped color commands, randomized scenes and Phase 13
spatial ranking. It adds a recoverable-fault classification and one optional
automatic retry per cube. It does not add real robot hardware support.

- Missed detection: after the bounded camera search fails, move to an observation
  pose using checked joint waypoints, then take fresh calibrated RGB-D views.
- Missed grasp: confirm the gripper is open, withdraw vertically, reacquire
  the cube in a fresh view and attempt the grasp again.
- Unexpected contacts, motion/IK errors, gripper errors, failed preparation
  and unclassified runtime faults do not initiate an automatic retry.
- The executor records recovery events, rechecks scene checkpoints and stops
  the sequence on unresolved faults. The independent final verification also
  rechecks earlier completed moves.
- As before, camera grasp localization uses simulated color, depth and body
  segmentation, and the final verifier uses simulated object positions.
  This is not a safety-certified robot controller or a learned VLA policy.

## GUI

Run `python run_gui.py`. Automatic recovery is enabled by default.
For an explicit simulation experiment, check **Test mode: simulate one missed
grasp** and use a single-cube command. The test skips the first gripper closure
once; it does not fabricate finger contacts or teleport the cube. The second
attempt is real simulated motion if recovery preparation succeeds.

Observe the recovery events in the output and terminal. Successful recovery
requires a successful retry and independent placement verification.
The latest detailed report is `reports/phase14_latest.json`.

## Benchmark

`python -m scripts.evaluate_phase14 --seeds 12 42 99`

Each seed tests normal execution, an injected missed grasp with recovery enabled,
and the same injected fault with recovery disabled. A disabled-recovery trial
passes only when the injected fault is recorded and execution stops without a
retry. Its robot execution is deliberately unsuccessful. The benchmark records
scenario pass rate separately from execution success counts. Results are saved
to `reports/phase14_benchmark.json`.

The update installer runs 71 dependency-light regression tests and checks
Python syntax; the actual PyBullet benchmark must be run locally.
