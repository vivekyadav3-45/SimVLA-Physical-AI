# SimVLA 32.0 — Phases 201–300 research preview

This is an additive upgrade of 22.1, not a replacement of your working factory or 8.1 gripper repair. Simulation only; never connect to physical hardware. The abstract scheduler local run (2,000 episodes) produced mean peak queue 3.88 vs 3.81 least-loaded baseline; it did not improve on the baseline. The 100 phase numbers are grouped engineering objectives, not 100 individually certified features.

## Install on Windows

Close every SimVLA and PyBullet window. Copy the downloaded **simvla_phase201_to_300.py** next to run_native221.py in your existing project. Do not extract or delete your old project.

```powershell
cd "$env:USERPROFILE\Downloads\SimVLA_LLM"
.\.venv\Scripts\python.exe simvla_phase201_to_300.py
.\.venv\Scripts\python.exe run_native320.py
```

The installer adds files, backs up the existing source, checks compatibility including the 8.1 repair, runs 22.1 and new regression checks, and rolls back newly created files if a check fails. It refuses to overwrite custom files. Requires existing NumPy and Tkinter. PyBullet is required for the new physics runs (not for offline tests). No internet or model download performed by the installer. If your Python or project is in another folder, use that location.

## First session — actual training, one step at a time

1. Open the Robotics Learning Lab, command **sort 4 parts on 2 arms**. Click Validate command. The planner is intentionally constrained, not an LLM. Supported: sort / inspect and sort / classify and sort / quality-check and sort / route N parts/components/cubes/items/workpieces on/using/with/across R arms/robots/panda arms/robotic arms; optional with cart/without cart. R = 2, 4, 6; N = R × 1, 2 or 3. Arbitrary color commands are NOT implemented here.
2. Select 4 demonstration runs. For the first actual test check Interactive PyBullet window and select 1 run to visually confirm. Then uncheck interactive and collect 4–10 runs for speed. Different random seeds change paint colors, part labels and processing order. The original 22.1 placement and collision guards remain in the new worker.
3. Click **Collect expert demonstrations**. Check Training & evaluation log for COMPLETE and actual counts. If a failure happens, retain it; open the results folder, inspect result.json and send log to the assistant. No false success or automatic retry.
4. Click **Train routing policy**. This performs actual gradient descent on the expert's masked RGB features; it fits a binary logistic model. Only correctly verified placements become training examples. Seed-level train/test splitting prevents frames from the same seed leaking across sets. If you lack both labels or enough seeds, collect additional runs. The held-out accuracy is saved in router.json; DO NOT call this a physical grasp success rate.
5. Click **Test learned policy in physics** with 1 or 2 demonstration runs. The trained model recommends accept/reject and only executes when confidence ≥ 0.65 and the existing rule-based inspection agrees. Disagreement stops the run. This does not replace the grasp controller. For a fair matched comparison, click **Paired physics benchmark** (two fresh seeds for each policy; runs may take minutes).
6. Click **Train offline joint imitation**. Ridge regression predicts actual expert joint target deltas from logged current joints, object location, destination and phase. It evaluates held-out joint MAE against zero-delta baseline. It is intentionally NOT used for moving a robot. It is not end-to-end behavior cloning from raw camera pixels.
7. Click **Train Panda reach RL** only after previous tests pass. Experimental isolated Panda joint-space learner for two joints; Q table uses measured angles and physical steps, reward is distance to joint target, and contacts terminate the episode. It compares 20 unseen joint targets against a greedy baseline. No learned grasp, object placement, or safety guarantee. GUI mode is slower; leave it off for training. The output may show failure; the method and actual results must be validated on your machine.
8. **Train abstract scheduler** is separate Q-learning with simulated two-worker task queues, not physics and not production robot dispatch. Compare against least-loaded baseline; learned model may be worse.
9. **Export LLM instruction dataset** creates 2,000 unique structured command examples by default (up to 10,000 via --count) in instructions.jsonl. This is synthetic language data, not expert trajectories, and is limited by the intentionally small grammar. Optional LoRA below.
10. Keep 22.1 accessible via Open original 22.1 factory.

