"""Collect verified expert demonstrations, fit kNN, and score held-out scenes."""
import argparse
import json
from pathlib import Path
from simvla.advanced.learning import train,heldout_accuracy
from simvla.planning.phase8_planner import build_phase8_plan
from simvla.scene_layout import MAX_SEED

DEFAULT_COMMANDS=("Put all four cubes in the red container.",
                  "Put the red and green cubes in the blue container and the remaining cubes in the red container.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds",type=int,nargs="+",default=[1,2,3,4,5,12,42,99])
    p.add_argument("--output",type=Path,default=Path("reports/phase19_learning.json"))
    p.add_argument("--model",type=Path,default=Path("models/phase19_knn.json"))
    p.add_argument("--k",type=int,default=5)
    args=p.parse_args()
    if len(set(args.seeds))<3 or any(not 0<=s<=MAX_SEED for s in args.seeds):
        p.error("Use at least three distinct valid seeds.")
    seeds=list(dict.fromkeys(args.seeds))
    holdout=set(seeds[-max(1,len(seeds)//3):])
    from simvla.config import SimConfig
    from simvla.sim import SimulationEnvironment
    from simvla.perception import VisionGuidedController
    from simvla.advanced.executor import adaptive_execute
    train_groups, test_groups, rows=[],[],[]
    with SimulationEnvironment(SimConfig(gui=False)) as env:
        for seed in seeds:
            for command in DEFAULT_COMMANDS:
                print(f"Collecting seed {seed}: {command}",flush=True)
                env.reset(randomize_cubes=True,seed=seed)
                plan=build_phase8_plan(command)
                row=adaptive_execute(plan,env,VisionGuidedController(env),
                                     allow_reorder=True,collect=True)
                row.update(seed=seed,instruction=command,split="test" if seed in holdout else "train")
                rows.append(row)
                if row["success"]:
                    (test_groups if seed in holdout else train_groups).extend(row["demonstrations"])
                print(f"  Verified {row['completed_steps']}/{row['total_steps']}",flush=True)
    payload={"phase":19,"train_seeds":[s for s in seeds if s not in holdout],"test_seeds":sorted(holdout),
             "runs":rows,"train_decisions":len(train_groups),"heldout_decisions":len(test_groups),
             "trained":False}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    try:
        model=train(train_groups,args.k)
        payload["heldout_next_action"]=heldout_accuracy(model,test_groups)
        args.model.parent.mkdir(parents=True,exist_ok=True)
        args.model.write_text(json.dumps(model,indent=2),encoding="utf-8")
        payload["trained"]=True
        print("Saved learned ordering model:",args.model)
    except ValueError as exc:
        payload["error"]=str(exc)
        print("Training not completed:",exc)
    args.output.write_text(json.dumps(payload,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in payload.items() if k!="runs"},indent=2))
    return 0 if payload["trained"] else 1


if __name__=="__main__":
    raise SystemExit(main())
