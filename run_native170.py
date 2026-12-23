"""Native SimVLA research studio. Legacy 11.0 remains available unchanged."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
import subprocess,sys,uuid,json,os
from native91_camera import read
ROOT=Path(__file__).resolve().parent
BG='#101820';PANEL='#1b2933';INK='#e8eef0';MUTED='#9eb0b9';ACCENT='#69dfb5'
MODES={
 'Multi-arm inspection':('factory170.py',['--scenario','inspection']),
 'Continuous feed — no grasp':('factory170.py',['--scenario','conveyor']),
 'Unavailable station test':('factory170.py',['--scenario','fault']),
 'Buffered handover (11.0)':('collab110.py',['--mode','handover']),
 'RGB-D transfer (11.0)':('collab110.py',['--mode','vision']),
 'Train synthetic vision model':('intelligence170.py',['--mode','vision']),
 'Compare workload schedules':('intelligence170.py',['--mode','workload']),
 'Train physics slider RL':('physics_rl170.py',[]),
 'Export recorded telemetry':('intelligence170.py',['--mode','export']),
 'Audit previous reports':('intelligence170.py',['--mode','audit']),
 'Benchmark experiments':('benchmark170.py',[])}
class Studio:
    def __init__(self,r):
        self.r=r;r.title('SimVLA 17.0 | Factory Research Studio — Preview');r.geometry('1360x850');r.minsize(920,650);r.configure(bg=BG)
        self.proc=None;self.folder=None;self.image=None;self.frame_key=None;self.last='';self.legacy=None;self.closing=False
        style=ttk.Style(r);style.theme_use('clam');style.configure('TCombobox',padding=6)
        top=tk.Frame(r,bg=BG,padx=24,pady=16);top.pack(fill='x')
        tk.Label(top,text='SimVLA / Factory Research Studio',font=('Segoe UI',22,'bold'),bg=BG,fg=INK).pack(side='left')
        tk.Label(top,text='17.0 PREVIEW  •  SIMULATION ONLY',font=('Segoe UI',11,'bold'),bg=BG,fg=ACCENT).pack(side='right')
        body=tk.Frame(r,bg=BG,padx=18,pady=4);body.pack(fill='both',expand=True)
        body.columnconfigure(1,weight=1);body.rowconfigure(0,weight=1)
        left=tk.Frame(body,bg=PANEL,padx=13,pady=14,width=290);left.grid(row=0,column=0,sticky='ns',padx=(0,12));left.grid_propagate(False)
        # Pack children: width is requested by the controls, fixed sidebar via grid.
        left.pack_propagate(False);left.configure(width=300)
        def label(t):tk.Label(left,text=t,bg=PANEL,fg=MUTED,font=('Segoe UI',10),anchor='w').pack(fill='x',pady=(12,4))
        label('EXPERIMENT')
        self.mode=tk.StringVar(value=next(iter(MODES)))
        ttk.Combobox(left,textvariable=self.mode,values=list(MODES),state='readonly',width=27).pack(fill='x')
        label('ROBOTS (new factory lab)')
        self.robots=tk.StringVar(value='4');ttk.Combobox(left,textvariable=self.robots,values=['2','3','4'],state='readonly').pack(fill='x')
        label('CYCLES')
        self.cycles=tk.StringVar(value='2');ttk.Combobox(left,textvariable=self.cycles,values=['1','2','3','4'],state='readonly').pack(fill='x')
        self.gui=tk.BooleanVar(value=True)
        tk.Checkbutton(left,text='Open interactive 3D window',variable=self.gui,bg=PANEL,fg=INK,activebackground=PANEL,selectcolor=BG).pack(anchor='w',pady=12)
        def btn(t,fn,c='#304753',fg=INK):
            tk.Button(left,text=t,command=fn,bg=c,fg=fg,font=('Segoe UI',11,'bold'),relief='flat',pady=9).pack(fill='x',pady=4)
        btn('Run experiment',self.launch,ACCENT,BG);btn('Stop / close 3D',self.stop);btn('Open results folder',self.open_results);btn('Open legacy 11.0 production',self.open_legacy)
        tk.Label(left,text='Existing production and release logic remain unchanged. New tasks are research experiments.',wraplength=260,justify='left',bg=PANEL,fg=MUTED).pack(anchor='w',pady=15)
        view=tk.Frame(body,bg=PANEL,padx=12,pady=12);view.grid(row=0,column=1,sticky='nsew');view.rowconfigure(2,weight=3);view.rowconfigure(4,weight=2);view.columnconfigure(0,weight=1)
        self.state=tk.Label(view,text='READY',font=('Segoe UI',16,'bold'),fg=ACCENT,bg=PANEL,anchor='w');self.state.grid(row=0,column=0,sticky='ew')
        self.detail=tk.Label(view,text='Select an experiment. Captures are measured PyBullet frames, not live video.',fg=MUTED,bg=PANEL,anchor='w');self.detail.grid(row=1,column=0,sticky='ew',pady=5)
        self.canvas=tk.Canvas(view,bg=BG,highlightthickness=0,height=320);self.canvas.grid(row=2,column=0,sticky='nsew')
        self.canvas.bind('<Configure>',lambda e:self.paint())
        tk.Label(view,text='EVENTS & MEASURED RESULTS',bg=PANEL,fg=INK,font=('Segoe UI',10,'bold'),anchor='w').grid(row=3,column=0,sticky='ew',pady=(12,6))
        logs=tk.Frame(view,bg=BG);logs.grid(row=4,column=0,sticky='nsew')
        scroll=ttk.Scrollbar(logs);scroll.pack(side='right',fill='y')
        self.log=tk.Text(logs,bg=BG,fg=INK,font=('Consolas',10),height=7,wrap='word',yscrollcommand=scroll.set);self.log.pack(fill='both',expand=True);scroll.config(command=self.log.yview);self.log.config(state='disabled')
        r.protocol('WM_DELETE_WINDOW',self.close);self.poll()
    def paint(self):
        cv=self.canvas;cv.delete('all');w,h=cv.winfo_width(),cv.winfo_height()
        if self.image:
            n=max(1,int(max(self.image.width()/max(w,1),self.image.height()/max(h,1))+.999))
            self.shown=self.image.subsample(n);cv.create_image(w//2,h//2,image=self.shown)
        else:cv.create_text(w//2,h//2,text='No captured camera frame yet',fill=MUTED,font=('Segoe UI',13))
    def launch(self):
        if self.proc or (self.legacy and self.legacy.poll() is None):return messagebox.showinfo('Busy','Stop or finish the active application first.')
        script,opts=MODES[self.mode.get()];opts=list(opts)
        if script=='factory170.py':opts+=['--robots',self.robots.get(),'--cycles',self.cycles.get()]
        if script in ('factory170.py','collab110.py') and self.gui.get():opts+=['--gui']
        if self.mode.get()=='Export recorded telemetry':
            path=filedialog.askopenfilename(initialdir=ROOT/'reports',title='Choose trace.json',filetypes=[('Trace JSON','*.json')])
            if not path:return
            opts+=['--source',path]
        self.folder=ROOT/'reports'/'research170'/uuid.uuid4().hex;self.folder.mkdir(parents=True)
        self.image=None;self.frame_key=None;self.last='';self.paint();self.state.config(text='STARTING')
        try:
            with (self.folder/'log.txt').open('wb') as f:
                self.proc=subprocess.Popen([sys.executable,'-u',str(ROOT/script),'--output',str(self.folder),*opts],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
        except OSError as e:self.state.config(text='LAUNCH FAILED');messagebox.showerror('Launch',str(e))
    def stop(self):
        if self.proc and self.folder:(self.folder/'stop.request').touch();self.state.config(text='STOP REQUESTED')
    def open_results(self):
        if not self.folder:return messagebox.showinfo('Results','Start an experiment first.')
        if hasattr(os,'startfile'):os.startfile(str(self.folder))
        else:messagebox.showinfo('Results',str(self.folder))
    def open_legacy(self):
        if self.proc or (self.legacy and self.legacy.poll() is None):return messagebox.showinfo('Busy','Finish the current experiment first.')
        self.legacy=subprocess.Popen([sys.executable,str(ROOT/'run_native110.py')],cwd=ROOT)
    def poll(self):
        if self.folder:
            data=read(self.folder/'result.json',{}) or {};live=read(self.folder/'live.json',{}) or {}
            if self.proc and self.proc.poll() is not None:self.proc=None
            state=data.get('state') or live.get('event',{}).get('state') or ('RUNNING' if self.proc else 'EXITED WITHOUT REPORT')
            if self.proc and data:state+=' • closing process'
            self.state.config(text=state,fg=ACCENT if data.get('success') or self.proc else '#efad91')
            self.detail.config(text=self.folder.name+'  •  '+str(data.get('scope','simulation experiment')))
            try:log=(self.folder/'log.txt').read_text(encoding='utf8',errors='replace')[-10000:]
            except OSError:log=''
            msg=log+('\nFINAL RESULT\n'+json.dumps(data,indent=2)[:15000] if data else '')
            if msg!=self.last:
                self.last=msg;self.log.config(state='normal');self.log.delete('1.0','end');self.log.insert('end',msg);self.log.see('end');self.log.config(state='disabled')
            try:
                images=list(self.folder.glob('*.png'));latest=max(images,key=lambda p:p.stat().st_mtime_ns) if images else None
                if latest and latest!=self.frame_key:
                    self.image=tk.PhotoImage(file=str(latest));self.frame_key=latest;self.paint()
            except (OSError,tk.TclError):pass
        if self.closing and not self.proc:self.r.destroy();return
        self.r.after(250,self.poll)
    def close(self):
        if self.proc:
            if not messagebox.askyesno('Close','Stop experiment before closing?'):return
            self.stop();self.closing=True
        else:self.r.destroy()
if __name__=='__main__':
    r=tk.Tk();app=Studio(r)
    if '--check-window' in sys.argv:r.after(1200,r.destroy)
    r.mainloop()