## CLI commands (optional)
```powershell
.\.venv\Scripts\python.exe training320.py collect reports/training320/demo --command "sort 4 parts on 2 arms" --seeds 6 --start-seed 100
.\.venv\Scripts\python.exe training320.py train reports/training320/demo reports/training320/router.json
.\.venv\Scripts\python.exe training320.py clone reports/training320/demo reports/training320/joint_model.json
.\.venv\Scripts\python.exe training320.py compare reports/training320/paired reports/training320/router.json --seeds 3 --start-seed 99999
.\.venv\Scripts\python.exe reach320.py reports/training320/reach1 --episodes 100
.\.venv\Scripts\python.exe training320.py scheduler reports/training320/scheduler.json
.\.venv\Scripts\python.exe training320.py language-data reports/training320/instructions.jsonl
.\.venv\Scripts\python.exe training320.py benchmark reports/training320
```

Collect runs from different start seeds. Do not train from learned-policy runs. Each collection creates fresh run folders. Benchmark aggregates may include different commands and seeds; only paired comparison is controlled. Failed/stopped runs count in summary. Results are reported, never fabricated.

## Optional pretrained language model LoRA experiment (not installed automatically)
Use a separate Python environment with compatible PyTorch, Transformers and PEFT packages. Obtain a small **local** Hugging Face causal LM directory yourself (license, files, architecture and hardware must be suitable). This code uses local_files_only and trust_remote_code=False. Do not download or execute unknown model code. The script fits LoRA adapters to synthetic grammar examples, validates on held-out combinations and saves evaluation.json. It does not wire generated output to the robot. CPU training can be slow; GPU recommended, use a compatible cloud environment if necessary. Dependency setup and this script's training have NOT been tested here.

```powershell
.\.venv\Scripts\python.exe llm320.py "D:\Models\small-causal-model" reports/training320/instructions.jsonl reports/training320/lora1 --epochs 2
```

Use the Python executable of the environment that has those packages if different. Do not replace the working factory environment for this.

## Output
reports/training320/demonstrations/run_*/: result.json, events.json, live.json, camera.png, joint_trace.jsonl, downsampled RGB/depth-buffer/simulator mask NPZ inspection captures. Camera depth is raw normalized z-buffer, not metres; view/projection matrices recorded. Joint samples are actual positions and commanded targets, not target ground truth from simulation shortcuts. Failed traces remain on disk; the model only uses verified rows (joint imitation requires successful runs).
router.json: trained weights + held-out routing metrics; joint_model.json: offline model; paired_*/comparison.json: matched seed physical results; reach_*/reach_result.json: RL learning curves and validation; scheduler.json: abstract Q table; instructions.jsonl: synthetic command dataset. Saving actual result depends on PyBullet successfully running; no example data intentionally masquerades as real results.

## Phase coverage and limitations
| Group | Included research implementation | Not yet validated / remaining |
|---|---|---|
|201–210|Constrained command parser, count validation, explicit plan, native GUI|Unrestricted language/generation|
|211–220|Real physics dataset hooks, RGB/depth/mask, joints, goals, outcomes|Live capture in this new worker not tested locally|
|221–230|Synthetic text dataset, optional LoRA script with held-out combinations|No pretrained model or completed LLM training|
|231–240|Offline route imitation, joint-delta behavior cloning, metrics|No closed-loop learned joint execution|
|241–250|Experimental PyBullet 2-joint Q-learning and greedy comparison|New physics RL untested; no grasp RL|
|251–260|Independent abstract queue Q-learning; existing sequential multi-arm factory|No simultaneous learned physical scheduling|
|261–270|Learned camera-feature routing under expert guard; command-controlled factory|Not full VLA; no raw image/text-to-motor model|
|271–280|Seed separation, randomized colors/labels/order, fresh-seed tests|No new shapes, open-world or sim-to-real generalization|
|281–290|Existing stop/collision guards, logged failures and fresh-run recovery workflow|No automatic retry or rescue policy|
|291–300|Native learning console, measured reports, paired benchmark, offline regression suite|Full 300-phase completion and Windows live verification pending|

### Verification status
Ten new offline tests plus eight 22.1 regressions pass in the development environment. Synthetic fixtures test math, not real robot performance. New physics execution, reach RL and LoRA were not run in the development environment (packages unavailable); don't claim those results until run on your own machine. GUI import tested, but no interactive Windows GUI test. Prior 22.1 was validated separately; preservation of original source is checked by SHA-256 backup.

No hardware integration, unrestricted natural language, full VLA policy, or production safety certification. A low test score is a real finding, not a reason to alter results.
