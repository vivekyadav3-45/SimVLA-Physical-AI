"""SimVLA 11.0 native GUI; legacy production remains 10.0."""
import sys, subprocess, uuid, json
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
from run_native100 import Desk as Base, ROOT, BG, PANEL, INK, MINT, MUTED
from coord110 import MODES,parse
from native91_camera import read

COMMANDS={'Parallel inspection':'run parallel inspection','Obstacle challenge':'run obstacle challenge',
          'Buffered handover':'handover object from a to b','Shared conveyor':'service shared conveyor',
          'Adaptive dispatch':'run adaptive dispatch','Vision transfer':'inspect and transfer object'}

class Desk(Base):
    def __init__(self,root):
        self.collab_active=False
        super().__init__(root)
        root.title('SimVLA 11.0 | Native Factory Operations')
        def labels(w):
            for child in w.winfo_children():
                if isinstance(child,tk.Label) and '10.0    •' in str(child.cget('text')):
                    child.configure(text='11.0    •    SIMULATION ONLY')
                labels(child)
        labels(root)

    def add_labs(self):
        super().add_labs()
        tab=tk.Frame(self.tabs,bg=PANEL,padx=12,pady=8)
        self.tabs.insert(2,tab,text='Collaboration 11')
        tk.Label(tab,text='Collaborative robotics lab',bg=PANEL,fg=INK,font=('Segoe UI',17,'bold')).pack(anchor='w')
        tk.Label(tab,text='One real PyBullet workspace • Two Panda arms • Experimental, separate from production',bg=PANEL,fg=MUTED).pack(anchor='w',pady=5)
        bar=tk.Frame(tab,bg=PANEL);bar.pack(fill='x',pady=4)
        self.scenario=tk.StringVar(value='Parallel inspection')
        choice=ttk.Combobox(bar,textvariable=self.scenario,values=list(COMMANDS),state='readonly',width=22)
        choice.pack(side='left',padx=4)
        self.command=tk.StringVar(value=COMMANDS[self.scenario.get()])
        choice.bind('<<ComboboxSelected>>',lambda e:self.command.set(COMMANDS[self.scenario.get()]))
        tk.Label(bar,text='Motion jobs',bg=PANEL,fg=MUTED).pack(side='left',padx=5)
        self.jobs=tk.StringVar(value='4')
        ttk.Combobox(bar,textvariable=self.jobs,values=['2','4','6','8'],state='readonly',width=4).pack(side='left')
        self.learned=tk.BooleanVar(value=False)
        tk.Checkbutton(bar,text='Learned dispatch',variable=self.learned,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL).pack(side='left',padx=8)
        line=tk.Frame(tab,bg=PANEL);line.pack(fill='x',pady=4)
        tk.Entry(line,textvariable=self.command,font=('Segoe UI',11)).pack(side='left',fill='x',expand=True,padx=4,ipady=5)
        for label,action,color in [('Run scenario',self.launch_collab,MINT),('Stop',self.stop_lab,'#254457'),
                                    ('Train scheduler',self.train_scheduler,'#254457'),('Benchmark',self.benchmark,'#254457')]:
            tk.Button(line,text=label,command=action,bg=color,fg=BG if color==MINT else INK,relief='flat',padx=9,pady=5).pack(side='left',padx=3)
        tk.Label(tab,text='The scenario opens an interactive 3D window. Handover uses a verified buffer; conveyor stops at pick gate. Training uses an abstract scheduler.',bg=PANEL,fg=MUTED,wraplength=920,justify='left').pack(anchor='w',pady=6)
        self.collab_status=tk.Label(tab,text='Ready',bg=PANEL,fg=MINT,anchor='w',font=('Segoe UI',11,'bold'))
        self.collab_status.pack(fill='x')
        frame=tk.Frame(tab,bg=BG);frame.pack(fill='both',expand=True)
        scroll=tk.Scrollbar(frame);scroll.pack(side='right',fill='y')
        self.collab_text=tk.Text(frame,bg=BG,fg=INK,wrap='word',height=10,font=('Consolas',10),yscrollcommand=scroll.set)
        self.collab_text.pack(fill='both',expand=True);scroll.config(command=self.collab_text.yview)
        self.collab_text.insert('end','Choose a scenario and click Run scenario.');self.collab_text.configure(state='disabled')
        self.collab_last=''

    def busy(self):
        return self.c.proc or self.c.queue or self.lab_proc or self.training

    def launch_lab(self,transfer):
        if not self.busy():self.collab_active=False
        return super().launch_lab(transfer)

    def start_tool(self,script,group,args):
        if self.busy():
            messagebox.showinfo('Collaboration','Finish production, training, and all queued/lab work first.');return
        folder=ROOT/'reports'/group/uuid.uuid4().hex
        folder.mkdir(parents=True)
        self.lab_folder=folder;self.collab_active=True
        self.collab_status.config(text='Running • '+script)
        try:
            with (folder/'log.txt').open('wb') as log:
                self.lab_proc=subprocess.Popen([sys.executable,'-u',str(ROOT/script),'--output',str(folder),*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        except OSError as e:
            self.collab_status.config(text='Launch failed')
            messagebox.showerror('Collaboration',str(e))

    def launch_collab(self):
        try:
            mode=parse(self.command.get());jobs=int(self.jobs.get())
            if mode=='obstacle' and jobs<4:raise ValueError('Obstacle challenge needs at least four motion jobs.')
            args=['--gui','--mode',mode,'--jobs',str(jobs)]
            if mode=='dispatch' and self.learned.get():
                models=sorted((ROOT/'reports'/'collab110_training').glob('*/result.json'),key=lambda f:f.stat().st_mtime,reverse=True)
                model=next((p for p in models if (read(p,{}) or {}).get('success')),None)
                if not model:raise ValueError('Train scheduler first.')
                args.extend(['--policy',str(model)])
            self.start_tool('collab110.py','collab110',args)
        except (OSError,ValueError) as e:messagebox.showerror('Collaboration',str(e))

    def train_scheduler(self):
        self.start_tool('rl110.py','collab110_training',[])

    def benchmark(self):
        self.start_tool('benchmark_native110.py','collab110_benchmarks',[])

    def poll_lab(self):
        super().poll_lab()
        if getattr(self,'collab_active',False) and hasattr(self,'collab_text') and self.lab_folder:
            if self.lab_last!=self.collab_last:
                self.collab_last=self.lab_last
                self.collab_text.configure(state='normal');self.collab_text.delete('1.0','end')
                self.collab_text.insert('end',self.collab_last);self.collab_text.see('end');self.collab_text.configure(state='disabled')
            r=read(self.lab_folder/'result.json',{}) or {}
            live=read(self.lab_folder/'live.json',{}) or {}
            state=r.get('state') or live.get('event',{}).get('state') or ('Running' if self.lab_proc else 'Exited without result (see log)')
            self.collab_status.config(text=f'{state}  •  {self.lab_folder.name}')

    def train(self):
        if self.lab_proc:return messagebox.showinfo('Training','Finish the collaboration task first.')
        return super().train()

    def expand(self):
        super().expand()
        if self.popup and self.popup.winfo_exists():self.popup.title('SimVLA 11.0 | Live physics cameras')

if __name__=='__main__':
    root=tk.Tk();app=Desk(root)
    if '--check-window' in sys.argv:root.after(1200,root.destroy)
    root.mainloop()
