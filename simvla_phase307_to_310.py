"""SimVLA 33.0 research preview — additive, simulation-only final milestone.
Place beside robot323.py and run_native324.py. No installation or model changes.
Run --self-test using either environment; --benchmark with .venv;
--language-benchmark or the native GUI with .llmvenv.
"""
import argparse
import importlib
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports/training330"
ROUTER = ROOT / "reports/training320/router.json"
PYTHON = ROOT / ".venv/Scripts/python.exe"
FIELDS = {"intent", "parts", "robots", "cycles", "cart"}
WORDS = dict(two=2, four=4, six=6, eight=8, twelve=12, eighteen=18)
N = r"(?:[0-9]{1,3}|two|four|six|eight|twelve|eighteen)"
ITEM = r"(?:parts|components|cubes|items|objects|workpieces)"
ARM = r"(?:arms|robots|robotic arms|panda robots|panda arms)"
CART = r"(?P<suffix> with cart| without cart| and use the cart| without a cart)?"
PATTERNS = [
    (rf"sort (?P<n>{N}) {ITEM} (?:on|using|with|across) (?P<r>{N}) {ARM}{CART}", False),
    (rf"(?:please )?use (?P<r>{N}) {ARM} to sort (?P<n>{N}) {ITEM}{CART}", False),
    (rf"(?:please )?assign (?:a team of )?(?P<r>{N}) {ARM} to sort (?P<n>{N}) {ITEM}{CART}", False),
    (rf"use the cart while (?P<r>{N}) {ARM} sort (?P<n>{N}) {ITEM}", True),
    (rf"without a cart, have (?P<r>{N}) {ARM} sort (?P<n>{N}) {ITEM}", False),
    (rf"with the help of the cart, sort (?P<n>{N}) {ITEM} using (?P<r>{N}) {ARM}", True),
    (rf"can you get (?P<r>{N}) {ARM} to sort (?P<n>{N}) {ITEM}", False),
    (rf"i need (?P<n>{N}) {ITEM} sorted by (?P<r>{N}) {ARM}", False),
    (rf"let (?P<r>{N}) {ARM} sort (?P<n>{N}) {ITEM} using the cart", True),
]

def number(v):
    return WORDS[v] if v in WORDS else int(v)

