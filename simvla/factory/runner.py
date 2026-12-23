"""Factory coordinator. Each worker owns a separate simulated robot; parent owns MES."""
from __future__ import annotations
import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
import json
import math
import time
import uuid
from pathlib import Path
from simvla.industrial.core import KINDS, atomic_json as _atomic_json, make_row
from .core import Order, allocate, aggregate, maintenance, track_velocity, select_bin_target, LABELS
from .mes import MES

def atomic_json(path,value):
    # Windows can temporarily deny os.replace while Tk's reader has a file open.
    # Retry boundedly; permanent I/O errors remain visible.
    for attempt in range(8):
        try:
            return _atomic_json(path,value)
        except PermissionError:
            if attempt==7:raise
            time.sleep(.025*(attempt+1))

LIMITATIONS=[
    "Velocity-driven multi-part feeder pauses at optical pickup gate; no moving grasp.",
    "RGB-D localization and detection association use simulator instance masks.",
    "Bin picking uses separated random parts, not clutter piles.",
    "CNC fixture load, interlocked dwell and unload; no cutting simulation.",
    "Parallel cells use isolated physics clients, not collaborative arm motion.",
    "Maintenance is a simulated motor torque anomaly/trend indicator, not remaining useful life.",
    "Local SQLite MES and live state mirror; no real PLC/MES or machine connection.",
    "Receiving tray rolling friction and part damping are simulation-tuned, not measured material coefficients.",
    "No trained YOLO weights or hardware safety qualification included."
]

def failure(cell,parts,exc):
    return {"cell":cell,"success":False,"error":str(exc),"rows":[make_row(p) for p in parts],
            "contacts":0,"elapsed_s":0.,"stopped":False}

