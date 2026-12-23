"""Industrial simulation workflow and reproducible benchmark CLI."""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path
from .core import (KIT, PLC, atomic_json, expert_destination, make_row,
    predict_policy, summarize, train_policy, work_order, parse_instruction)

def execute(seed, count, mission, rate, gui=False, weights=None, policy=None,
            telemetry=None, hold_seconds=0):
    from simvla.config import SimConfig
    from .workcell import Workcell, IndustrialController
    items=work_order(seed,count,mission,rate)
    rows=[make_row(part) for part in items]
    plc=PLC()
    counts={"accept":0,"reject":0}
    model=None
    if weights is not None:
        if not Path(weights).is_file(): raise FileNotFoundError(weights)
        from ultralytics import YOLO
        model=YOLO(str(weights))
    start=time.perf_counter()
    env=Workcell(SimConfig(gui=gui,camera_width=640,camera_height=480),seed)
    error=None
    def publish():
        if telemetry:
            atomic_json(telemetry,{"schema":1,"seed":seed,"state":plc.state,
                "joint_names":[f"panda_joint{i}" for i in range(1,8)],
                "joint_positions_rad":[float(x) for x in env.arm.get_joint_positions()],
                "processed":sum(r["verified"] for r in rows),"requested":count,
                "accept":counts["accept"],"reject":counts["reject"],
                "simulation_seconds":env.steps*env.config.time_step,
                "timestamp_unix":time.time(),"simulation_only":True})
    try:
        with env:
            controller=IndustrialController(env)
            for part,row in zip(items,rows):
                t=time.perf_counter()
                try:
                    plc.change("FEEDING"); publish()
                    env.spawn(part); env.index(part.name)
                    plc.change("INSPECTING"); publish()
                    obs,_,_=env.inspect(part.name,model)
                    row.update(predicted_kind=obs["kind"],height_m=obs["height_m"],observation=obs)
                    decision=expert_destination(obs["height_m"]) if policy is None else predict_policy(policy,obs["height_m"])
                    row["decision"]=decision
                    plc.change("PICKING"); publish()
                    controller.transfer(part.name,obs,decision,counts[decision])
                    plc.change("VERIFYING"); publish()
                    row["actual_bin"]=env.actual_bin(part.name)
                    row["verified"]=row["actual_bin"]==decision
                    if not row["verified"]: raise RuntimeError("Placement not verified.")
                    row["message"]="Contact-confirmed grasp; settled placement checked."
                    counts[decision]+=1
                    row["cycle_seconds"]=round(time.perf_counter()-t,3)
                    plc.change("IDLE"); publish()
                    print(f"{part.name}: {obs['kind']} -> {decision} | verified | expected {row['expected_bin']}",flush=True)
                except Exception as exc:
                    row["message"]=f"{type(exc).__name__}: {exc}"
                    row["cycle_seconds"]=round(time.perf_counter()-t,3)
                    error=row["message"]
                    if "FAULT" in plc.allowed[plc.state]: plc.change("FAULT")
                    print(f"FAULT: {row['message']}",flush=True)
                    # No blind recovery: hold measured joints, keep grasp if held,
                    # stop the simulation mission and require a new scene.
                    env.arm.set_joint_targets(env.arm.get_joint_positions())
                    publish()
                    break
            # Re-evaluate every part at the END, not just after its movement.
            for part,row in zip(items,rows):
                if part.name in env.bodies:
                    actual=env.actual_bin(part.name)
                    row["actual_bin"]=actual
                    row["verified"]=bool(row["verified"] and actual==row["decision"])
            if plc.state=="IDLE": plc.change("COMPLETE")
            for dest in counts:
                counts[dest]=sum(r["verified"] and r["actual_bin"]==dest for r in rows)
            publish()
            finished=time.perf_counter()-start
            kpi=summarize(rows,count,finished,env.contact_events)
            kit_counts={k:sum(r["kind"]==k and r["verified"] and r["actual_bin"]=="accept" for r in rows) for k in KIT}
            success=(kpi["correctly_sorted"]==count and kpi["unintended_contact_events"]==0
                     and kpi["classification_accuracy"]==1.0 and error is None and (mission!="kit" or kit_counts==KIT))
            report={"version":"5.0","phase":30,"simulation_only":True,
                    "seed":seed,"mission":mission,"defect_rate":rate,"success":success,
                    "policy_mode":"expert" if policy is None else "learned",
                    "detector":"synthetic RGB class + simulator mask/depth" if model is None else "YOLO RGB + simulator mask/depth",
                    "plc_state":plc.state,"state_history":plc.history,"error":error,"kpi":kpi,
                    "kit_target":KIT if mission=="kit" else None,"kit_verified_counts":kit_counts if mission=="kit" else None,
                    "results":rows,"limitations":["Indexed velocity-driven feeder, not a physical belt model",
                        "Primitive industrial surrogates, not CAD parts","Synthetic oversized height defect only",
                        "Simulator segmentation assists localization","No hardware safety or production qualification"]}
            if gui and hold_seconds>0:
                print(f"Mission ended. Window stays open for {hold_seconds:g}s.",flush=True)
                time.sleep(min(hold_seconds,30))
            return report
    finally:
        # Workcell context normally disconnects; also close a failed connect.
        env.disconnect()

