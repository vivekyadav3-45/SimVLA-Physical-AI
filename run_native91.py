"""Native SimVLA 9.1 dashboard with actual two-cell camera views."""
import sys,multiprocessing
if __name__=='__main__':
    multiprocessing.freeze_support()
    if '--worker' in sys.argv:
        sys.argv.remove('--worker')
        from native91_worker import main
        sys.exit(main())

import tkinter as tk
from tkinter import ttk,messagebox
import subprocess
from pathlib import Path
import run_native90 as old
from native91_core import Center, ROOT
from native91_camera import VIEWS, QUALITY, read

BG='#0b1421'
PANEL='#152437'
MINT='#56e4c0'
INK='#ecf3fb'
MUTED='#afc2d7'

class CameraPanel(tk.Frame):
    def __init__(self,parent,desk):
        super().__init__(parent,bg=BG,padx=10,pady=8)
        self.desk=desk
        self.keys={}
        self.images={}
        self.saved={}
        self.frames={}
        self.labels={}
        self.cards={}
        self.canvases={}
        self.status={}
        self.signature=None
        for i,cell in enumerate(('cell_A','cell_B')):
            card=tk.Frame(self,bg=PANEL,padx=8,pady=8)
            card.grid(row=0,column=i,sticky='nsew',padx=4)
            self.columnconfigure(i,weight=1,uniform='camera')
            header=tk.Frame(card,bg=PANEL)
            header.pack(fill='x')
            tk.Label(header,text='ROBOT '+cell[-1],bg=PANEL,fg=INK,font=('Segoe UI',13,'bold')).pack(side='left')
            label=tk.Label(header,text='Waiting',bg=PANEL,fg=MINT,font=('Segoe UI',10,'bold'))
            label.pack(side='right')
            canvas=tk.Canvas(card,bg='#101c2a',highlightthickness=0,width=400,height=300)
            canvas.pack(fill='both',expand=True,pady=8)
            status=tk.Label(card,text='Awaiting order',bg=PANEL,fg=MUTED,font=('Segoe UI',9),anchor='w')
            status.pack(fill='x')
            self.labels[cell]=label
            self.canvases[cell]=canvas
            self.cards[cell]=card
            self.status[cell]=status
            canvas.bind('<Configure>',lambda e,c=cell:self.paint(c))
        self.rowconfigure(0,weight=1)

    def paint(self,cell):
        canvas=self.canvases[cell]
        canvas.delete('all')
        width,height=canvas.winfo_width(),canvas.winfo_height()
        img=self.saved.get(cell)
        if img:
            # Tk 8.6 supports integer ratios. Use the largest simple ratio
            # that fits, at most native rendered resolution.
            ratio=min(width/img.width(),height/img.height(),1.)
            if ratio>=1:
                shown=img
            elif ratio>=.75:
                shown=img.zoom(3).subsample(4)
            elif ratio>=.5:
                shown=img.subsample(2)
            else:
                shown=img.subsample(max(2,int(1/max(ratio,.01)+.999)))
            self.images[cell]=shown
            canvas.create_image(width//2,height//2,image=shown)
        else:
            canvas.create_text(width//2,height//2,text='Waiting for camera frames',fill=MUTED,font=('Segoe UI',11),width=max(100,width-20))

    def refresh(self):
        c=self.desk.c
        cells=(c.job or {}).get('cells',int(self.desk.fields['cells'].get()))
        signature=(c.folder,cells)
        if self.signature!=signature:
            self.signature=signature
            self.keys.clear();self.images.clear();self.saved.clear();self.frames.clear()
            for cell in self.cards:
                self.paint(cell)
            if cells==1:
                self.cards['cell_B'].grid_remove()
                self.cards['cell_A'].grid_configure(columnspan=2)
            else:
                self.cards['cell_B'].grid()
                self.cards['cell_A'].grid_configure(columnspan=1)
        view=c.camera['view']
        for cell in tuple(self.cards)[:cells]:
            folder=c.folder
            info=read(folder/(cell+'.json'),{}) if folder else {}
            state=info.get('state','READY')
            self.labels[cell].configure(text=state.replace('_',' '),fg='#ff9e92' if state=='FAULT' else MINT)
            if not folder:
                self.status[cell].configure(text='Awaiting order')
                continue
            path=folder/(cell+'.'+view+'.render91.json')
            try:
                stamp=(path.stat().st_mtime_ns,path)
            except OSError:
                stamp=None
            if stamp and self.keys.get(cell)!=stamp:
                frame=read(path)
                if frame:
                    try:
                        img=tk.PhotoImage(master=self,data=frame['png'],format='png')
                        self.saved[cell]=img
                        self.keys[cell]=stamp
                        self.frames[cell]=frame
                        self.paint(cell)
                    except (tk.TclError,KeyError):
                        pass
            key=self.keys.get(cell)
            frame_view=key[1].name.split('.')[1] if key else None
            frame=self.frames.get(cell,{}) if key and key==stamp else {}
            warning=folder/(cell+'.camera_warning')
            if c.camera['quality']=='Off' and c.proc:
                msg='Rendering paused; physics continues.'
            elif not key:
                msg='No frame received yet.'
            elif frame_view!=view or not frame:
                msg='Showing previous camera • waiting for '+view
            else:
                tag='FINAL FRAME' if frame.get('state') in ('COMPLETE','FAULT','STOPPED') else 'LAST FRAME' if not c.proc or c.state in ('Pause requested','Stopping') else 'LIVE'
                msg=f"{tag}  •  {view}  •  t = {frame.get('sim_time_s',0):.2f} s  •  {frame.get('width','?')} × {frame.get('height','?')}"
            if warning.exists():
                msg+='  |  Camera warning (see session files)'
            self.status[cell].configure(text=msg)

class Desk(old.Desk):
    def __init__(self,r):
        old.Center=Center
        super().__init__(r)
        r.title('SimVLA 9.1  |  Native Factory Operations')
        # Retain all original tabs and controls, adding a first-class camera tab.
        body=self.canvas.master.master.master
        for widget in body.winfo_children():
            if isinstance(widget,tk.Frame):
                for child in widget.winfo_children():
                    if isinstance(child,tk.Label) and '9.0' in child.cget('text'):
                        child.configure(text='9.1    •    SIMULATION ONLY')
        self.tabs=self.canvas.master.master
        self.live=tk.Frame(self.tabs,bg=BG)
        self.tabs.insert(0,self.live,text='Live 3D')
        controls=tk.Frame(self.live,bg=PANEL,padx=8,pady=6)
        controls.pack(fill='x')
        self.view=tk.StringVar(value='Orbit')
        self.quality=tk.StringVar(value='Fast')
        self.native=tk.BooleanVar(value=True)
        def combo(label,var,values):
            tk.Label(controls,text=label,bg=PANEL,fg=MUTED).pack(side='left',padx=(6,4))
            w=ttk.Combobox(controls,textvariable=var,values=list(values),state='readonly',width=8)
            w.pack(side='left',padx=(0,5))
            w.bind('<<ComboboxSelected>>',self.settings)
        combo('Camera',self.view,VIEWS)
        combo('Rendering',self.quality,QUALITY)
        tk.Checkbutton(controls,text='Native window (next 1-cell run)',variable=self.native,command=self.settings,
                       bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=INK).pack(side='left',padx=4)
        def button(text,cmd):
            tk.Button(controls,text=text,command=cmd,bg='#254457',fg=INK,relief='flat',padx=10,pady=4).pack(side='left',padx=3)
        button('Expand 3D',self.expand)
        button('Train AI',self.train)
        self.monitor=CameraPanel(self.live,self)
        self.monitor.pack(fill='both',expand=True)
        explain=tk.Label(self.live,text='Actual PyBullet images  •  A and B run in separate physics clients  •  Final frames retained',
                         bg=BG,fg=MUTED,anchor='w')
        explain.pack(fill='x',padx=12,pady=(0,4))
        self.tabs.select(self.live)
        self.popup=None
        self.popup_monitor=None
        self.last_folder=None
        self.training=None
        self.settings()
        self.refresh_camera()

    def settings(self,event=None):
        self.c.native_window=self.native.get()
        self.c.set_camera(self.view.get(),self.quality.get())

    def expand(self):
        if self.popup and self.popup.winfo_exists():
            self.popup.lift();return
        self.popup=tk.Toplevel(self.root,bg=BG)
        self.popup.title('SimVLA 9.1 | Live physics cameras')
        self.popup.geometry('1100x570')
        self.popup.minsize(540,380)
        ctl=tk.Frame(self.popup,bg=PANEL,pady=5);ctl.pack(fill='x')
        for label,var,values in [('Camera',self.view,VIEWS),('Rendering',self.quality,QUALITY)]:
            tk.Label(ctl,text=label,bg=PANEL,fg=MUTED).pack(side='left',padx=6)
            w=ttk.Combobox(ctl,textvariable=var,values=list(values),state='readonly',width=10)
            w.pack(side='left');w.bind('<<ComboboxSelected>>',self.settings)
        self.popup_monitor=CameraPanel(self.popup,self)
        self.popup_monitor.pack(fill='both',expand=True)

    def train(self):
        if self.c.proc or self.c.queue:
            messagebox.showinfo('Train AI','Finish the current order and queue before training.');return
        if self.training is not None:return
        self.training=subprocess.Popen([sys.executable,'-u',str(ROOT/'train_native90.py')],
            cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.root.after(300,self.check_training)
    def check_training(self):
        if self.training.poll() is None:
            self.root.after(300,self.check_training);return
        output,_=self.training.communicate()
        if self.training.returncode==0:
            messagebox.showinfo('Training result',output)
        else:
            messagebox.showerror('Training failed',output)
        self.training=None

    def refresh_camera(self):
        try:
            if self.c.folder!=self.last_folder:
                self.last_folder=self.c.folder
                if self.c.folder:self.tabs.select(self.live)
            self.monitor.refresh()
            if self.popup and self.popup.winfo_exists() and self.popup_monitor:
                self.popup_monitor.refresh()
        except Exception as exc:
            self.status.configure(text='Camera display: '+str(exc))
        self.root.after(250,self.refresh_camera)

    def poll(self):
        super().poll()
        if hasattr(self,'live') and self.status.cget('text').startswith(('One cell','Two cells')):
            job=self.c.job or {}
            cells=job.get('cells',int(self.fields['cells'].get()))
            text='Two cells • Live PyBullet cameras' if cells==2 else 'One cell • Live PyBullet camera'
            self.status.configure(text=f"{text}   |   Queue {len(self.c.queue)} {'(held)' if self.c.held else ''}   {self.c.msg}")

if __name__=='__main__':
    root=tk.Tk()
    app=Desk(root)
    if '--check-window' in sys.argv:root.after(950,root.destroy)
    root.mainloop()
