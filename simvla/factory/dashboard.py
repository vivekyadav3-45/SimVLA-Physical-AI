"""Tkinter operations dashboard; simulation subprocesses never block Tk."""
from __future__ import annotations
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
import uuid
from .core import Order
from .mes import MES

ROOT=Path(__file__).resolve().parents[2]
DB=ROOT/"reports"/"factory_mes.sqlite3"
BG="#101b2a";INK="#dbe7f3";ACCENT="#2dd4bf"

class Dashboard:
    def __init__(self,root):
        self.root=root;root.title("SimVLA 6.2 | Factory Operations (Simulation)");root.geometry("1120x790");root.minsize(850,650)
        self.session=None;self.process=None;self.log=queue.Queue();self.closing=False
        root.configure(bg=BG);style=ttk.Style(root);style.theme_use("clam")
        style.configure("TFrame",background=BG);style.configure("TLabel",background=BG,foreground=INK)
        style.configure("TCheckbutton",background=BG,foreground=INK)
        style.configure("TLabelframe",background=BG,foreground=INK);style.configure("TLabelframe.Label",background=BG,foreground=ACCENT)
        style.configure("TButton",padding=6);style.configure("TNotebook",background=BG);style.configure("TNotebook.Tab",padding=(14,8))
        outer=ttk.Frame(root,padding=16);outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="SimVLA 6.2   /   Factory Operations",font=("Segoe UI",22,"bold")).pack(anchor="w")
        ttk.Label(outer,text="Simulation only • Production orders, inspection, cell telemetry and MES").pack(anchor="w",pady=(2,14))
        cards=ttk.Frame(outer);cards.pack(fill="x")
        self.stats={}
        for k,label in (("state","ORDER STATE"),("verified","VERIFIED PARTS"),("correct","CORRECT ROUTING"),("warnings","MAINTENANCE ALERTS")):
            f=tk.Frame(cards,bg="#1e3045",padx=12,pady=10);f.pack(side="left",fill="x",expand=True,padx=(0,7))
            tk.Label(f,text=label,bg="#1e3045",fg="#a5bfd1",font=("Segoe UI",9)).pack(anchor="w")
            v=tk.StringVar(value="—");self.stats[k]=v
            tk.Label(f,textvariable=v,bg="#1e3045",fg=ACCENT,font=("Segoe UI",19,"bold")).pack(anchor="w")
        form=ttk.LabelFrame(outer,text="Production order",padding=10);form.pack(fill="x",pady=12)
        self.fields={}
        for i,(k,label,value) in enumerate((("mode","Process","conveyor"),("seed","Seed","42"),("parts","Parts (1–8)","1"),
                ("defect","Defect probability","0"),("cells","Cells","1"),("speed","Belt m/s",".10"))):
            ttk.Label(form,text=label).grid(row=0,column=i,sticky="w",padx=5)
            v=tk.StringVar(value=value);self.fields[k]=v
            widget=ttk.Combobox(form,textvariable=v,values=("conveyor","bin","cnc") if k=="mode" else ("1","2"),state="readonly",width=11) if k in ("mode","cells") else ttk.Entry(form,textvariable=v,width=12)
            widget.grid(row=1,column=i,sticky="ew",padx=5,pady=4);form.columnconfigure(i,weight=1)
        self.gui=tk.BooleanVar(value=True);ttk.Checkbutton(form,text="Show PyBullet (one cell)",variable=self.gui).grid(row=2,column=0,columnspan=2,sticky="w",pady=5)
        self.weights=tk.StringVar();ttk.Label(form,text="Optional YOLO weights").grid(row=2,column=2,sticky="w")
        ttk.Entry(form,textvariable=self.weights).grid(row=2,column=3,columnspan=2,sticky="ew")
        ttk.Button(form,text="Browse",command=self.browse).grid(row=2,column=5,sticky="ew")
        controls=ttk.Frame(outer);controls.pack(fill="x")
        self.start=ttk.Button(controls,text="Start production order",command=self.launch);self.start.pack(side="left")
        self.stop=ttk.Button(controls,text="Request stop",command=self.request_stop,state="disabled");self.stop.pack(side="left",padx=8)
        self.status=tk.StringVar(value="Ready. Start with one part and verify the result.");ttk.Label(controls,textvariable=self.status).pack(side="left",padx=8)
        tabs=ttk.Notebook(outer);tabs.pack(fill="both",expand=True,pady=12)
        twin=ttk.Frame(tabs,padding=8);tabs.add(twin,text="Digital twin")
        self.selected=tk.StringVar(value="cell_A");ttk.Combobox(twin,values=("cell_A","cell_B"),textvariable=self.selected,state="readonly",width=12).pack(anchor="w")
        self.canvas=tk.Canvas(twin,bg="#162638",highlightthickness=0,height=260);self.canvas.pack(fill="both",expand=True,pady=6)
        self.twin_status=tk.StringVar(value="Waiting for live simulator telemetry.");ttk.Label(twin,textvariable=self.twin_status).pack(anchor="w")
        self.events=self.texttab(tabs,"Live events");self.report=self.texttab(tabs,"Final report / KPIs");self.history=self.texttab(tabs,"MES orders")
        ttk.Button(outer,text="Refresh MES history",command=self.refresh).pack(anchor="e")
        root.protocol("WM_DELETE_WINDOW",self.close);self.refresh();root.after(250,self.poll)
    def texttab(self,tabs,label):
        f=ttk.Frame(tabs);tabs.add(f,text=label)
        t=tk.Text(f,bg="#162638",fg=INK,wrap="word",font=("Consolas",10),padx=10,pady=8);t.pack(side="left",fill="both",expand=True)
        s=ttk.Scrollbar(f,command=t.yview);s.pack(side="right",fill="y");t.configure(yscrollcommand=s.set,state="disabled");return t
    def settext(self,widget,txt,append=False):
        widget.configure(state="normal")
        if not append:widget.delete("1.0","end")
        widget.insert("end",txt);widget.see("end");widget.configure(state="disabled")
    def browse(self):
        f=filedialog.askopenfilename(filetypes=[("YOLO weights","*.pt"),("All files","*.*")])
        if f:self.weights.set(f)
    def launch(self):
        if self.process is not None:return
        try:
            f={k:v.get() for k,v in self.fields.items()};o=Order(int(f["seed"]),int(f["parts"]),float(f["defect"]),f["mode"],int(f["cells"]),float(f["speed"])).validate()
            if self.gui.get() and o.cells==2:raise ValueError("Uncheck PyBullet GUI for two independent cells.")
            weights=self.weights.get().strip()
            if weights and not Path(weights).is_file():raise ValueError("YOLO weights must exist.")
            self.session=ROOT/"reports"/"factory_live"/uuid.uuid4().hex;self.session.mkdir(parents=True)
            cmd=[sys.executable,"-u",str(ROOT/"run_factory.py"),"--mode",o.mode,"--seed",str(o.seed),"--parts",str(o.count),
                 "--defect-rate",str(o.defect_rate),"--cells",str(o.cells),"--speed",str(o.speed),"--db",str(DB),
                 "--session-dir",str(self.session),"--output",str(ROOT/"reports"/"factory_latest.json"),"--hold","5"]
            if self.gui.get():cmd.append("--gui")
            if weights:cmd.extend(["--weights",weights])
            self.process=subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace")
            process=self.process
            def read():
                for line in process.stdout:self.log.put(line)
                process.stdout.close()
            threading.Thread(target=read,daemon=True).start()
            self.start.configure(state="disabled");self.stop.configure(state="normal");self.status.set("Running; monitor live events.")
            for v in self.stats.values():v.set("—")
            self.settext(self.events,"");self.settext(self.report,"")
        except Exception as exc:messagebox.showerror("Cannot start",str(exc))
    def request_stop(self):
        if self.session and self.process is not None:
            (self.session/"stop.request").touch();self.status.set("Stop requested. Waiting for simulator to acknowledge.");self.stop.configure(state="disabled")
    def load(self,path):
        try:return json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError):return {}
    def refresh(self):
        try:
            with MES(DB) as m:self.settext(self.history,json.dumps(m.recent(),indent=2))
        except Exception as exc:self.settext(self.history,str(exc))
    def draw(self,info):
        c=self.canvas;c.delete("all");w=max(c.winfo_width(),400);h=max(c.winfo_height(),220)
        x0=30;x1=w-30;y0=20;y1=h-20
        def xy(x,y):return x0+(x+.03)/.88*(x1-x0),y0+(.42-y)/.84*(y1-y0)
        def rect(x,y,dx,dy,fill,label):
            a,b=xy(x-dx,y+dy);d,e=xy(x+dx,y-dy);c.create_rectangle(a,b,d,e,fill=fill,outline="#7291aa");c.create_text((a+d)/2,b+12,text=label,fill=INK,font=("Segoe UI",9))
        rect(.43,0,.115 if info.get("mode")=="bin" else .068,.145 if info.get("mode")=="bin" else .23,"#304457","SOURCE" if info.get("mode")=="bin" else "FEED")
        rect(.69,.25,.111,.111,"#244b3b","ACCEPT");rect(.69,-.25,.111,.111,"#60343d","REJECT")
        if info.get("mode")=="cnc":rect(.43,.26,.055,.055,"#676044","CNC")
        for name,r in info.get("parts",{}).items():
            x,y=xy(*r["xyz"][:2]);c.create_oval(x-6,y-6,x+6,y+6,fill="#fbbf24",outline="");c.create_text(x+9,y,text=name.replace("_cube",""),anchor="w",fill=INK,font=("Segoe UI",8))
        if "end_effector_xyz" in info:
            x,y=xy(*info["end_effector_xyz"][:2]);a,b=xy(0,0);c.create_line(a,b,x,y,fill=ACCENT,dash=(5,4),width=2);c.create_oval(x-8,y-8,x+8,y+8,outline=ACCENT,width=2)
        self.twin_status.set(f"{self.selected.get()} | {info.get('state','waiting')} | simulation time {info.get('sim_time_s',0):.2f}s | schematic XY, not robot geometry")
    def poll(self):
        try:
            lines=[]
            while True:
                try:lines.append(self.log.get_nowait())
                except queue.Empty:break
            if lines:self.settext(self.events,"".join(lines),True)
            if self.session:
                status=self.load(self.session/"status.json")
                live=[self.load(self.session/(c+".json")) for c in ("cell_A","cell_B")]
                if status:self.stats["state"].set(status.get("state","—"))
                if any(live):self.stats["verified"].set(f"{sum(v.get('verified',0) for v in live)}/{sum(v.get('requested',0) for v in live)}")
                selected=live[0 if self.selected.get()=="cell_A" else 1];self.draw(selected)
                r=self.load(self.session/"report.json")
                if r:
                    k=r["kpi"];self.stats["verified"].set(f"{k['verified']}/{k['requested']}")
                    self.stats["correct"].set(f"{k['correct']}/{k['requested']}")
                    self.stats["warnings"].set(str(sum(bool(row.get("maintenance",{}).get("warning")) for cell in r["cells"] for row in cell["rows"])))
                    if self.process is not None:self.settext(self.report,json.dumps(r,indent=2))
            if self.process is not None and self.process.poll() is not None:
                code=self.process.returncode;self.process=None;self.start.configure(state="normal");self.stop.configure(state="disabled")
                self.status.set("Order process finished." if code==0 else f"Process ended with code {code}; review events/report.")
                self.refresh()
                if self.closing:self.root.destroy();return
        except (OSError,ValueError,KeyError,tk.TclError) as exc:self.status.set(f"Dashboard: {exc}")
        self.root.after(500,self.poll)
    def close(self):
        if self.process is not None:
            if messagebox.askyesno("Order running","Request a stop and close after simulation exits?"):
                self.closing=True;self.request_stop()
        else:self.root.destroy()

def main():
    root=tk.Tk();Dashboard(root);root.mainloop()