def cli(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--seeds",type=int,nargs="+")
    parser.add_argument("--parts",type=int,default=4)
    parser.add_argument("--mission",choices=("sort","kit"),default="sort")
    parser.add_argument("--instruction",help="Documented natural-language production order")
    parser.add_argument("--defect-rate",type=float,default=.25)
    parser.add_argument("--gui",action="store_true")
    parser.add_argument("--hold",type=float,default=6)
    parser.add_argument("--weights",type=Path)
    parser.add_argument("--policy",type=Path)
    parser.add_argument("--output",type=Path,default=Path("reports/industrial_latest.json"))
    parser.add_argument("--telemetry",type=Path,default=Path("reports/industrial_telemetry.json"))
    parser.add_argument("--train-from",type=Path,help="Train high-level imitation policy from benchmark report")
    parser.add_argument("--model-output",type=Path,default=Path("models/industrial_sort_policy.json"))
    args=parser.parse_args(argv)
    if args.train_from:
        data=json.loads(args.train_from.read_text(encoding="utf-8"))
        model,metrics=train_policy(data["runs"])
        atomic_json(args.model_output,model)
        atomic_json(args.model_output.with_suffix(".metrics.json"),metrics)
        print(json.dumps(metrics,indent=2))
        return 0
    policy=json.loads(args.policy.read_text(encoding="utf-8")) if args.policy else None
    seeds=args.seeds or [args.seed]
    if len(seeds)>100 or len(set(seeds))!=len(seeds):
        parser.error("Use 1–100 distinct seeds.")
    if policy and any(s in policy.get("training_seeds",[]) for s in seeds):
        parser.error("Learned-policy evaluation must use seeds not in the training split.")
    if args.instruction:
        try:args.mission=parse_instruction(args.instruction)
        except ValueError as exc:parser.error(str(exc))
    count=6 if args.mission=="kit" else args.parts
    if not 1<=count<=8 or not 0<=args.defect_rate<=1:
        parser.error("parts must be 1–8, defect rate 0–1")
    runs=[]
    for seed in seeds:
        print(f"Industrial simulation | seed={seed} | {args.mission}",flush=True)
        try:
            report=execute(seed,count,args.mission,args.defect_rate,args.gui,args.weights,policy,args.telemetry,args.hold)
        except Exception as exc:
            # Infrastructure failure is reported as failure, not a synthetic pass.
            print(f"ERROR: {type(exc).__name__}: {exc}",flush=True)
            report={"seed":seed,"mission":args.mission,"success":False,
                    "policy_mode":"expert" if policy is None else "learned",
                    "error":f"{type(exc).__name__}: {exc}","results":[],"kpi":None}
        runs.append(report)
        if args.seeds:
            aggregate={"version":"5.0","simulation_only":True,"runs":runs,
                "successful_runs":sum(r["success"] for r in runs),
                "requested_runs":len(seeds),
                "correctly_sorted":sum((r.get("kpi") or {}).get("correctly_sorted",0) for r in runs),
                "requested_parts":len(seeds)*count}
            atomic_json(args.output,aggregate)
        else:
            atomic_json(args.output,report)
        print(json.dumps(report.get("kpi") or {"error":report.get("error")},indent=2),flush=True)
    print(f"Report saved: {args.output}",flush=True)
    return 0 if all(r["success"] for r in runs) else 1