def expected(command):
    s = " ".join(command.lower().strip().split()).rstrip(".?")
    for regex, default_cart in PATTERNS:
        m = re.fullmatch(regex, s)
        if not m:
            continue
        n, r = number(m["n"]), number(m["r"])
        if r not in (2,4,6) or n not in (r,2*r,3*r):
            raise ValueError("Unsupported workload (2/4/6 arms; 1–3 parts per arm)")
        suffix = m.groupdict().get("suffix")
        cart = default_cart if not suffix else suffix in (" with cart"," and use the cart")
        return dict(intent="sort", parts=n, robots=r, cycles=n//r, cart=cart)
    raise ValueError("Unsupported or ambiguous instruction: " + command)

def split_tasks(text):
    if not text.strip() or len(text)>1200:
        raise ValueError("Enter a command (maximum 1200 characters)")
    parts = [s.strip() for s in re.split(r";|\b(?:and\s+)?then\b", text, flags=re.I)]
    if not 1 <= len(parts) <= 5 or not all(parts):
        raise ValueError("Use 1–5 complete commands separated by semicolon or then")
    return [(s,expected(s)) for s in parts]

def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError("Duplicate JSON key: "+k)
        d[k]=v
    return d

def validate(raw, reference):
    p=json.loads(raw, object_pairs_hook=unique)
    if type(p) is not dict or set(p)!=FIELDS:
        raise ValueError("Missing or unexpected plan fields")
    if any(type(p[k]) is not int for k in ("parts","robots","cycles")) or type(p["cart"]) is not bool:
        raise ValueError("Invalid value types")
    if p != reference:
        raise ValueError("Model prediction disagrees with independently parsed command")
    return p

def make_plan(text, generate):
    tasks=split_tasks(text)  # Reject the entire sequence before model inference if unsupported.
    result=[]
    for command,ref in tasks:
        raw=generate(command)
        try: plan=validate(raw,ref)
        except (ValueError,TypeError) as e:
            raise ValueError(f"Blocked: {command}\nModel: {raw}\n{e}") from e
        result.append(dict(command=command,plan=plan,raw=raw))
    return result

def save(path,obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding="utf-8")
    tmp.replace(path)

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def fresh(label):
    p=REPORTS/(label+"_"+uuid.uuid4().hex[:12]); p.mkdir(parents=True,exist_ok=False); return p

def seeds_for(n, model, used=()):
    forbidden=set(model.get("train_seeds",[])+model.get("test_seeds",[]))|set(used)
    out=[]
    while len(out)<n:
        s=2000000000+secrets.randbelow(100000000)
        if s not in forbidden and s not in out: out.append(s)
    return out

def audit(result, plan, mode, folder):
    jobs=result.get("jobs",[])
    decisions=result.get("policy_decisions",[])
    obs=result.get("observations",[])
    captures=list(Path(folder).glob("*_view*.npz"))
    checked=result.get("success") is True and result.get("state")=="COMPLETE"
    checked=checked and result.get("requested")==plan["parts"] and result.get("verified_parts")==plan["parts"] and result.get("correct_routes")==plan["parts"]
    checked=checked and len(jobs)==plan["parts"] and all(j.get("verified") is True and j.get("correct") is True for j in jobs)
    checked=checked and all(result.get(k)==0 for k in ("inter_robot_contacts","scene_contacts","proximity_stops"))
    checked=checked and result.get("policy_mode")==mode
    checked=checked and result.get("cart_payload_verified")==int(plan["cart"])
    matched=sum(d.get("executed") is True and d.get("predicted")==d.get("expert") and d.get("confidence",0)>=.65 for d in decisions)
    if mode=="learned": checked=checked and matched==plan["parts"] and len(decisions)==plan["parts"]
    # The original camera pipeline uses privileged simulator masks and RGB statistics;
    # these counts audit evidence availability, not independent vision accuracy.
    evidence=len(obs)==plan["parts"] and len(captures)==2*plan["parts"]
    return dict(pass_check=bool(checked and evidence), vision_evidence_complete=evidence,
                observations=len(obs), rgb_depth_mask_files=len(captures),
                executed_agreeing_routes=matched, verified=result.get("verified_parts",0),
                requested=plan["parts"], correct_routes=result.get("correct_routes",0),
                inter_robot_contacts=result.get("inter_robot_contacts"),
                scene_contacts=result.get("scene_contacts"), elapsed_s=result.get("elapsed_wall_s"),
                mode=mode,state=result.get("state"), error=result.get("error"))

def inspect_captures(folder):
    """Validate saved simulator RGB, depth-buffer and mask arrays, not real vision accuracy."""
    import numpy as np
    rows=[]
    for f in sorted(Path(folder).glob("*_view*.npz")):
        row=dict(file=f.name,valid=False)
        try:
            with np.load(f,allow_pickle=False) as z:
                rgb,depth,mask=z["rgb"],z["depth_buffer"],z["mask"]
                pixels=int(np.count_nonzero(mask))
                good=(rgb.ndim==3 and rgb.shape[-1]==3 and rgb.dtype==np.uint8
                      and depth.ndim==2 and rgb.shape[:2]==depth.shape==mask.shape
                      and mask.dtype==np.bool_ and pixels>0
                      and np.isfinite(depth).all() and np.min(depth)>=-1e-6 and np.max(depth)<=1.000001
                      and z["view"].size==16 and z["projection"].size==16
                      and np.isfinite(z["view"]).all() and np.isfinite(z["projection"]).all())
                row.update(valid=bool(good),masked_pixels=pixels,shape=list(rgb.shape))
        except Exception as e:row["error"]=str(e)
        rows.append(row)
    return rows

def recovery_allowed(result, stop):
    return (not Path(stop).exists() and result.get("state")=="FAILED"
            and result.get("error")=="Learned router rejected by expert/confidence guard"
            and all(result.get(k)==0 for k in ("inter_robot_contacts","scene_contacts","proximity_stops")))

def run_worker(args):
    from factory320 import run
    plan=read(args.plan)
    model=read(ROUTER) if args.mode=="learned" else None
    result=run(args.output, robots=plan["robots"], cycles=plan["cycles"],
               gui=args.gui, hold=2, scenario="production", pace="fast", view="factory",
               cart_enabled=plan["cart"], seed=args.seed, model=model, external_stop=args.stop)
    report=audit(result,plan,args.mode,args.output)
    captures=inspect_captures(args.output)
    report["camera_capture_checks"]=captures
    report["capture_arrays_valid"]=len(captures)==2*plan["parts"] and all(x["valid"] for x in captures)
    report["pass_check"]=report["pass_check"] and report["capture_arrays_valid"]
    save(Path(args.output)/"audit330.json",report)
    print(json.dumps(report,indent=2),flush=True)
    return 0 if report["pass_check"] else 1

def child_attempt(folder,plan,mode,seed,stop,gui):
    folder.mkdir(parents=True,exist_ok=False)
    save(folder/"plan.json",plan)
    if not PYTHON.is_file():
        raise FileNotFoundError(str(PYTHON))
    argv=[str(PYTHON),"-u",str(Path(__file__).resolve()),"--worker",
          "--plan",str(folder/"plan.json"),"--output",str(folder),
          "--mode",mode,"--seed",str(seed),"--stop",str(stop)]
    if gui: argv.append("--gui")
    with (folder/"execution.log").open("wb") as log:
        code=subprocess.run(argv,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT).returncode
    result=read(folder/"result.json") if (folder/"result.json").is_file() else {}
    report=read(folder/"audit330.json") if (folder/"audit330.json").is_file() else dict(pass_check=False,error="Worker output missing",mode=mode)
    report.update(exit_code=code,seed=seed,folder=str(folder))
    report["pass_check"]=bool(code==0 and report.get("pass_check") is True)
    return result,report

def execute_sequence(tasks, folder, gui=False, recovery=False, notify=lambda *_:None):
    stop=folder/"stop.request"; rows=[]
    save(folder/"sequence_plan.json",tasks)
    model=read(ROUTER)
    seeds=seeds_for(len(tasks),model)
    for i,(task,seed) in enumerate(zip(tasks,seeds),1):
        if stop.exists(): break
        p=task["plan"]; step=folder/f"task_{i:02d}"; step.mkdir()
        notify("status",f"Task {i}/{len(tasks)} — learned routing")
        raw,a=child_attempt(step/"learned",p,"learned",seed,stop,gui)
        row=dict(command=task["command"],attempts=[a],success=a["pass_check"])
        if not row["success"] and recovery and recovery_allowed(raw,stop):
            # Only a *fresh simulated scene*, same seed. Never resume a partial trajectory.
            notify("status",f"Task {i}: fresh expert retry (authorized)")
            _,b=child_attempt(step/"expert_retry",p,"expert",seed,stop,gui)
            row["attempts"].append(b);row["success"]=b["pass_check"]
        rows.append(row);save(folder/"sequence_results.json",dict(tasks=rows,completed=sum(r["success"] for r in rows),requested=len(tasks),success=False))
        if not row["success"] or stop.exists(): break
    summary=dict(scope="independent sequential simulated batches; no persistent scene",
                 tasks=rows,requested=len(tasks),completed=sum(r["success"] for r in rows),
                 stopped=stop.exists(),success=len(rows)==len(tasks) and all(r["success"] for r in rows) and not stop.exists())
    save(folder/"sequence_results.json",summary)
    return summary

def benchmark(n):
    if not 1<=n<=10: raise ValueError("Choose 1–10 paired seeds")
    model=read(ROUTER);folder=fresh("paired");stop=folder/"stop.request"
    plan=expected("sort 4 parts on 2 arms");results=[]
    for seed in seeds_for(n,model):
        for mode in ("expert","learned"):
            print("BENCHMARK",seed,mode,flush=True)
            _,a=child_attempt(folder/f"{seed}_{mode}",plan,mode,seed,stop,False)
            results.append(a);save(folder/"benchmark.json",dict(requested_pairs=n,attempts=results))
            if stop.exists(): break
        if stop.exists(): break
    metrics={}
    for mode in ("expert","learned"):
        group=[a for a in results if a["mode"]==mode]
        times=[a["elapsed_s"] for a in group if isinstance(a.get("elapsed_s"),(int,float))]
        metrics[mode]=dict(runs=len(group),passed=sum(a["pass_check"] for a in group),
                           verified=sum(a.get("verified",0) for a in group),
                           requested=sum(a.get("requested",0) for a in group),
                           mean_wall_s=sum(times)/len(times) if times else None)
    summary=dict(scope="same seeds and plan, guarded learned routing vs expert, no retries",requested_pairs=n,
                 completed=len(results)==2*n,metrics=metrics,attempts=results)
    save(folder/"benchmark.json",summary)
    print(json.dumps(summary["metrics"],indent=2));print("REPORT:",folder/"benchmark.json")
    return int(not summary["completed"] or any(not a["pass_check"] for a in results))

def language_benchmark():
    from robot323 import generate_plan
    # Fixed small development suite; includes prior failure cases, not a blind test.
    cases=[("sort 6 parts on 2 arms",6,2,False),
           ("Please use two robots to sort four components.",4,2,False),
           ("Use the cart while four robots sort eight cubes.",8,4,True),
           ("Without a cart, have two Panda robots sort six cubes.",6,2,False),
           ("I need eighteen components sorted by six robots.",18,6,False),
           ("Can you get four arms to sort twelve items?",12,4,False),
           ("sort 2 cubes using 2 Panda arms and use the cart",2,2,True),
           ("Let six robotic arms sort twelve objects using the cart.",12,6,True)]
    rows=[]
    for command,n,r,cart in cases:
        ref=dict(intent="sort",parts=n,robots=r,cycles=n//r,cart=cart)
        raw=generate_plan(command)
        try: validate(raw,ref); correct=True
        except (ValueError,TypeError): correct=False
        try: json.loads(raw); valid=True
        except ValueError: valid=False
        try: accepted=expected(command)==ref and correct
        except ValueError: accepted=False
        row=dict(command=command,expected=ref,predicted=raw,exact=correct,valid_json=valid,guard_accepts=accepted)
        rows.append(row);print(json.dumps(row),flush=True)
    invalid=["sort 100 parts on 2 arms","sort 4 parts on 3 arms","dance","sort 4 parts on 2 arms;","sort 4 parts on 2 arms then move"]
    rejected=0
    for cmd in invalid:
        try: split_tasks(cmd)
        except ValueError: rejected+=1
    report=dict(scope="small development suite including earlier failures; not blind generalization",tests=len(rows),
                exact=sum(r["exact"] for r in rows),valid_json=sum(r["valid_json"] for r in rows),
                accepted=sum(r["guard_accepts"] for r in rows),invalid_tests=len(invalid),invalid_rejected=rejected,rows=rows)
    folder=fresh("language");save(folder/"language_benchmark.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2));print("REPORT:",folder)

class Checks(unittest.TestCase):
    def test_sequence(self):
        self.assertEqual(len(split_tasks("sort 4 parts on 2 arms; sort 6 parts on 2 arms")),2)
        self.assertEqual(len(split_tasks("sort 4 parts on 2 arms and then sort 6 parts on 2 arms")),2)
    def test_words_cart(self):
        self.assertEqual(expected("Use the cart while four robots sort eight cubes.")["cycles"],2)
        self.assertTrue(expected("Use the cart while four robots sort eight cubes.")["cart"])
        self.assertFalse(expected("Without a cart, have two Panda robots sort six cubes.")["cart"])
    def test_invalid(self):
        for x in ("sort 0 parts on 2 arms","sort 100 parts on 2 arms","sort 4 parts on 3 arms","sort 4 parts on 2 arms;","sort 4 parts on 2 arms then dance","don't sort 4 parts on 2 arms"):
            with self.assertRaises(ValueError):split_tasks(x)
    def test_plan(self):
        s="sort 4 parts on 2 arms";p=expected(s)
        self.assertEqual(validate(json.dumps(p),p),p)
        for bad in (dict(p,cycles=1),dict(p,parts=4.0),dict(p,extra=1),dict(p,cart=0)):
            with self.assertRaises(ValueError):validate(json.dumps(bad),p)
        with self.assertRaises(ValueError):validate('{"intent":"sort","intent":"sort","parts":4,"robots":2,"cycles":2,"cart":false}',p)
    def test_all_before_generation(self):
        called=[]
        with self.assertRaises(ValueError):make_plan("sort 4 parts on 2 arms; dance",lambda c:called.append(c))
        self.assertEqual(called,[])
    def test_recovery(self):
        r=dict(state="FAILED",error="Learned router rejected by expert/confidence guard",inter_robot_contacts=0,scene_contacts=0,proximity_stops=0)
        with tempfile.TemporaryDirectory() as d:
            stop=Path(d)/"stop";self.assertTrue(recovery_allowed(r,stop))
            self.assertFalse(recovery_allowed(dict(r,scene_contacts=1),stop))
            self.assertFalse(recovery_allowed(dict(r,error="grasp failed"),stop));stop.touch();self.assertFalse(recovery_allowed(r,stop))
    def test_audit(self):
        p=expected("sort 2 parts on 2 arms")
        d=dict(success=True,state="COMPLETE",requested=2,verified_parts=2,correct_routes=2,inter_robot_contacts=0,scene_contacts=0,proximity_stops=0,cart_payload_verified=0,policy_mode="learned",jobs=[dict(verified=True,correct=True)]*2,observations=[{},{}],policy_decisions=[dict(executed=True,predicted="accept",expert="accept",confidence=.9)]*2)
        with tempfile.TemporaryDirectory() as td:
            for i in range(4): (Path(td)/f"part_{i}_view1.npz").touch()
            self.assertTrue(audit(d,p,"learned",td)["pass_check"])
            self.assertFalse(audit(dict(d,scene_contacts=1),p,"learned",td)["pass_check"])
            self.assertFalse(audit(dict(d,verified_parts=1),p,"learned",td)["pass_check"])
    def test_unique_seeds(self):
        self.assertEqual(len(set(seeds_for(10,{}))),10)

def gui():
    import tkinter as tk
    from tkinter import ttk,messagebox
    root=tk.Tk();root.title("SimVLA 33.0 | Robotics Research Lab");root.geometry("1240x790");root.configure(bg="#101923")
    root.minsize(900,650)
    q=queue.Queue();engine=None;busy=True;folder=None;plans=None;validated_text=None;photo=None;last_frame=None;last_log=None
    status=tk.StringVar(value="Loading local model…")
    top=tk.Frame(root,bg="#101923");top.pack(fill="x",padx=20,pady=15)
    tk.Label(top,text="SimVLA / Robotics Research Lab",font=("Segoe UI",23,"bold"),bg="#101923",fg="#edf4f8").pack(side="left")
    tk.Label(top,text="SIMULATION ONLY",bg="#101923",fg="#67dfb6").pack(side="right")
    tk.Label(root,textvariable=status,font=("Segoe UI",13,"bold"),bg="#101923",fg="#67dfb6").pack(anchor="w",padx=20)
    panel=tk.Frame(root,bg="#172737",padx=12,pady=10);panel.pack(fill="x",padx=20,pady=8)
    tk.Label(panel,text="Task sequence (separate complete instructions with ; or then)",bg="#172737",fg="white").pack(anchor="w")
    entry=tk.Text(panel,height=3,font=("Segoe UI",12));entry.pack(fill="x",pady=6);entry.insert("1.0","sort 4 parts on 2 arms; sort 6 parts on 2 arms")
    bar=tk.Frame(panel,bg="#172737");bar.pack(fill="x")
    gui_var=tk.BooleanVar(value=True);recovery_var=tk.BooleanVar(value=False)
    tabs=ttk.Notebook(root);tabs.pack(fill="both",expand=True,padx=20,pady=10)
    cam=tk.Frame(tabs,bg="#101923");tabs.add(cam,text="Factory camera")
    picture=tk.Label(cam,text="Waiting for simulator camera",bg="#101923",fg="white");picture.pack(fill="both",expand=True)
    preview=tk.Text(tabs,bg="#101923",fg="#edf4f8",font=("Consolas",11));tabs.add(preview,text="Validated task plans")
    log=tk.Text(tabs,bg="#101923",fg="#edf4f8",font=("Consolas",10));tabs.add(log,text="Execution log / results")
    def post(k,v): q.put((k,v))
    def load():
        try: post("ready",importlib.import_module("robot323"))
        except Exception as e: post("error",str(e))
    def analyze():
        nonlocal busy,plans,validated_text
        if busy or engine is None:return
        s=entry.get("1.0","end-1c");plans=None;validated_text=None;busy=True
        analyze_btn.config(state="disabled");run_btn.config(state="disabled");status.set("Validating all commands…");tabs.select(1)
        def work():
            try: post("plan",(s,make_plan(s,engine.generate_plan)))
            except Exception as e: post("error",str(e))
        threading.Thread(target=work,daemon=True).start()
    def start():
        nonlocal busy,folder,last_frame,last_log
        if busy or not plans:return
        if entry.get("1.0","end-1c")!=validated_text:
            messagebox.showwarning("Changed","Generate a new plan first.");return
        recovery=recovery_var.get();show=gui_var.get()
        if not messagebox.askyesno("Confirm sequence",f"Run {len(plans)} independent simulated batches?\nExpert retry enabled: {recovery}"):return
        try: folder=fresh("sequence")
        except Exception as e:messagebox.showerror("Error",str(e));return
        seq=plans;target=folder;busy=True;last_frame=None;last_log=None;log.delete("1.0","end")
        analyze_btn.config(state="disabled");run_btn.config(state="disabled");stop_btn.config(state="normal");tabs.select(0)
        def work():
            try:post("finished",execute_sequence(seq,target,show,recovery,post))
            except Exception as e:post("error",str(e))
        threading.Thread(target=work,daemon=True).start()
    def stop():
        if busy and folder and stop_btn["state"]=="normal":
            (folder/"stop.request").touch();status.set("Stop requested");stop_btn.config(state="disabled")
    def close():
        if busy:
            if stop_btn["state"]=="normal":stop()
            messagebox.showinfo("Please wait","Wait for the current operation to finish before closing.");return
        root.destroy()
    analyze_btn=ttk.Button(bar,text="Generate & validate sequence",command=analyze,state="disabled");analyze_btn.pack(side="left",padx=3)
    run_btn=ttk.Button(bar,text="Run sequence",command=start,state="disabled");run_btn.pack(side="left",padx=3)
    stop_btn=ttk.Button(bar,text="Stop",command=stop,state="disabled");stop_btn.pack(side="left",padx=3)
    ttk.Checkbutton(bar,text="PyBullet window",variable=gui_var).pack(side="left",padx=8)
    ttk.Checkbutton(bar,text="Allow one fresh expert retry",variable=recovery_var).pack(side="left",padx=8)
    def poll():
        nonlocal busy,engine,plans,validated_text,photo,last_frame,last_log
        while not q.empty():
            k,v=q.get()
            if k=="ready":engine=v;busy=False;status.set("AI ready")
            elif k=="status":status.set(v)
            elif k=="plan":
                validated_text,plans=v;busy=False;preview.delete("1.0","end");preview.insert("end",json.dumps(plans,indent=2));status.set("All commands validated — confirm to run")
            elif k=="finished":
                busy=False;status.set("Sequence complete" if v["success"] else "Sequence stopped or failed — see results")
                log.delete("1.0","end");log.insert("end",json.dumps(v,indent=2));last_log="FINAL";tabs.select(2);plans=None
            elif k=="error":
                busy=False;plans=None;status.set("Blocked or failed: "+str(v).splitlines()[0]);preview.delete("1.0","end");preview.insert("end",str(v));tabs.select(1)
            if not busy:
                analyze_btn.config(state="normal" if engine else "disabled");run_btn.config(state="normal" if plans else "disabled");stop_btn.config(state="disabled")
        if folder:
            try:
                frames=list(folder.rglob("camera.png"))
                if frames:
                    f=max(frames,key=lambda p:p.stat().st_mtime_ns);identity=(f,f.stat().st_mtime_ns)
                    if identity!=last_frame:photo=tk.PhotoImage(file=str(f));picture.config(image=photo,text="");last_frame=identity
                files=list(folder.rglob("execution.log"))
                if files and busy and last_log!="FINAL":
                    f=max(files,key=lambda p:p.stat().st_mtime_ns)
                    with f.open("rb") as h:h.seek(max(0,f.stat().st_size-18000));s=h.read().decode("utf-8","replace")
                    if s!=last_log:log.delete("1.0","end");log.insert("end",s);log.see("end");last_log=s
            except (OSError,tk.TclError):pass
        root.after(500,poll)
    root.protocol("WM_DELETE_WINDOW",close);threading.Thread(target=load,daemon=True).start();poll();root.mainloop()

def main():
    a=argparse.ArgumentParser(description=__doc__)
    modes=a.add_mutually_exclusive_group();modes.add_argument("--self-test",action="store_true");modes.add_argument("--benchmark",type=int,metavar="PAIRS");modes.add_argument("--language-benchmark",action="store_true");modes.add_argument("--worker",action="store_true")
    a.add_argument("--plan");a.add_argument("--output");a.add_argument("--mode",choices=("learned","expert"),default="learned");a.add_argument("--seed",type=int,default=0);a.add_argument("--stop");a.add_argument("--gui",action="store_true")
    x=a.parse_args()
    if x.self_test:return int(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks)).wasSuccessful())
    if x.worker:return run_worker(x)
    if x.benchmark is not None:return benchmark(x.benchmark)
    if x.language_benchmark:language_benchmark();return 0
    gui();return 0

if __name__=="__main__":
    raise SystemExit(main())
