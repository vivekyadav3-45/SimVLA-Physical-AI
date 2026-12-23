"""Tkinter factory dashboard. Physics runs in a child process, not the UI thread."""
import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
TELEMETRY=ROOT/"reports/industrial_telemetry.json"
REPORT=ROOT/"reports/industrial_latest.json"

class Dashboard:
    def __init__(self,root):
        self.root=root; self.process=None; self.events=queue.Queue(); self.stopping=False
        root.title("SimVLA 5.0 | Industrial Workcell (Simulation)")
        root.geometry("1050x770")
        root.configure(bg="#edf2f6")
        style=ttk.Style(root)
        try: style.theme_use("clam")
        except tk.TclError: pass
        style.configure("TFrame",background="#edf2f6")
        style.configure("TLabel",background="#edf2f6",foreground="#14283d")
        style.configure("Title.TLabel",font=("Segoe UI",24,"bold"))
        style.configure("Metric.TLabel",font=("Segoe UI",19,"bold"))
        shell=ttk.Frame(root,padding=18); shell.pack(fill="both",expand=True)
        ttk.Label(shell,text="SimVLA 5.0",style="Title.TLabel").pack(anchor="w")
        ttk.Label(shell,text="Industrial workcell • indexed feeding, vision, verified sorting and production KPIs").pack(anchor="w",pady=(0,12))
        cards=ttk.Frame(shell); cards.pack(fill="x")
        self.metrics={}
        for key,label in (("state","PLC state"),("processed","Verified placements"),("accept","Accepted"),("reject","Rejected")):
            cell=ttk.Frame(cards,padding=10,relief="ridge"); cell.pack(side="left",fill="x",expand=True,padx=3)
            ttk.Label(cell,text=label).pack(anchor="w")
            self.metrics[key]=tk.StringVar(value="—")
            ttk.Label(cell,textvariable=self.metrics[key],style="Metric.TLabel").pack(anchor="w")
        form=ttk.LabelFrame(shell,text="Production order",padding=12);form.pack(fill="x",pady=12)
        self.seed=tk.StringVar(value="42"); self.count=tk.StringVar(value="4")
        self.rate=tk.StringVar(value=".25"); self.mission=tk.StringVar(value="sort")
        self.gui=tk.BooleanVar(value=True);self.weights=tk.StringVar();self.policy=tk.StringVar()
        for i,(label,var) in enumerate((("Seed",self.seed),("Parts (1–8)",self.count),("Oversize defect probability",self.rate))):
            ttk.Label(form,text=label).grid(row=0,column=i,sticky="w",padx=5)
            ttk.Entry(form,textvariable=var,width=20).grid(row=1,column=i,sticky="ew",padx=5)
        ttk.Label(form,text="Mission").grid(row=0,column=3,sticky="w",padx=5)
        ttk.Combobox(form,textvariable=self.mission,values=("sort","kit"),state="readonly",width=15).grid(row=1,column=3,padx=5)
        ttk.Checkbutton(form,text="Show PyBullet simulation",variable=self.gui).grid(row=2,column=0,columnspan=2,sticky="w",pady=8)
        ttk.Label(form,text="Optional local YOLO weights").grid(row=3,column=0,sticky="w")
        ttk.Entry(form,textvariable=self.weights).grid(row=3,column=1,columnspan=3,sticky="ew",padx=5)
        ttk.Label(form,text="Optional learned policy JSON").grid(row=4,column=0,sticky="w")
        ttk.Entry(form,textvariable=self.policy).grid(row=4,column=1,columnspan=3,sticky="ew",padx=5)
        for i in range(4): form.columnconfigure(i,weight=1)
        buttons=ttk.Frame(shell);buttons.pack(fill="x",pady=(0,8))
        self.run=ttk.Button(buttons,text="Start production order",command=self.start)
        self.run.pack(side="left",padx=(0,8))
        self.stop=ttk.Button(buttons,text="Stop simulation",command=self.cancel,state="disabled")
        self.stop.pack(side="left")
        self.status=tk.StringVar(value="Ready. Sort: reject oversized parts. Kit: 2 bolts, 2 nuts, 1 gear, 1 connector.")
        ttk.Label(shell,textvariable=self.status,wraplength=1000).pack(anchor="w")
        notebook=ttk.Notebook(shell);notebook.pack(fill="both",expand=True,pady=10)
        self.log=self.text_tab(notebook,"Live events")
        self.result=self.text_tab(notebook,"Final report / KPIs")
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.after(250,self.poll)
    def text_tab(self,book,title):
        pane=ttk.Frame(book);book.add(pane,text=title)
        text=tk.Text(pane,wrap="word",font=("Consolas",10),bg="#ffffff",fg="#14283d")
        scroll=ttk.Scrollbar(pane,command=text.yview)
        text.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y")
        text.pack(fill="both",expand=True);return text
    def start(self):
        if self.process is not None:return
        try:
            seed=int(self.seed.get());n=int(self.count.get());r=float(self.rate.get())
            if not 1<=n<=8 or not 0<=r<=1: raise ValueError("Check part count and defect probability.")
            args=[sys.executable,"-u",str(ROOT/"run_industrial.py"),"--seed",str(seed),"--parts",str(n),
                  "--mission",self.mission.get(),"--defect-rate",str(r),"--output",str(REPORT),"--telemetry",str(TELEMETRY)]
            if self.gui.get():args.append("--gui")
            if self.weights.get().strip(): args.extend(["--weights",self.weights.get().strip()])
            if self.policy.get().strip(): args.extend(["--policy",self.policy.get().strip()])
            # Do not delete previous reports: record launch timestamp and only show fresh files.
            import time
            self.started=time.time()
            self.process=subprocess.Popen(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                                          encoding="utf-8",errors="replace")
        except (OSError,ValueError) as e:
            messagebox.showerror("Cannot start",str(e));return
        self.stopping=False
        for v in self.metrics.values():v.set("—")
        for w in (self.log,self.result):w.delete("1.0","end")
        self.status.set("Simulation running. Stop terminates only the simulation process.")
        self.run.configure(state="disabled");self.stop.configure(state="normal")
        proc=self.process
        def read():
            for line in proc.stdout:self.events.put(("line",line))
            self.events.put(("done",proc.wait()))
        threading.Thread(target=read,daemon=True).start()
    def fresh(self,path):
        try:
            if path.stat().st_mtime>=self.started-.05:
                return json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError):pass
        return None
    def poll(self):
        if self.process is not None:
            d=self.fresh(TELEMETRY)
            if d:
                for k,v in self.metrics.items(): v.set(str(d.get(k,"—")))
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=="line":self.log.insert("end",value);self.log.see("end")
                else:
                    d=self.fresh(REPORT)
                    if d:
                        self.result.delete("1.0","end");self.result.insert("end",json.dumps(d,indent=2))
                    if self.stopping:
                        self.metrics["state"].set("STOPPED")
                        self.status.set("Simulation terminated by operator. No new success claimed.")
                    else:self.status.set("Mission passed." if value==0 and d and d.get("success") else "Mission incomplete or failed. Review report and live events.")
                    self.process=None
                    self.run.configure(state="normal");self.stop.configure(state="disabled")
        except queue.Empty:pass
        self.root.after(250,self.poll)
    def cancel(self):
        if self.process is not None:
            self.stopping=True
            try:self.process.terminate()
            except OSError:pass
    def close(self):
        if self.process is not None:
            self.cancel()
            try:self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:self.process.kill()
        self.root.destroy()

def main():
    root=tk.Tk();Dashboard(root);root.mainloop()
