"""Native factory-first desktop console. Earlier studios remain separate and intact."""
import tkinter as tk
from tkinter import ttk,messagebox
from pathlib import Path
import json,os,subprocess,sys,uuid,time
from native91_camera import read
ROOT=Path(__file__).resolve().parent
BG='#0e1722';PANEL='#172737';INK='#edf4f8';MUTED='#a9bac9';ACCENT='#67dfb6'
MODES={'Factory sorting + cart':'production','Panda inspection + cart':'inspection'}
class Studio:
    def __init__(self,r):
        self.r=r;r.title('SimVLA 22.1 | Unified Factory — Preview');r.geometry('1380x820');r.minsize(940,630);r.configure(bg=BG)
        self.proc=None;self.legacy=None;self.folder=None;self.key=None;self.image=None;self.shown=None;self.last='';self.closing=False;self.stop_at=None
        s=ttk.Style(r);s.theme_use('clam');s.configure('TCombobox',padding=5);s.configure('TNotebook',background=BG);s.configure('TNotebook.Tab',padding=(18,8))
        header=tk.Frame(r,bg=BG,padx=20,pady=15);header.pack(fill='x')
        tk.Label(header,text='SimVLA / Unified Factory',fg=INK,bg=BG,font=('Segoe UI',23,'bold')).pack(side='left');tk.Label(header,text='22.1 PREVIEW  •  SIMULATION ONLY',fg=ACCENT,bg=BG,font=('Segoe UI',11,'bold')).pack(side='right')
        body=tk.Frame(r,bg=BG,padx=15,pady=5);body.pack(fill='both',expand=True)
        left=tk.Frame(body,bg=PANEL,width=285,padx=14,pady=10);left.pack(side='left',fill='y',padx=(0,12));left.pack_propagate(False)
        def combo(name,values,start):
            tk.Label(left,text=name,bg=PANEL,fg=MUTED,anchor='w').pack(fill='x',pady=(8,3));v=tk.StringVar(value=start);ttk.Combobox(left,textvariable=v,values=values,state='readonly').pack(fill='x');return v
        self.mode=combo('SCENARIO',list(MODES),next(iter(MODES)));self.robots=combo('PANDA ARMS',['2','4','6'],'2');self.cycles=combo('CYCLES PER ARM',['1','2','3'],'1');self.pace=combo('SIMULATION PACING',['Fast','Real-time'],'Fast');self.view=combo('CAMERA',['Factory overview','Active station'],'Factory overview')
        self.gui=tk.BooleanVar(value=True);self.cart=tk.BooleanVar(value=True)
        for label,v in [('Interactive 3D window',self.gui),('Preloaded mobile cart',self.cart)]:tk.Checkbutton(left,text=label,variable=v,bg=PANEL,fg=INK,activebackground=PANEL,selectcolor=BG).pack(anchor='w',pady=3)
        def btn(t,f,primary=False):tk.Button(left,text=t,command=f,bg=ACCENT if primary else '#304659',fg=BG if primary else INK,relief='flat',font=('Segoe UI',10,'bold'),pady=7).pack(fill='x',pady=3)
        btn('Start factory',self.launch,True);btn('Stop / close 3D',self.stop);btn('Open results',self.open_results);btn('Original 11.0 production',lambda:self.open_old('run_native110.py'));btn('17.0 factory research',lambda:self.open_old('run_native170.py'));btn('22.0 AI & navigation lab',lambda:self.open_old('run_native220.py'))
        right=tk.Frame(body,bg=BG);right.pack(fill='both',expand=True)
        cards=tk.Frame(right,bg=BG);cards.pack(fill='x');self.labels={}
        for i,(k,t) in enumerate([('state','STATE'),('verified_parts','PLACED'),('correct_routes','CORRECT ROUTES'),('cart_arrivals','CART ARRIVALS')]):
            cards.columnconfigure(i,weight=1);f=tk.Frame(cards,bg=PANEL,padx=12,pady=10);f.grid(row=0,column=i,sticky='ew',padx=(0,6));tk.Label(f,text=t,bg=PANEL,fg=MUTED,anchor='w').pack(fill='x');v=tk.Label(f,text='READY' if i==0 else '—',bg=PANEL,fg=ACCENT,font=('Segoe UI',17,'bold'),anchor='w');v.pack(fill='x');self.labels[k]=v
        self.detail=tk.Label(right,text='Choose a scenario and start the factory.',bg=BG,fg=MUTED,anchor='w');self.detail.pack(fill='x',pady=7)
        self.tabs=ttk.Notebook(right);self.tabs.pack(fill='both',expand=True)
        scene=tk.Frame(self.tabs,bg=PANEL);metrics=tk.Frame(self.tabs,bg=PANEL);logs=tk.Frame(self.tabs,bg=PANEL)
        for f,t in [(scene,'Factory camera'),(metrics,'Measured results'),(logs,'Event log')]:self.tabs.add(f,text=t)
        self.canvas=tk.Canvas(scene,bg=BG,highlightthickness=0);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.paint())
        tk.Label(scene,text='Measured snapshots • use the PyBullet window for interactive 3D',bg=PANEL,fg=MUTED,pady=7).pack(fill='x')
        self.metrics=tk.Text(metrics,bg=BG,fg=INK,font=('Consolas',12),state='disabled');self.metrics.pack(fill='both',expand=True,padx=10,pady=10)
        self.logs=tk.Text(logs,bg=BG,fg=INK,font=('Consolas',10),wrap='word',state='disabled');self.logs.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(logs,command=self.logs.yview);scroll.pack(side='right',fill='y');self.logs.configure(yscrollcommand=scroll.set)
        r.protocol('WM_DELETE_WINDOW',self.close);self.poll()
    def paint(self):
        c=self.canvas;c.delete('all');w,h=c.winfo_width(),c.winfo_height()
        if self.image:
            # Preserve aspect ratio; integer zoom/subsample keeps Tk-only dependency.
            ratio=min(w/max(1,self.image.width()),h/max(1,self.image.height()));n=max(1,int((1/max(.01,ratio))+.999));self.shown=self.image.subsample(n);c.create_image(w//2,h//2,image=self.shown)
        else:c.create_text(w//2,h//2,text='Factory camera waiting for simulation',fill=MUTED,font=('Segoe UI',14))
    def busy(self):return self.proc is not None or (self.legacy is not None and self.legacy.poll() is None)
    def launch(self):
        if self.busy():return messagebox.showinfo('Busy','Finish the current simulation or close the other studio first.')
        self.folder=ROOT/'reports'/'factory221'/uuid.uuid4().hex;self.folder.mkdir(parents=True);self.image=None;self.key=None;self.stop_at=None;self.paint();self.tabs.select(0)
        args=['--output',str(self.folder),'--scenario',MODES[self.mode.get()],'--robots',self.robots.get(),'--cycles',self.cycles.get(),'--pace','fast' if self.pace.get()=='Fast' else 'realtime','--view','station' if self.view.get()=='Active station' else 'factory']
        if self.gui.get():args+=['--gui']
        if not self.cart.get():args+=['--no-cart']
        try:
            with (self.folder/'log.txt').open('wb') as f:self.proc=subprocess.Popen([sys.executable,'-u',str(ROOT/'factory221.py'),*args],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
            self.labels['state'].config(text='STARTING')
        except OSError as e:messagebox.showerror('Launch error',str(e))
    def open_old(self,script):
        if self.busy():return messagebox.showinfo('Busy','Finish current simulation first.')
        self.legacy=subprocess.Popen([sys.executable,str(ROOT/script)],cwd=ROOT)
    def stop(self):
        if self.proc:(self.folder/'stop.request').touch();self.stop_at=time.monotonic();self.labels['state'].config(text='STOPPING')
    def open_results(self):
        if not self.folder:return messagebox.showinfo('Results','Run a factory experiment first.')
        if hasattr(os,'startfile'):os.startfile(str(self.folder))
        else:messagebox.showinfo('Results',str(self.folder))
    def put(self,widget,msg):widget.config(state='normal');widget.delete('1.0','end');widget.insert('end',msg);widget.config(state='disabled')
    def poll(self):
        if self.folder:
            data=read(self.folder/'result.json',{}) or {};live=read(self.folder/'live.json',{}) or {};stats=data or live.get('metrics',{});event=live.get('event',{})
            if self.proc and self.proc.poll() is not None:self.proc=None
            if self.proc and self.stop_at and time.monotonic()-self.stop_at>12:self.proc.terminate();self.stop_at=None
            state=data.get('state') or ('STOPPING' if self.stop_at and self.proc else event.get('state','RUNNING') if self.proc else 'EXITED')
            if not self.proc and not data:state='NO REPORT'
            self.labels['state'].config(text=state,fg='#ff9c8c' if state in ('FAILED','NO REPORT') else ACCENT)
            for k in ('verified_parts','correct_routes','cart_arrivals'):self.labels[k].config(text=str(stats.get(k,'—')))
            self.detail.config(text=(data.get('error') or event.get('error') or 'Contact-verified Panda lab • color inspection • preloaded cart')[:160])
            try:
                path=self.folder/'camera.png';key=path.stat().st_mtime_ns
                if key!=self.key:self.image=tk.PhotoImage(file=str(path));self.key=key;self.paint()
            except (OSError,tk.TclError):pass
            try:log=(self.folder/'log.txt').read_text(encoding='utf8',errors='replace')[-16000:]
            except OSError:log=''
            msg=json.dumps(data or dict(metrics=stats,event=event),indent=2)
            if (msg,log)!=self.last:self.last=(msg,log);self.put(self.metrics,msg);self.put(self.logs,log);self.logs.see('end')
        if self.closing and not self.proc:self.r.destroy();return
        self.r.after(300,self.poll)
    def close(self):
        if self.proc:
            if not messagebox.askyesno('Close','Stop current simulation first?'):return
            self.stop();self.closing=True
        else:self.r.destroy()
if __name__=='__main__':
    r=tk.Tk();Studio(r);r.mainloop()
