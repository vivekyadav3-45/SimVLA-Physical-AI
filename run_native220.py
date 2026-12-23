"""Native SimVLA 22 preview with grid editor, measured results and retained 17.0."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
import sys,subprocess,uuid,json,os
from pathlib import Path
from navigation220 import W,H,DEFAULT,STATIONS,validate,command,astar
from native91_camera import read,write
ROOT=Path(__file__).resolve().parent
BG='#111a25';PANEL='#1a2939';INK='#edf4f8';MUTED='#aabcc9';ACCENT='#65e3b5'
MODES={
 'Route planner (offline)':('navigation220.py',['--preview']),
 'Mobile robot delivery':('navigation220.py',[]),
 'Blocked route / replan':('navigation220.py',['--replan']),
 'RGB inspection and tracking':('vision220.py',[]),
 'YOLO local image inference':('vision220.py',[]),
 'Learn from route demonstrations':('learning220.py',[]),
 'Export ROS-shaped telemetry':('telemetry220.py',[]),
 'Benchmark new experiments':('benchmark220.py',[])}
class Studio:
    def __init__(self,r):
        self.r=r;r.title('SimVLA 22.0 | Robotics Research Studio — Preview');r.geometry('1380x820');r.minsize(960,620);r.configure(bg=BG)
        self.proc=None;self.legacy=None;self.folder=None;self.image=None;self.frame=None;self.data={};self.live={};self.last='';self.closing=False;self.blocked=set(DEFAULT);self.route=[]
        style=ttk.Style(r);style.theme_use('clam');style.configure('TNotebook',background=BG,borderwidth=0);style.configure('TNotebook.Tab',padding=(14,7));style.configure('TCombobox',padding=4)
        top=tk.Frame(r,bg=BG,padx=18,pady=12);top.pack(fill='x')
        tk.Label(top,text='SimVLA / Robotics Research Studio',font=('Segoe UI',21,'bold'),bg=BG,fg=INK).pack(side='left')
        tk.Label(top,text='22.0 PREVIEW   •   SIMULATION ONLY',bg=BG,fg=ACCENT,font=('Segoe UI',10,'bold')).pack(side='right')
        body=tk.Frame(r,bg=BG,padx=16,pady=6);body.pack(fill='both',expand=True)
        left=tk.Frame(body,bg=PANEL,width=310,padx=12,pady=12);left.pack(side='left',fill='y',padx=(0,10));left.pack_propagate(False)
        def label(t):tk.Label(left,text=t,bg=PANEL,fg=MUTED,anchor='w').pack(fill='x',pady=(10,3))
        def btn(t,f,main=False):tk.Button(left,text=t,command=f,bg=ACCENT if main else '#314759',fg=BG if main else INK,relief='flat',pady=7,font=('Segoe UI',10,'bold')).pack(fill='x',pady=3)
        label('EXPERIMENT');self.mode=tk.StringVar(value='Mobile robot delivery')
        combo=ttk.Combobox(left,textvariable=self.mode,values=list(MODES),state='readonly',width=25);combo.pack(fill='x')
        combo.bind('<<ComboboxSelected>>',self.mode_changed)
        label('NAVIGATION COMMAND');self.cmd=tk.StringVar(value='deliver cargo from dock to assembly')
        self.entry=tk.Entry(left,textvariable=self.cmd,font=('Segoe UI',10));self.entry.pack(fill='x',ipady=5)
        tk.Label(left,text='Stations: dock, assembly, inspection, storage',bg=PANEL,fg=MUTED,wraplength=270,justify='left').pack(anchor='w',pady=5)
        self.gui=tk.BooleanVar(value=True)
        self.check=tk.Checkbutton(left,text='Interactive PyBullet window',variable=self.gui,bg=PANEL,fg=INK,activebackground=PANEL,selectcolor=BG);self.check.pack(anchor='w',pady=5)
        btn('Run experiment',self.launch,True);btn('Stop / close 3D',self.stop);btn('Open results',self.open_results);btn('Open 17.0 factory studio',self.open_legacy)
        tk.Label(left,text='Layout tab: click cells to add/remove obstacles. Existing production and research apps remain unchanged.',bg=PANEL,fg=MUTED,wraplength=260,justify='left').pack(anchor='w',pady=10)
        right=tk.Frame(body,bg=PANEL,padx=10,pady=8);right.pack(side='left',fill='both',expand=True)
        header=tk.Frame(right,bg=PANEL);header.pack(fill='x')
        self.state=tk.Label(header,text='READY',bg=PANEL,fg=ACCENT,font=('Segoe UI',15,'bold'));self.state.pack(side='left')
        self.detail=tk.Label(header,text='No active experiment',bg=PANEL,fg=MUTED,anchor='w');self.detail.pack(side='left',padx=12,fill='x',expand=True)
        self.tabs=ttk.Notebook(right);self.tabs.pack(fill='both',expand=True,pady=(8,0))
        def page(t):
            f=tk.Frame(self.tabs,bg=BG);self.tabs.add(f,text=t);return f
        scene=page('Camera / scene');layout=page('Factory layout');metrics=page('Metrics & learning');logs=page('Event log')
        self.scene=tk.Canvas(scene,bg=BG,highlightthickness=0);self.scene.pack(fill='both',expand=True);self.scene.bind('<Configure>',lambda e:self.paint_scene())
        bar=tk.Frame(layout,bg=BG);bar.pack(fill='x',padx=10,pady=7)
        for t,f in [('Preview route',self.preview),('Reset layout',self.reset_layout),('Save layout',self.save_layout),('Load layout',self.load_layout)]:
            tk.Button(bar,text=t,command=f,bg='#314759',fg=INK,relief='flat',padx=10,pady=5).pack(side='left',padx=3)
        self.grid=tk.Canvas(layout,bg=BG,highlightthickness=0);self.grid.pack(fill='both',expand=True);self.grid.bind('<Configure>',lambda e:self.paint_grid());self.grid.bind('<Button-1>',self.edit_cell)
        self.chart=tk.Canvas(metrics,bg=BG,highlightthickness=0);self.chart.pack(fill='both',expand=True);self.chart.bind('<Configure>',lambda e:self.paint_metrics())
        self.log=tk.Text(logs,bg=BG,fg=INK,font=('Consolas',10),wrap='word',state='disabled');self.log.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(logs,command=self.log.yview);scroll.pack(side='right',fill='y');self.log.configure(yscrollcommand=scroll.set)
        r.protocol('WM_DELETE_WINDOW',self.close);self.mode_changed();self.poll()
    def mode_changed(self,e=None):
        name=self.mode.get();self.entry.configure(state='normal' if name in list(MODES)[:3] else 'disabled')
        self.check.configure(state='normal' if name in ('Mobile robot delivery','Blocked route / replan','RGB inspection and tracking') else 'disabled')
        if not self.proc:self.tabs.select(1 if name in list(MODES)[:3] else 2 if name=='Learn from route demonstrations' else 0)
    def paint_scene(self):
        c=self.scene;c.delete('all');w,h=c.winfo_width(),c.winfo_height()
        if self.image:
            n=max(1,int(max(self.image.width()/max(w,1),self.image.height()/max(h,1))+.999));self.shown=self.image.subsample(n)
            c.create_image(w//2,h//2,image=self.shown)
        else:c.create_text(w//2,h//2,text='Camera snapshots appear during physics experiments.\nFor planning, training and export, use the other tabs.',fill=MUTED,justify='center',font=('Segoe UI',13))
    def grid_geom(self):
        w,h=self.grid.winfo_width(),self.grid.winfo_height();size=max(1,min((w-60)/W,(h-70)/H))
        return (w-W*size)/2,(h-H*size)/2,size
    def paint_grid(self):
        c=self.grid;c.delete('all');x0,y0,s=self.grid_geom()
        for x in range(W):
            for y in range(H):
                pos=(x,y);x1=x0+x*s;y1=y0+(H-1-y)*s
                fill='#3e4d5c' if pos in self.blocked else '#203341'
                if pos in self.route:fill='#276f80'
                names=[n for n,p in STATIONS.items() if p==pos]
                if names:fill='#297c62'
                c.create_rectangle(x1,y1,x1+s,y1+s,fill=fill,outline=BG,width=2)
                if names:c.create_text(x1+s/2,y1+s/2,text=names[0][:4].upper(),fill=INK,font=('Segoe UI',max(7,int(s/6)),'bold'))
        if self.route:
            for a,b in zip(self.route,self.route[1:]):
                c.create_line(x0+(a[0]+.5)*s,y0+(H-.5-a[1])*s,x0+(b[0]+.5)*s,y0+(H-.5-b[1])*s,fill=ACCENT,width=3,arrow='last')
    def edit_cell(self,e):
        if self.proc:return
        x0,y0,s=self.grid_geom();x=int((e.x-x0)//s);y=H-1-int((e.y-y0)//s);p=(x,y)
        if 0<=x<W and 0<=y<H and p not in STATIONS.values():
            if p in self.blocked:self.blocked.remove(p)
            else:self.blocked.add(p)
            self.route=[];self.paint_grid()
    def reset_layout(self):
        if not self.proc:self.blocked=set(DEFAULT);self.route=[];self.paint_grid()
    def preview(self):
        try:
            a,b=command(self.cmd.get());self.route=astar(STATIONS[a],STATIONS[b],self.blocked) or [];self.paint_grid()
            if not self.route:messagebox.showinfo('Route','No route exists for this map.')
        except ValueError as e:messagebox.showerror('Route',str(e))
    def save_layout(self):
        p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Layout','*.json')])
        if p:write(Path(p),dict(blocked=sorted(self.blocked)))
    def load_layout(self):
        if self.proc:return
        p=filedialog.askopenfilename(filetypes=[('Layout','*.json')])
        if p:
            try:self.blocked=validate(read(p,{})['blocked']);self.route=[];self.paint_grid()
            except Exception as e:messagebox.showerror('Layout',str(e))
    def paint_metrics(self):
        c=self.chart;c.delete('all');w,h=c.winfo_width(),c.winfo_height();r=self.data or {};live=self.live or {}
        items=[(k.replace('_',' ').title(),v) for k,v in r.items() if isinstance(v,(int,float,bool)) and k!='simulation_only']
        if not items:
            for k,v in live.get('event',{}).items():
                if isinstance(v,(int,float)):items.append((k.title(),v))
        if not items and not r:c.create_text(w/2,h/2,text='Measured metrics appear when an experiment runs.',fill=MUTED);return
        y=22;cols=3;cardw=max(120,(w-35)/cols)
        for i,(k,v) in enumerate(items[:12]):
            x=10+(i%cols)*cardw;y=14+(i//cols)*74
            c.create_rectangle(x,y,x+cardw-8,y+65,fill=PANEL,outline='')
            c.create_text(x+8,y+12,text=k,anchor='nw',fill=MUTED,font=('Segoe UI',9),width=cardw-16)
            val=f'{v:.3f}' if isinstance(v,float) else str(v)
            c.create_text(x+8,y+35,text=val,anchor='nw',fill=ACCENT,font=('Segoe UI',13,'bold'))
        curve=r.get('curve') or live.get('curve') or []
        if curve and h>y+150:
            top=y+92;bottom=h-25;left=42;right=w-18
            c.create_text(left,top-12,text='Held-out action accuracy',anchor='w',fill=INK)
            c.create_rectangle(left,top,right,bottom,outline='#526675')
            pts=[]
            for i,p in enumerate(curve):pts.extend((left+(right-left)*i/max(1,len(curve)-1),bottom-(bottom-top)*p['heldout_action_accuracy']))
            if len(pts)>=4:c.create_line(*pts,fill=ACCENT,width=2)
    def launch(self):
        if self.proc or (self.legacy and self.legacy.poll() is None):return messagebox.showinfo('Busy','Finish current experiment or close 17.0 first.')
        name=self.mode.get();script,args=MODES[name];args=list(args)
        if script=='navigation220.py':
            try:command(self.cmd.get())
            except ValueError as e:return messagebox.showerror('Command',str(e))
            args+=['--command',self.cmd.get()]
        if name=='YOLO local image inference':
            if not messagebox.askyesno('Model safety','Use only checkpoint files you trust. Continue with local weights?'):return
            weights=filedialog.askopenfilename(filetypes=[('YOLO weights','*.pt *.onnx')]);source=filedialog.askopenfilename(filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.bmp')]) if weights else ''
            if not weights or not source:return
            args+=['--weights',weights,'--source',source]
        if script=='telemetry220.py':
            path=filedialog.askopenfilename(initialdir=ROOT/'reports',title='Select a recorded 17.0 trace.json',filetypes=[('JSON','*.json')])
            if not path:return
            args+=['--source',path]
        if self.gui.get() and name in ('Mobile robot delivery','Blocked route / replan','RGB inspection and tracking'):args+=['--gui']
        self.folder=ROOT/'reports'/'research220'/uuid.uuid4().hex;self.folder.mkdir(parents=True)
        if script=='navigation220.py':
            p=self.folder/'layout.json';write(p,dict(blocked=sorted(self.blocked)));args+=['--layout',str(p)]
        self.image=None;self.frame=None;self.data={};self.live={};self.last='';self.route=[];self.paint_grid();self.paint_scene();self.paint_metrics()
        self.tabs.select(1 if name=='Route planner (offline)' else 0 if name in ('Mobile robot delivery','Blocked route / replan','RGB inspection and tracking','YOLO local image inference') else 2)
        try:
            with (self.folder/'log.txt').open('wb') as log:self.proc=subprocess.Popen([sys.executable,'-u',str(ROOT/script),'--output',str(self.folder),*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            self.state.config(text='STARTING',fg=ACCENT)
        except OSError as e:messagebox.showerror('Launch',str(e))
    def stop(self):
        if self.proc:(self.folder/'stop.request').touch();self.state.config(text='STOP REQUESTED')
    def open_results(self):
        if not self.folder:return messagebox.showinfo('Results','Run an experiment first.')
        if hasattr(os,'startfile'):os.startfile(str(self.folder))
        else:messagebox.showinfo('Results',str(self.folder))
    def open_legacy(self):
        if self.proc or (self.legacy and self.legacy.poll() is None):return messagebox.showinfo('Busy','Finish the current process.')
        self.legacy=subprocess.Popen([sys.executable,str(ROOT/'run_native170.py')],cwd=ROOT)
    def poll(self):
        if self.folder:
            r=read(self.folder/'result.json',{}) or {};live=read(self.folder/'live.json',{}) or {};plan=read(self.folder/'plan.json',{}) or {}
            if self.proc and self.proc.poll() is not None:self.proc=None
            state=r.get('state') or live.get('event',{}).get('state') or ('RUNNING' if self.proc else 'EXITED WITHOUT REPORT')
            self.state.config(text=state+(' • closing' if r and self.proc else ''),fg=ACCENT if self.proc or r.get('success') else '#ff9d95')
            self.detail.config(text=self.folder.name+' • '+str(r.get('scope','measured experiment'))[:92])
            if r!=self.data or live!=self.live:self.data=r;self.live=live;self.paint_metrics()
            if plan and [tuple(p) for p in plan.get('route',[])]!=self.route:self.route=[tuple(p) for p in plan['route']];self.paint_grid()
            try:
                files=list(self.folder.glob('*.png'));latest=max(files,key=lambda p:p.stat().st_mtime_ns) if files else None
                if latest and latest!=self.frame:self.image=tk.PhotoImage(file=str(latest));self.frame=latest;self.paint_scene()
                txt=(self.folder/'log.txt').read_text(encoding='utf8',errors='replace')[-10000:]
                msg=txt+('\nFINAL RESULT\n'+json.dumps({k:v for k,v in r.items() if k!='curve'},indent=2)[:16000] if r else '')
                if msg!=self.last:self.last=msg;self.log.config(state='normal');self.log.delete('1.0','end');self.log.insert('end',msg);self.log.see('end');self.log.config(state='disabled')
            except (OSError,tk.TclError):pass
        if self.closing and not self.proc:self.r.destroy();return
        self.r.after(300,self.poll)
    def close(self):
        if self.proc:
            if not messagebox.askyesno('Exit','Stop current experiment?'):return
            self.stop();self.closing=True
        else:self.r.destroy()
if __name__=='__main__':
    r=tk.Tk();Studio(r)
    if '--check-window' in sys.argv:r.after(1200,r.destroy)
    r.mainloop()
