"""Physics benchmark for the integrated system; optional learned and VLM tests."""
import argparse
import json
from pathlib import Path
from simvla.scene_layout import MAX_SEED
from simvla.planning.phase8_planner import build_phase8_plan
from simvla.advanced.learning import LearnedOrdering

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds",type=int,nargs="+",default=[12,42,99])
    p.add_argument("--output",type=Path,default=Path("reports/phase20_benchmark.json"))
    p.add_argument("--learned",action="store_true")
    p.add_argument("--model-path",type=Path,default=Path("models/phase19_knn.json"))
    p.add_argument("--vision-model",help="Optional installed local Ollama vision model.")
    args=p.parse_args()
    if any(not 0<=s<=MAX_SEED for s in args.seeds):p.error("Invalid scene seed.")
    policy=LearnedOrdering.load(args.model_path) if args.learned else None
    from simvla.config import SimConfig
    from simvla.sim import SimulationEnvironment
    from simvla.perception import VisionGuidedController,ColorObjectDetector
    from simvla.execution.phase9_executor import execute_phase9_plan
    from simvla.advanced.executor import adaptive_execute
    from simvla.advanced.scene import describe_scene,cube_observations
    from simvla.advanced.multimodal import image_plan
    rows=[]
    with SimulationEnvironment(SimConfig(gui=False)) as env:
        scenarios=[("normal",False,False,False,"Move the red cube into the blue container."),
                   ("adaptive",True,False,False,"Put all four cubes in the red container."),
                   ("temporary_unavailable",True,False,False,"Put all four cubes in the blue container."),
                   ("adaptive_recovery",True,False,True,"Put the red and green cubes in the blue container and the remaining cubes in the red container."),
                   ("static_obstacle",False,True,False,"Move the green cube into the blue container.")]
        if policy:scenarios.append(("learned_ordering",True,False,False,"Put all four cubes in the red container."))
        if args.vision_model:scenarios.append(("vision_model",False,False,False,"Move the yellow cube into the blue container."))
        for seed in args.seeds:
            for name,adaptive,obstacle,inject,command in scenarios:
                print(f"Seed {seed} | {name}",flush=True)
                row={"seed":seed,"scenario":name,"instruction":command,"scenario_pass":False}
                try:
                    env.reset(randomize_cubes=not obstacle,seed=seed if not obstacle else None,obstacle=obstacle)
                    detector=ColorObjectDetector()
                    inventory=describe_scene(env,detector)
                    plan=build_phase8_plan(command)
                    if name=="vision_model":plan=image_plan(command,env.capture(),inventory,args.vision_model)
                    ctrl=VisionGuidedController(env,detector,simulate_missed_grasp=inject)
                    scan_count=[0]
                    def observed(env,detector):
                        current=cube_observations(env,detector)
                        if name=="temporary_unavailable" and scan_count[0]==0:
                            # Explicit planner-level injected missing observation,
                            # not a claim of simulated physical occlusion.
                            current.pop(plan.steps[0].object_color,None)
                        scan_count[0]+=1
                        return current
                    result=(adaptive_execute(plan,env,ctrl,allow_reorder=True,policy=policy if name=="learned_ordering" else None,observe=observed)
                            if adaptive else execute_phase9_plan(plan,env,ctrl).to_dict())
                    routes=getattr(env,"motion_routes",[])
                    detours=sum(r["detour"] and r["success"] for r in routes)
                    recovered=any(r["event"]=="retry_succeeded" for r in result.get("recovery_events",[]))
                    scene_ok=len(inventory["cube_centers_xyz_m"])==4
                    deferred_observation=any(plan.steps[0].step_id in e.get("unavailable",[])
                                             for e in result.get("replanning_events",[]))
                    row.update(result,scene_understanding=inventory,motion_routes=routes,detours=detours,
                               injected_planner_observation=name=="temporary_unavailable",
                               scenario_pass=bool(result["success"] and scene_ok and (not obstacle or detours>0) and (not inject or recovered) and (name!="temporary_unavailable" or deferred_observation)))
                except Exception as exc:row.update(error=f"{type(exc).__name__}: {exc}",success=False)
                rows.append(row)
                print("  "+("PASS" if row["scenario_pass"] else "FAIL / not exercised")+" | "+str(row.get("completed_steps",0))+"/"+str(row.get("total_steps","?")),flush=True)
                summary={"runs":len(rows),"passed":sum(r["scenario_pass"] for r in rows),
                         "executions_successful":sum(bool(r.get("success")) for r in rows),
                         "verified_moves":sum(r.get("completed_steps",0) for r in rows),
                         "total_requested_moves":sum(r.get("total_steps",0) for r in rows)}
                args.output.parent.mkdir(parents=True,exist_ok=True)
                args.output.write_text(json.dumps({"phase":20,"summary":summary,"runs":rows},indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    print("Saved report:",args.output)
    return 0 if all(r["scenario_pass"] for r in rows) else 1

if __name__=="__main__":
    raise SystemExit(main())
