# SimVLA 4.0 — Phases 15–20 integrated simulation milestone

Install the all-in-one update on the working Phase 14 project. No external
dependencies or models are downloaded by the installer. It backs up changed
files and rolls back if its regression checks fail.

## Scope and limitations

| Phase | Implemented |
| --- | --- |
| 15 | Camera-observed dynamic scheduling of approved, explicitly reorderable goals. Already satisfied goals are skipped. A temporarily unobserved goal can become eligible after a new scan. A failed pre-grasp goal may be deferred only after checked withdrawal; it is not endlessly retried. The report stays incomplete if any requested goal is missing. Explicit ordered instructions are never relaxed. |
| 16 | Optional static barrier and AABB tool-centre route checking. If blocked, try a bounded raised path; reject blocked endpoints/routes. Robot/held-object obstacle contacts are checked during simulation. This is conservative Cartesian route approximation, not a fully collision-free articulated-arm plan or a hardware safety guarantee. |
| 17 | Known simulator class/color inventory, camera-derived cube positions, visible RGB-D surface spans and pairwise distances/left-of relations. Box classes use known simulator priors, not arbitrary-object classification or hidden geometry reconstruction. |
| 18 | Opt-in Ollama vision-model adapter sends actual PNG camera pixels and visible inventory to localhost. Requests validated JSON goal proposals; if deterministic grammar succeeds, proposals must match exactly. Every plan requires confirmation. No model is bundled, installed or invoked by the installer. |
| 19 | Supervised k-nearest-neighbor high-level imitation policy, trained on successful camera-observed expert demonstrations collected from actual PyBullet runs. Learns task selection, NOT continuous robot joint trajectories or torques. No model or fabricated trained weights included. Test seeds held out from training; accuracy is reported only for verified collected decisions and failed collection runs remain in the report. |
| 20 | Tkinter integrated mission panel, scene inventory, execution logs, verified-move/recovery/replanning/detour counters, benchmark, training CLI and documentation. |

Phases 11–14 are retained. The project remains a simulated four-cube,
two-container tabletop. It is not an end-to-end pretrained VLA foundation
model, a real-world autonomous robot, or a safety-certified system.

## Start

Close the running GUI and PyBullet. Install:

    python simvla_phase15_to_20.py

Start the GUI:

    python run_gui.py

Try the default red-cube task first. Check **Allow dynamic reordering of
independent tasks**, then try:

    Put all four cubes in the red container.

The system reobserves and chooses a visible pending target. If a goal cannot
be completed, the result remains incomplete. Do not use reordering for tasks
that include a specified order, such as "then" or "first".

To test obstacle routing, enable **Add static obstacle**, turn off random
layouts, and enter:

    Move the green cube into the blue container.

If no checked route can be completed, the controller returns failure rather
than claiming success or blindly retrying. The route log is recorded in
reports/phase20_latest.json. Use Preview scene to see the scene inventory.
The latest report includes the original plan and verification results.

## Benchmark (real simulation, standard mode)

    python -m scripts.evaluate_phase20 --seeds 12 42 99

Five trials for each seed: normal, adaptive, temporary-unavailable observation
(explicitly injected at the planner for the first scan), adaptive missed-grasp
recovery, and a fixed static-obstacle scene. The obstacle trial passes only if
placement is verified AND a detour completed. A failed or unexercised scenario
is a failure, not a success. The fixed obstacle scene repeats across seed
groups; it is not three independent randomized obstacle layouts.

Results: reports/phase20_benchmark.json. The previous Phase 14 evaluator can
still be run independently.

## Optional local multimodal model (Phase 18)

Use a model already installed in Ollama that supports images, as shown by
your local Ollama model list. Start Ollama if needed. In the GUI select
**Local vision model** and enter the exact installed model tag. Review the
proposed plan; unsupported or unobserved goals are rejected. Use Standard
mode for Phase 13 spatial commands.

Optional physics benchmark:

    python -m scripts.evaluate_phase20 --seeds 12 --vision-model YOUR_INSTALLED_VISION_MODEL

Model output can be incorrect; the user must review it. No external provider
or remote endpoint is contacted by the new adapter.

## Optional imitation learning (Phase 19)

    python -m scripts.phase19_learning --seeds 1 2 3 4 5 12 42 99

This may take several minutes or longer. Training uses verified multi-cube
expert decisions and holds out the last third of distinct seeds. It writes
models/phase19_knn.json and reports/phase19_learning.json. If no sufficient
successful demonstrations are collected, training fails explicitly.

Then test on different seeds:

    python -m scripts.evaluate_phase20 --seeds 101 102 103 --learned

In the GUI enable both **Allow dynamic reordering** and **Use trained ordering
model**. The model chooses among currently visible, user-approved goals only.
The physical pick/place controller and independent final verification stay
in control. No claim of generalization is made until the new benchmark runs.

## Validation

Offline installer runs the Phase 11–14 regressions, new Phase 15–20 unit tests,
and Python compilation. Real physics, actual local model quality, learned
policy quality and GUI rendering require validation on the user's computer.
