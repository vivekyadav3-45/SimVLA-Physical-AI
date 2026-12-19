"""Phase 15: reobserve and revise unordered plans without changing task goals."""
from dataclasses import asdict
from datetime import datetime, timezone
import re
from simvla.execution.verified_adapter import VerifiedPhase4Adapter
from simvla.planning.phase8_planner import validate_phase8_plan
from simvla.verification.scene_verifier import verify_object_in_container
from simvla.advanced.scene import cube_observations
from simvla.advanced.learning import candidate_group, features

# An explicit order is never relaxed. A reorderable request also requires
# the operator's opt-in; spatial targets remain those selected initially.
ORDER_WORDS=re.compile(r"\b(then|before|after|first|second|third|fourth|finally|next|last|followed|sequentially|order|one by one)\b|;",re.I)


def unordered_allowed(plan):
    return not ORDER_WORDS.search(plan.source_text)


def adaptive_execute(plan,env,controller,*,allow_reorder=False,policy=None,
                     collect=False,adapter_factory=VerifiedPhase4Adapter,observe=cube_observations):
    validate_phase8_plan(plan)
    if allow_reorder and not unordered_allowed(plan):
        raise ValueError("Explicit task order cannot be changed. Disable dynamic reordering.")
    if policy is not None and not allow_reorder:
        raise ValueError("Learned ordering requires explicit permission to reorder independent goals.")
    started=datetime.now(timezone.utc).isoformat()
    controller.configure_plan(plan)
    adapter=adapter_factory(env,controller)
    pending=list(plan.steps)
    results={}
    decisions=[]
    demonstrations=[]
    stopped=False
    # At most one controller call per goal; Phase 14 handles its own retry.
    # Never move a goal selected by a new model response during execution.
    while pending:
        already=[]
        for step in pending:
            check=verify_object_in_container(env,step.object_color,step.destination_color)
            if check.verified:
                already.append(step)
                results[step.step_id]={"step_id":step.step_id,"object_color":step.object_color,
                    "destination_color":step.destination_color,"status":"already_satisfied",
                    "success":True,"message":check.reason}
                # In ordered mode don't skip ahead of a prerequisite.
                if not allow_reorder:
                    break
            elif not allow_reorder:
                break
        for step in already:
            pending.remove(step)
        if not pending:
            break
        if not allow_reorder and already:
            continue
        centers=observe(env,controller.detector) if (allow_reorder or collect) else {}
        eligible=[step for step in pending if step.object_color in centers and
                  step.destination_color+"_container" in env.bodies] if allow_reorder else [pending[0]]
        if not eligible:
            decisions.append({"event":"no_visible_goals","pending":[s.step_id for s in pending]})
            break
        # Geometry for known static containers/base is allowed; cube features
        # come exclusively from fresh camera observations.
        pairs=[]
        if allow_reorder or collect:
            for step in pending:
                if step.object_color in centers and step.destination_color+"_container" in env.bodies:
                    vector=features(step,centers,env.get_position(step.destination_color+"_container")[:2],
                                    env.arm.base_position[:2],len(pending))
                    pairs.append((step,vector))
        if allow_reorder:
            if policy is None:
                selected=min(pairs,key=lambda item:(item[1][3],item[0].task_index))[0]
            else:
                selected=max(pairs,key=lambda item:(policy.score(item[1]),-item[0].task_index))[0]
        else:
            selected=pending[0]
        decisions.append({"event":"replan" if allow_reorder else "ordered_step",
                          "selected":selected.step_id,
                          "visible_candidates":[s.step_id for s in eligible],
                          "unavailable":[s.step_id for s in pending if s not in eligible],
                          "pending":[s.step_id for s in pending],
                          "policy":"learned_knn" if policy else "nearest_visible" if allow_reorder else "requested_order"})
        pending.remove(selected)
        item={"step_id":selected.step_id,"object_color":selected.object_color,
              "destination_color":selected.destination_color,"success":False}
        failure=None
        try:
            report=adapter.execute_pick_and_place(selected.object_color,selected.destination_color)
            failure=getattr(report,"failure_code",None)
            ok=bool(report.success)
            message=str(report.message)
        except Exception as exc:
            ok=False
            failure="runtime_fault"
            message=f"{type(exc).__name__}: {exc}"
        check=verify_object_in_container(env,selected.object_color,selected.destination_color)
        # A runtime/motion fault must never get reconciled as success.
        ok=check.verified and (ok or failure=="placement_not_verified")
        item.update({"success":ok,"status":"completed" if ok else "failed",
                     "failure_code":failure,"message":message+"; "+check.reason})
        results[selected.step_id]=item
        if ok:
            if collect and any(step==selected for step,_ in pairs):
                demonstrations.append(candidate_group(pairs,selected.step_id))
            continue
        # Replanning on an unresolved pre-grasp fault only, with confirmed
        # withdrawal. Never retry the failed cube here or after another move.
        if allow_reorder and failure in ("vision_missing","grasp_missed") and pending:
            try:
                prep=controller._prepare_retry(selected.object_color,failure)
            except Exception as exc:
                decisions.append({"event":"replan_preparation_failed","message":str(exc)})
                stopped=True
                break
            decisions.append({"event":"deferred_failed_goal" if prep.success else "replan_preparation_failed",
                              "step_id":selected.step_id,"message":prep.message})
            if prep.success:
                continue
        stopped=True
        break
    for step in plan.steps:
        if step.step_id not in results:
            results[step.step_id]={"step_id":step.step_id,"object_color":step.object_color,
                "destination_color":step.destination_color,"status":"not_attempted","success":False,
                "message":"Unavailable or blocked by a stopped execution."}
        item=results[step.step_id]
        if item["success"]:
            final=verify_object_in_container(env,step.object_color,step.destination_color)
            if not final.verified:
                item.update(success=False,status="final_verification_failed",message=final.reason)
    ordered=[results[s.step_id] for s in plan.steps]
    completed=sum(r["success"] for r in ordered)
    success=completed==len(plan.steps)
    return {"phase":15,"success":success,"completed_steps":completed,"total_steps":len(plan.steps),
            "stopped_early":stopped or bool(pending),"started_at":started,
            "finished_at":datetime.now(timezone.utc).isoformat(),"results":ordered,
            "replanning_events":decisions,"recovery_events":list(controller.recovery_events),
            "visibility_observations":list(controller.visibility_observations),
            # Never train on an unsuccessful overall task sequence.
            "demonstrations":demonstrations if success and collect else []}