def run_cell(cell,parts,order,weights,session,history,gui,hold,stop):
    rows={part.name:make_row(part) for part in parts}
    result={"cell":cell,"success":False,"error":None,"rows":list(rows.values()),
            "contacts":0,"elapsed_s":0.,"stopped":False}
    start=time.perf_counter();env=None;connected=False;active=None
    path=session/(cell+".json")
    def publish(state,extra=None):
        info={"cell":cell,"state":state,"timestamp_unix":time.time(),"mode":order.mode,"simulation_only":True,
              "requested":len(parts),"verified":sum(bool(r["verified"]) for r in rows.values()),"extra":extra or {}}
        if env is not None and connected:
            info.update(env.twin(list(rows),state,extra))
        atomic_json(path,info)
    def check():
        if stop.exists():raise RuntimeError("Operator stop requested.")
    try:
        check();publish("CONNECTING")
        from simvla.config import SimConfig
        from .workcell import FactoryCell,FactoryController,FIXTURE_Z,SOURCE_Z
        from .vision import inspect_many
        model=None
        if weights is not None:
            from ultralytics import YOLO
            model=YOLO(str(weights))
            names=model.names
            actual=set(names.values() if isinstance(names,dict) else names)
            if actual!=set(LABELS):raise ValueError("YOLO weights must contain exactly the eight documented labels.")
        env=FactoryCell(SimConfig(gui=gui,camera_width=640,camera_height=480),
                        order.seed+(0 if cell=="cell_A" else 10007),order.mode,order.speed)
        env.cancel_path=stop;env.connect();connected=True
        controller=FactoryController(env)
        pending=deque(parts);queue=[];counts={"accept":0,"reject":0}
        while pending or queue:
            check();t=time.perf_counter();env.torque_samples.clear();active=None
            if order.mode=="bin":
                if not queue:
                    batch=[pending.popleft() for _ in range(min(4,len(pending)))]
                    env.bin_batch(batch);queue=[p.name for p in batch]
                publish("BIN_INSPECTION")
                seen,errors=inspect_many(env,queue,base_z=SOURCE_Z,model=model)
                if errors:raise RuntimeError(f"Bin perception incomplete: {errors}")
                active=select_bin_target(seen);obs=seen[active]
            else:
                while pending and len(queue) < (1 if order.mode == "conveyor" else 2):
                    part=pending.popleft()
                    env.spawn_at(part,.43+env.rng.uniform(-.006,.006),-.11 if not queue else -.20)
                    queue.append(part.name)
                publish("BELT_FEEDING")
                def tracking(tracks):
                    estimates={n:track_velocity(samples) for n,samples in tracks.items()}
                    publish("TRACKING",{"velocity_m_s":estimates,"tracked_samples":{n:len(s) for n,s in tracks.items()}})
                active,tracks=env.feed(queue,tracking)
                rows[active]["belt_velocity_m_s"]=track_velocity(tracks[active])
                rows[active]["tracking_samples"]=len(tracks[active])
                publish("MULTI_CAMERA_INSPECTION",{"part":active})
                seen,errors=inspect_many(env,[active],model=model)
                if errors:raise RuntimeError(f"Part inspection failed: {errors}")
                obs=seen[active]
            row=rows[active]
            row.update(predicted_kind=obs["kind"],height_m=obs["height_m"],decision=obs["quality"],observation=obs,
                       cnc_cycle_verified=False)
            dest=row["decision"]
            if order.mode=="cnc" and dest=="accept":
                publish("CNC_LOAD",{"part":active})
                controller.load_fixture(active,obs)
                publish("CNC_FIXTURE_VERIFIED",{"part":active})
                controller.machine_cycle(active)
                publish("CNC_CYCLE_COMPLETE",{"part":active})
                seen,errors=inspect_many(env,[active],base_z=FIXTURE_Z,model=model)
                if errors:raise RuntimeError(f"Fixture perception failed: {errors}")
                fixture_obs=seen[active]
                if fixture_obs["kind"]!=obs["kind"] or fixture_obs["quality"]!=dest:
                    raise RuntimeError("Fixture part reinspection disagreement.")
                row["fixture_observation"]=fixture_obs
                obs=fixture_obs
            publish("PICK_AND_PLACE",{"part":active,"destination":dest})
            controller.transfer(active,obs,dest,counts[dest])
            row["actual_bin"]=env.actual_bin(active)
            row["verified"]=row["actual_bin"]==dest
            if not row["verified"]:raise RuntimeError("Placement not verified.")
            if order.mode=="cnc" and dest=="accept":row["cnc_cycle_verified"]=True
            queue.remove(active);counts[dest]+=1
            row["cycle_seconds"]=round(time.perf_counter()-t,3)
            if env.torque_samples:
                rms=math.sqrt(sum(env.torque_samples)/len(env.torque_samples))
                row["motor_effort_rms_nm"]=rms
                row["maintenance"]=maintenance(history.get(row["kind"],[]),rms)
            row["message"]="Contact-confirmed handling and settled final placement checked."
            print(f"{cell} | {active} | {row['predicted_kind']} | {dest} | verified",flush=True)
            publish("PLACEMENT_VERIFIED",{"part":active})
        check()
    except Exception as exc:
        result["error"]=f"{type(exc).__name__}: {exc}"
        result["stopped"]=stop.exists()
        if active in rows:rows[active]["message"]=result["error"]
        print(f"{cell} | {'STOPPED' if result['stopped'] else 'FAULT'} | {result['error']}",flush=True)
        if connected:
            try:env.arm.set_joint_targets(env.arm.get_joint_positions())
            except Exception:pass
    finally:
        if connected:
            try:
                for name,row in rows.items():
                    if name in env.bodies:
                        row["actual_bin"]=env.actual_bin(name)
                        row["placement_diagnostics"]=env.placement_diagnostics(name)
                        row["verified"]=bool(row["verified"] and row["actual_bin"]==row["decision"])
                result["contacts"]=env.contact_events
            except Exception as exc:
                result["error"]=result["error"] or f"Final verification failed: {exc}"
                for row in rows.values():row["verified"]=False
        result["success"]=not result["error"] and result["contacts"]==0 and all(
            r["verified"] and r["predicted_kind"]==r["kind"] and r["actual_bin"]==r["expected_bin"] and
            (order.mode!="cnc" or r["expected_bin"]=="reject" or r.get("cnc_cycle_verified")) for r in rows.values())
        result["elapsed_s"]=round(time.perf_counter()-start,3)
        try:publish("COMPLETE" if result["success"] else "STOPPED" if result["stopped"] else "FAULT",{"error":result["error"]})
        except Exception as exc:
            result["error"]=result["error"] or f"Telemetry failure: {exc}";result["success"]=False
        if connected and gui and hold>0 and not stop.exists():
            print(f"{cell} | simulation window remains open for up to {hold:g}s",flush=True)
            until=time.monotonic()+hold
            while time.monotonic()<until and not stop.exists():time.sleep(.1)
        if env is not None:
            try:env.disconnect()
            except Exception:pass
    return result

