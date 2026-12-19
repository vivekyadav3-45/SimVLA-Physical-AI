"""SimVLA 4.0 — integrated tabletop simulation control panel."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from simvla.config import SimConfig
from simvla.execution.phase9_executor import execute_phase9_plan
from simvla.language.llm_planner import plan_instruction
from simvla.language.spatial_parser import is_spatial_instruction, parse_spatial_instruction
from simvla.planning.spatial_planner import resolve_spatial_query
from simvla.perception import VisionGuidedController, ColorObjectDetector
from simvla.scene_layout import make_scene_layout, parse_seed
from simvla.sim import SimulationEnvironment
from simvla.advanced.executor import adaptive_execute, unordered_allowed
from simvla.advanced.scene import describe_scene
from simvla.advanced.multimodal import image_plan
from simvla.advanced.learning import LearnedOrdering

MODEL_PATH=Path("models/phase19_knn.json")


def main():
    root=tk.Tk()
    root.title("SimVLA 4.0 | Physical AI Simulation Lab")
    root.geometry("920x790")
    root.minsize(780,650)
    style=ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame",background="#F1F5F9")
    style.configure("TLabelframe",background="#F1F5F9",padding=8)
    style.configure("TLabelframe.Label",background="#F1F5F9",foreground="#334155",font=("Segoe UI",10,"bold"))
    style.configure("TLabel",background="#F1F5F9",foreground="#172B42",font=("Segoe UI",10))
    style.configure("TCheckbutton",background="#F1F5F9",foreground="#172B42")
    style.configure("Primary.TButton",background="#155E75",foreground="white",font=("Segoe UI",11,"bold"),padding=8)
    style.map("Primary.TButton",background=[("disabled","#94A3B8"),("active","#0E7490")])
    shell=ttk.Frame(root,padding=16)
    shell.pack(fill="both",expand=True)
    ttk.Label(shell,text="SimVLA 4.0",font=("Segoe UI",23,"bold")).pack(anchor="w")
    ttk.Label(shell,text="Physical AI simulation • Task planning, perception and verified execution").pack(anchor="w",pady=(0,10))
    metrics=ttk.Frame(shell)
    metrics.pack(fill="x",pady=(0,8))
    status=tk.StringVar(value="Ready — fixed layout")
    values=[tk.StringVar(value="—") for _ in range(4)]
    for i,(label,var) in enumerate(zip(("Verified moves","Recovery retries","Replans","Obstacle detours"),values)):
        cell=ttk.LabelFrame(metrics,text=label,padding=6)
        cell.grid(row=0,column=i,sticky="ew",padx=(0,6))
        metrics.columnconfigure(i,weight=1)
        ttk.Label(cell,textvariable=var,font=("Segoe UI",18,"bold")).pack(anchor="w")
    tabs=ttk.Notebook(shell)
    tabs.pack(fill="both",expand=True)
    control=ttk.Frame(tabs,padding=10)
    scene_tab=ttk.Frame(tabs,padding=10)
    log_tab=ttk.Frame(tabs,padding=10)
    help_tab=ttk.Frame(tabs,padding=10)
    tabs.add(control,text="Mission")
    tabs.add(scene_tab,text="Scene understanding")
    tabs.add(log_tab,text="Execution report")
    tabs.add(help_tab,text="Learning & benchmark")

    def text_area(parent,height=12):
        wrap=ttk.Frame(parent)
        wrap.pack(fill="both",expand=True)
        widget=tk.Text(wrap,height=height,wrap="word",font=("Consolas",10),
                       bg="#FFFFFF",fg="#172B42",relief="flat",padx=8,pady=8)
        bar=ttk.Scrollbar(wrap,command=widget.yview)
        widget.config(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y")
        widget.pack(side="left",fill="both",expand=True)
        return widget
    scene_output=text_area(scene_tab)
    output=text_area(log_tab)
    def show(widget,data):
        widget.delete("1.0","end")
        widget.insert("end",json.dumps(data,indent=2))

    ttk.Label(control,text="Natural-language instruction").pack(anchor="w")
    entry=tk.Text(control,height=3,wrap="word",font=("Consolas",11),padx=6,pady=6)
    entry.pack(fill="x",pady=(4,10))
    entry.insert("1.0","Move the red cube into the blue container.")
    layout_box=ttk.LabelFrame(control,text="Scene layout")
    layout_box.pack(fill="x",pady=(0,8))
    randomized=tk.BooleanVar(value=False)
    seed=tk.StringVar(value="")
    obstacle=tk.BooleanVar(value=False)
    ttk.Checkbutton(layout_box,text="Randomize cube positions",variable=randomized).grid(row=0,column=0,sticky="w",padx=6)
    ttk.Label(layout_box,text="Seed (blank = new)").grid(row=0,column=1,sticky="w")
    ttk.Entry(layout_box,textvariable=seed,width=13).grid(row=0,column=2,padx=6)
    ttk.Checkbutton(layout_box,text="Add static obstacle",variable=obstacle).grid(row=1,column=0,sticky="w",padx=6,pady=4)
    options=ttk.LabelFrame(control,text="Autonomy")
    options.pack(fill="x",pady=(0,8))
    recovery=tk.BooleanVar(value=True)
    inject=tk.BooleanVar(value=False)
    replan=tk.BooleanVar(value=False)
    learned=tk.BooleanVar(value=False)
    ttk.Checkbutton(options,text="Automatic recovery (one retry)",variable=recovery).grid(row=0,column=0,sticky="w",padx=6)
    ttk.Checkbutton(options,text="Simulate one missed grasp",variable=inject).grid(row=0,column=1,sticky="w",padx=6)
    ttk.Checkbutton(options,text="Allow dynamic reordering of independent tasks",variable=replan).grid(row=1,column=0,sticky="w",padx=6)
    ttk.Checkbutton(options,text="Use trained ordering model",variable=learned).grid(row=1,column=1,sticky="w",padx=6)
    planner=ttk.LabelFrame(control,text="Language and vision")
    planner.pack(fill="x",pady=(0,8))
    mode=tk.StringVar(value="Standard")
    model=tk.StringVar(value="")
    ttk.Radiobutton(planner,text="Standard (color and spatial)",variable=mode,value="Standard").grid(row=0,column=0,sticky="w")
    ttk.Radiobutton(planner,text="Local vision model (optional)",variable=mode,value="Vision").grid(row=0,column=1,sticky="w",padx=10)
    ttk.Label(planner,text="Installed Ollama vision model:").grid(row=1,column=0,sticky="w",pady=4)
    ttk.Entry(planner,textvariable=model,width=27).grid(row=1,column=1,sticky="w",padx=10)
    ttk.Label(control,text="Spatial commands: nearest/farthest cube; leftmost/rightmost; closest to a container.",wraplength=830).pack(anchor="w")

    env=SimulationEnvironment(SimConfig(gui=True))
    env.connect()
    busy=False

    def reset_scene():
        layout=make_scene_layout(randomized=randomized.get(),seed=parse_seed(seed.get()) if randomized.get() else None)
        env.reset(randomize_cubes=layout.randomized,seed=layout.seed,obstacle=obstacle.get())
        if layout.randomized:
            seed.set(str(layout.seed))
        return layout

    def preview():
        nonlocal busy
        if busy:return
        busy=True
        try:
            status.set("Scanning camera views...")
            root.update_idletasks()
            reset_scene()
            inventory=describe_scene(env,ColorObjectDetector())
            show(scene_output,inventory)
            status.set(f"Scene ready | visible cubes: {len(inventory['cube_centers_xyz_m'])}/4")
            tabs.select(scene_tab)
        except Exception as exc:
            status.set(f"Error: {exc}")
        finally:
            busy=False

    def new_scene():
        if busy:return
        randomized.set(True)
        seed.set("")
        preview()

    def run():
        nonlocal busy
        if busy:return
        busy=True
        for v in values:v.set("—")
        instruction=entry.get("1.0","end").strip()
        try:
            if learned.get() and not replan.get():
                raise ValueError("Enable dynamic reordering before learned ordering.")
            policy=LearnedOrdering.load(MODEL_PATH) if learned.get() else None
            status.set("Planning and observing...")
            root.update_idletasks()
            layout=reset_scene()
            detector=ColorObjectDetector()
            inventory=describe_scene(env,detector)
            show(scene_output,inventory)
            spatial=None
            if is_spatial_instruction(instruction):
                if mode.get()=="Vision":
                    raise ValueError("Use Standard mode for Phase 13 spatial commands.")
                spatial=resolve_spatial_query(parse_spatial_instruction(instruction),env,detector)
                plan=spatial.plan
            elif mode.get()=="Vision":
                plan=image_plan(instruction,env.capture(),inventory,model.get())
            else:
                plan=plan_instruction(instruction)
            if replan.get() and not unordered_allowed(plan):
                raise ValueError("Explicit order detected; disable dynamic reordering.")
            plan_data=plan.to_dict()
            if spatial:plan_data["spatial_grounding"]=spatial.to_dict()
            show(output,{"plan":plan_data})
            summary="\n".join(f"{s.object_color.title()} cube → {s.destination_color} container" for s in plan.steps)
            confirm=f"Requested goals:\n{summary}\n\nScene: {'seed '+str(layout.seed) if layout.randomized else 'fixed'}"
            if obstacle.get():confirm+="\nStatic obstacle enabled; motion may stop if blocked."
            if replan.get():confirm+="\nYou authorize reordering these independent goals and deferring unavailable cubes. No goal will be substituted."
            if learned.get():confirm+="\nLearned ordering will rank only the approved goals."
            if inject.get():confirm+="\nTEST: first grasp closure intentionally skipped."
            if mode.get()=="Vision":confirm+="\nLocal model proposal: check every goal before approving."
            if not messagebox.askokcancel("Approve mission",confirm,parent=root):
                status.set("Cancelled; no manipulation started.")
                return
            status.set("Executing simulation...")
            root.update_idletasks()
            controller=VisionGuidedController(env,detector,max_retries=int(recovery.get()),
                                              simulate_missed_grasp=inject.get())
            if replan.get():
                report=adaptive_execute(plan,env,controller,allow_reorder=True,policy=policy)
            else:
                report=execute_phase9_plan(plan,env,controller).to_dict()
            report.update(experiment_phase=20,instruction=instruction,plan=plan_data,
                          scene_layout=layout.to_dict(),scene_understanding=inventory,
                          language_mode=mode.get(),vision_model=model.get() if mode.get()=="Vision" else None,
                          dynamic_reordering=replan.get(),learned_ordering=learned.get(),obstacle_enabled=obstacle.get(),
                          motion_routes=getattr(env,"motion_routes",[]))
            # Preserve earlier consumers' latest report while adding Phase 20.
            Path("reports").mkdir(exist_ok=True)
            for name in ("llm_latest.json","phase20_latest.json"):
                Path("reports",name).write_text(json.dumps(report,indent=2),encoding="utf-8")
            show(output,report)
            values[0].set(f"{report['completed_steps']}/{report['total_steps']}")
            values[1].set(str(sum(r["event"]=="retry_succeeded" for r in report.get("recovery_events",[]))))
            values[2].set(str(sum(r["event"]=="replan" for r in report.get("replanning_events",[]))))
            values[3].set(str(sum(r["detour"] and r["success"] for r in report["motion_routes"])))
            status.set("Verified success" if report["success"] else "Incomplete mission — inspect execution report")
            tabs.select(log_tab)
        except Exception as exc:
            status.set(f"Error: {exc}")
            show(output,{"error":str(exc)})
            tabs.select(log_tab)
        finally:
            busy=False

    ttk.Button(layout_box,text="Preview scene",command=preview).grid(row=1,column=1,padx=6)
    ttk.Button(layout_box,text="New random scene",command=new_scene).grid(row=1,column=2,padx=6)
    ttk.Button(control,text="Plan and execute",style="Primary.TButton",command=run).pack(anchor="w",pady=12)
    ttk.Label(shell,textvariable=status,wraplength=860).pack(anchor="w",pady=(8,0))
    ttk.Label(help_tab,text="Evaluate simulation",font=("Segoe UI",14,"bold")).pack(anchor="w")
    ttk.Label(help_tab,text="Run these commands in the activated project terminal:",wraplength=800).pack(anchor="w",pady=6)
    for command in (
        "python -m scripts.evaluate_phase20 --seeds 12 42 99",
        "python -m scripts.phase19_learning --seeds 1 2 3 4 5 12 42 99",
        "python -m scripts.evaluate_phase20 --seeds 101 102 103 --learned",
    ):
        field=ttk.Entry(help_tab)
        field.insert(0,command)
        field.configure(state="readonly")
        field.pack(fill="x",pady=5)
    ttk.Label(help_tab,text="Train first before selecting the learned model. Local vision model mode requires an installed image-capable Ollama model; no download is initiated by this app.",wraplength=800).pack(anchor="w",pady=12)
    ttk.Label(help_tab,text="This project uses simulated RGB-D segmentation and high-level learned action selection. It is not a safety-certified hardware controller or an end-to-end pretrained VLA model.",wraplength=800).pack(anchor="w")
    def close():
        if not busy:
            env.disconnect()
            root.destroy()
    root.protocol("WM_DELETE_WINDOW",close)
    root.mainloop()


if __name__=="__main__":
    main()
