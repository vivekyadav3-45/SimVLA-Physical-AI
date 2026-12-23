"""Native SimVLA training console; original 22.1 remains available separately."""
import tkinter as tk
from tkinter import ttk,messagebox
import os,sys,subprocess,uuid,time,json
from pathlib import Path
from native91_camera import read
ROOT=Path(__file__).resolve().parent
BG='#0e1722';PANEL='#172737';INK='#edf4f8';MUTED='#a9bac9';ACCENT='#67dfb6'
class Studio:
    def __init__(self,r):
        self.r=r;r.title('SimVLA 32.0 | Robotics Learning Lab — Research Preview');r.geometry('1350x850');r.minsize(980,680);r.configure(bg=BG)
        self.proc=None;self.log=None;self.stop_path=None;self.legacy=None;self.image=None;self.last_img=None;self.stopping=None
        self.root=ROOT/'reports'/'training320';self.root.mkdir(parents=True,exist_ok=True)
        self.data=self.root/'demonstrations';self.eval=self.root/'evaluation';self.model=self.root/'router.json'
        top=tk.Frame(r,bg=BG,padx=20,pady=16);top.pack(fill='x')
        tk.Label(top,text='SimVLA / Robotics Learning Lab',font=('Segoe UI',23,'bold'),bg=BG,fg=INK).pack(side='left')
        tk.Label(top,text='32.0 PREVIEW  •  SIMULATION ONLY',bg=BG,fg=ACCENT).pack(side='right')
        body=tk.Frame(r,bg=BG,padx=16,pady=8);body.pack(fill='both',expand=True)
        left=tk.Frame(body,bg=PANEL,padx=14,pady=10,width=315);left.pack(side='left',fill='y',padx=(0,12));left.pack_propagate(False)
        def label(t):tk.Label(left,text=t,bg=PANEL,fg=MUTED,anchor='w').pack(fill='x',pady=(6,3))
        label('FACTORY COMMAND');self.command=tk.StringVar(value='sort 4 parts on 2 arms');tk.Entry(left,textvariable=self.command,font=('Segoe UI',11)).pack(fill='x')
        label('DEMONSTRATION RUNS / SEEDS');self.seeds=tk.StringVar(value='4');ttk.Combobox(left,textvariable=self.seeds,values=['1','2','4','10','20'],state='readonly').pack(fill='x')
        self.gui=tk.BooleanVar(value=False);tk.Checkbutton(left,text='Interactive PyBullet window',variable=self.gui,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL).pack(anchor='w')
        def btn(t,fn,primary=False):tk.Button(left,text=t,command=fn,bg=ACCENT if primary else '#304659',fg=BG if primary else INK,relief='flat',font=('Segoe UI',10,'bold'),pady=6).pack(fill='x',pady=3)
        btn('Validate command',self.plan);btn('Collect expert demonstrations',lambda:self.collect(False),True)
        btn('Train routing policy',lambda:self.launch('training320.py',['train',str(self.data),str(self.model)]))
        btn('Test learned policy in physics',lambda:self.collect(True))
        btn('Train offline joint imitation',lambda:self.launch('training320.py',['clone',str(self.data),str(self.root/'joint_model.json')]))
        btn('Train Panda reach RL',self.reach)
        btn('Train abstract scheduler',lambda:self.launch('training320.py',['scheduler',str(self.root/'scheduler.json')]))
        btn('Export LLM instruction dataset',lambda:self.launch('training320.py',['language-data',str(self.root/'instructions.jsonl')]))
        btn('Paired physics benchmark',self.benchmark);btn('Stop experiment',self.stop);btn('Open original 22.1 factory',self.old);btn('Open results folder',self.open_results)
        right=tk.Frame(body,bg=BG);right.pack(fill='both',expand=True)
        self.status=tk.Label(right,text='READY — collect expert demonstrations first',font=('Segoe UI',15,'bold'),bg=BG,fg=ACCENT,anchor='w');self.status.pack(fill='x',pady=(0,10))
        tabs=ttk.Notebook(right);tabs.pack(fill='both',expand=True)
        cam=tk.Frame(tabs,bg=PANEL);logs=tk.Frame(tabs,bg=PANEL);tabs.add(cam,text='Factory camera');tabs.add(logs,text='Training & evaluation log')
        self.tabs=tabs;self.canvas=tk.Label(cam,text='Waiting for physics camera',bg=BG,fg=MUTED);self.canvas.pack(fill='both',expand=True)
        tk.Label(cam,text='Actual camera snapshots from collection or policy evaluation',bg=PANEL,fg=MUTED).pack(fill='x')
        self.text=tk.Text(logs,bg=BG,fg=INK,font=('Consolas',11),wrap='word');self.text.pack(side='left',fill='both',expand=True);sc=ttk.Scrollbar(logs,command=self.text.yview);sc.pack(side='right',fill='y');self.text.config(yscrollcommand=sc.set)
        r.protocol('WM_DELETE_WINDOW',self.close);self.poll()
    def busy(self):return self.proc is not None or self.legacy is not None and self.legacy.poll() is None
    def plan(self):
        try:
            from training320 import parse
            self.show(json.dumps(parse(self.command.get()),indent=2));self.tabs.select(1)
        except ValueError as e:messagebox.showerror('Invalid command',str(e))
    def show(self,s):self.text.delete('1.0','end');self.text.insert('end',s);self.text.see('end')
    def launch(self,script,args,stop_path=None):
        if self.busy():return messagebox.showinfo('Busy','Finish or close the active experiment first.')
        self.stop_path=stop_path;self.stopping=None;self.log=self.root/('log_'+uuid.uuid4().hex+'.txt')
        try:
            with self.log.open('wb') as f:self.proc=subprocess.Popen([sys.executable,'-u',str(ROOT/script),*args],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
            self.status.config(text='RUNNING — '+script);self.tabs.select(1)
        except OSError as e:messagebox.showerror('Launch error',str(e))
    def collect(self,learned):
        if self.busy():return
        from training320 import parse
        try:parse(self.command.get())
        except ValueError as e:return messagebox.showerror('Invalid command',str(e))
        if learned and not self.model.is_file():return messagebox.showerror('Train first','Train the routing policy first.')
        stop=self.root/('stop_'+uuid.uuid4().hex+'.request');folder=self.eval if learned else self.data
        # Distinct seeds across collection clicks; evaluation seeds kept separate.
        base=int(time.time_ns()%1000000000)+(1000000000 if learned else 0)
        args=['collect',str(folder),'--command',self.command.get(),'--seeds',self.seeds.get(),'--start-seed',str(base),'--stop',str(stop)]
        if self.gui.get():args+=['--gui']
        if learned:args+=['--model',str(self.model)]
        self.launch('training320.py',args,stop);self.tabs.select(0)
    def reach(self):
        folder=self.root/('reach_'+uuid.uuid4().hex);folder.mkdir()
        self.launch('reach320.py',[str(folder),'--episodes','100']+(['--gui'] if self.gui.get() else []),folder/'stop.request')
    def benchmark(self):
        if not self.model.is_file():return messagebox.showerror('Train first','Train the routing model first.')
        stop=self.root/('stop_'+uuid.uuid4().hex+'.request');base=2000000000+int(time.time_ns()%1000000000)
        self.launch('training320.py',['compare',str(self.root),str(self.model),'--command',self.command.get(),'--seeds','2','--start-seed',str(base),'--stop',str(stop)],stop)
    def old(self):
        if not self.busy():self.legacy=subprocess.Popen([sys.executable,str(ROOT/'run_native221.py')],cwd=ROOT)
    def open_results(self):
        if hasattr(os,'startfile'):os.startfile(str(self.root))
        else:messagebox.showinfo('Results',str(self.root))
    def stop(self):
        if self.proc:
            if self.stop_path:self.stop_path.touch();self.stopping=time.monotonic();self.status.config(text='STOP REQUESTED')
            else:self.proc.terminate();self.status.config(text='STOPPING')
    def poll(self):
        if self.proc:
            code=self.proc.poll()
            if code is None and self.stopping and time.monotonic()-self.stopping>20:self.proc.terminate()
            if code is not None:self.status.config(text='FINISHED — read measured results' if code==0 else 'EXITED — inspect log',fg=ACCENT if code==0 else '#ff9c8c');self.proc=None
        if self.log:
            try:
                with self.log.open('rb') as f:f.seek(max(0,self.log.stat().st_size-18000));msg=f.read().decode('utf8','replace')
                if msg!=getattr(self,'last',''):self.show(msg);self.last=msg
            except OSError:pass
        try:
            files=list(self.root.rglob('camera.png'))
            if files:
                path=max(files,key=lambda p:p.stat().st_mtime_ns);key=(path,path.stat().st_mtime_ns)
                if key!=self.last_img:self.image=tk.PhotoImage(file=str(path));self.canvas.config(image=self.image,text='');self.last_img=key
        except (OSError,tk.TclError):pass
        self.r.after(650,self.poll)
    def close(self):
        if self.proc:
            self.stop();return messagebox.showinfo('Stop','Wait for experiment to exit, then close.')
        self.r.destroy()
if __name__=='__main__':
    r=tk.Tk();Studio(r);r.mainloop()