def run_order(order,db_path,session,output,gui=False,weights=None,hold=0,stop_file=None):
    allocation=allocate(order)
    if gui and order.cells!=1:raise ValueError("GUI supported only for one cell; two cells run headless.")
    session=Path(session);session.mkdir(parents=True,exist_ok=True)
    stop=Path(stop_file) if stop_file else session/"stop.request"
    start=time.perf_counter();results=[]
    with MES(db_path) as mes:
        oid=mes.start(order,allocation)
        def status(state,summary=None):
            atomic_json(session/"status.json",{"order_id":oid,"state":state,"order":asdict(order),"summary":summary,
                                              "cells":list(allocation),"timestamp_unix":time.time()})
        try:
            status("RUNNING")
            args={}
            for cell,parts in allocation.items():
                mes.running(oid,cell)
                history={k:mes.history(order.mode,cell,k) for k in KINDS}
                args[cell]=(cell,parts,order,weights,session,history,gui,hold,stop)
            if order.cells==1:
                results=[run_cell(*next(iter(args.values())))]
            else:
                with ProcessPoolExecutor(max_workers=2) as executor:
                    futures={executor.submit(run_cell,*arg):cell for cell,arg in args.items()}
                    for future in as_completed(futures):
                        cell=futures[future]
                        try:r=future.result()
                        except Exception as exc:r=failure(cell,allocation[cell],exc)
                        results.append(r)
            for r in results:mes.finish_job(oid,r["cell"],r)
            summary=aggregate(order,results)
            summary["elapsed_wall_s"]=round(time.perf_counter()-start,3)
            summary["parts_per_minute"]=60*summary["verified"]/max(summary["elapsed_wall_s"],.001)
            stopped=stop.exists() and not summary["success"]
            if stopped:mes.abort(oid,"Operator stop",summary);state="ABORTED"
            else:state=mes.finish(oid,summary)
        except BaseException as exc:
            mes.abort(oid,str(exc));status("ABORTED")
            raise
        report={"version":"6.2","phase":40,"simulation_only":True,"order_id":oid,"state":state,
                "order":asdict(order),"kpi":summary,"cells":results,"success":summary["success"],
                "detector":"YOLO + RGB-D + simulator mask" if weights else "synthetic RGB + RGB-D + simulator mask",
                "limitations":LIMITATIONS}
        atomic_json(output,report);atomic_json(session/"report.json",report);status(state,summary)
        print(json.dumps(summary,indent=2),flush=True)
        print(f"Factory report: {output}\nMES order: {oid} ({state})",flush=True)
        return report

def cli(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("conveyor","bin","cnc"),default="conveyor")
    p.add_argument("--seed",type=int,default=42);p.add_argument("--seeds",type=int,nargs="+")
    p.add_argument("--parts",type=int,default=1);p.add_argument("--defect-rate",type=float,default=.25)
    p.add_argument("--cells",type=int,default=1);p.add_argument("--speed",type=float,default=.10)
    p.add_argument("--gui",action="store_true");p.add_argument("--hold",type=float,default=8)
    p.add_argument("--weights",type=Path);p.add_argument("--db",type=Path,default=Path("reports/factory_mes.sqlite3"))
    p.add_argument("--output",type=Path,default=Path("reports/factory_latest.json"))
    p.add_argument("--session-dir",type=Path);p.add_argument("--stop-file",type=Path)
    p.add_argument("--history",action="store_true")
    a=p.parse_args(argv)
    if a.history:
        with MES(a.db) as mes:print(json.dumps(mes.recent(),indent=2))
        return 0
    seeds=a.seeds or [a.seed]
    if not 1<=len(seeds)<=50 or len(set(seeds))!=len(seeds):p.error("Use 1–50 unique seeds.")
    if a.gui and (a.cells!=1 or len(seeds)!=1):p.error("GUI requires one cell and one seed.")
    if not math.isfinite(a.hold) or not 0<=a.hold<=30:p.error("hold must be 0–30 seconds.")
    if a.weights is not None and not a.weights.is_file():p.error("Weights file not found.")
    session=(a.session_dir or Path("reports/factory_live")/uuid.uuid4().hex).resolve()
    if (session/"status.json").exists():p.error("Session directory must be new.")
    reports=[]
    try:
        for seed in seeds:
            order=Order(seed,a.parts,a.defect_rate,a.mode,a.cells,a.speed).validate()
            path=session if not a.seeds else session/f"seed_{seed}"
            report=run_order(order,a.db,path,a.output if not a.seeds else path/"report.json",
                             a.gui,a.weights,a.hold,a.stop_file)
            reports.append(report)
            if a.seeds:
                atomic_json(a.output,{"version":"6.2","simulation_only":True,"requested_runs":len(seeds),
                    "successful_runs":sum(r["success"] for r in reports),"runs":reports})
            if report["state"]=="ABORTED":break
    except KeyboardInterrupt:
        print("Interrupted; review MES before rerunning.",flush=True);return 130
    except Exception as exc:
        print(f"Factory error: {exc}",flush=True);return 1
    return 0 if len(reports)==len(seeds) and all(r["success"] for r in reports) else 1
