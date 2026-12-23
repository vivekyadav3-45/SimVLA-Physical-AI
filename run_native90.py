"""Native dashboard for SimVLA 6.2. Production order control is simulation only."""
import sys,multiprocessing
if __name__=='__main__':
    multiprocessing.freeze_support()
    if '--worker' in sys.argv:
        sys.argv.remove('--worker')
        from native90_worker import main
        sys.exit(main())
import csv,json,time,os
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from native90_core import Center,history,DATA
from simvla.factory.dashboard import Dashboard

bg='#0b1421'
panel='#152437'
ink='#eaf2fc'
mint='#56e4c0'
muted='#aec2d7'

def export_csv(report,path):
    keys=['name','kind','predicted_kind','height_m','expected_bin','decision','actual_bin','verified','cycle_seconds','message']
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['cell',*keys])
        for c in report['cells']:
            for row in c['rows']:
                vals=[row.get(k) for k in keys]
                w.writerow([c['cell'],*[("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for v in vals]])

class Desk:
    def __init__(self,r):
        self.root=r
        self.c=Center()
        self.cache={}
        self.last=None
        self.closing=False
        r.title('SimVLA 9.0   |   Native Factory Operations')
        r.geometry('1240x800')
        r.minsize(1060,660)
        r.configure(bg=bg)
        style=ttk.Style(r)
        style.theme_use('clam')
        style.configure('.',font=('Segoe UI',10))
        style.configure('TNotebook',background=bg,borderwidth=0)
        style.configure('TNotebook.Tab',padding=(14,8),background=panel,foreground=muted)
        style.map('TNotebook.Tab',background=[('selected','#254457')],foreground=[('selected',mint)])
        style.configure('TCombobox',padding=5)
        style.configure('TEntry',padding=5)
        def label(parent,txt,size=10,color=ink,bold=False):
            return tk.Label(parent,text=txt,fg=color,bg=parent['bg'],font=('Segoe UI',size,'bold' if bold else 'normal'),anchor='w')
        def button(parent,txt,cmd,primary=False):
            b=tk.Button(parent,text=txt,command=cmd,bg=mint if primary else '#22374d',fg=bg if primary else ink,relief='flat',activebackground='#78dbce',font=('Segoe UI',10,'bold'),padx=12,pady=7,cursor='hand2')
            b.pack(side='left',padx=(0,6))
            return b
        body=tk.Frame(r,bg=bg)
        body.pack(fill='both',expand=True,padx=20,pady=14)
        title=tk.Frame(body,bg=bg);title.pack(fill='x')
        label(title,'SimVLA   /   Factory Operations',21,ink,True).pack(side='left')
        label(title,'9.0    •    SIMULATION ONLY',10,mint,True).pack(side='right')
        strip=tk.Frame(body,bg=bg);strip.pack(fill='x',pady=12)
        self.metrics=[]
        for i,t in enumerate(['ORDER STATE','VERIFIED','CORRECT ROUTING','ACCEPT / REJECT','PARTS PER MIN']):
            strip.columnconfigure(i,weight=1,uniform='metric')
            card=tk.Frame(strip,bg=panel,padx=12,pady=8)
            card.grid(row=0,column=i,sticky='ew',padx=(0,6))
            label(card,t,9,muted).pack(fill='x')
            m=label(card,'—',16,mint,True);m.pack(fill='x');self.metrics.append(m)
        form=tk.Frame(body,bg=panel,padx=12,pady=10);form.pack(fill='x')
        self.fields={}
        for i,(k,t,value,opts) in enumerate([
          ('mode','Process','conveyor',['conveyor','bin','cnc']),('count','Parts','4',range(1,9)),('rate','Defects %','50',None),('seed','Seed','42',None),
          ('speed','Belt m/s','0.15',['0.05','0.08','0.10','0.12','0.15']),('cells','Cells','1',['1','2']),('delay','Delay (min)','0',None),('adaptive','Policy','Baseline',['Baseline','Adaptive'])]):
            form.columnconfigure(i,weight=1)
            label(form,t,9,muted).grid(row=0,column=i,sticky='w')
            var=tk.StringVar(value=value);self.fields[k]=var
            w=ttk.Combobox(form,textvariable=var,state='readonly',values=list(opts),width=12 if k=='mode' else 7) if opts else ttk.Entry(form,textvariable=var,width=8)
            w.grid(row=1,column=i,sticky='ew',padx=(0,9),pady=4)
        bar=tk.Frame(body,bg=bg);bar.pack(fill='x',pady=10)
        self.start=button(bar,'▶  Start order',lambda:self.action('start'),True)
        self.pause=button(bar,'Pause',lambda:self.action('resume' if self.c.state=='Pause requested' else 'pause'))
        self.stop=button(bar,'Stop',lambda:self.action('stop'));self.stop.configure(fg='#ffaaa0')
        button(bar,'Add to queue',lambda:self.action('enqueue'))
        button(bar,'Resume queue',lambda:self.action('continue'))
        button(bar,'Clear queue',lambda:self.action('clear'))
        button(bar,'Export CSV',self.export)
        button(bar,'Reports',lambda:os.startfile(str(DATA)))
        line=tk.Frame(body,bg=bg)
        line.pack(fill='x',pady=(0,6))
        self.command=tk.StringVar(value='sort 4 parts with 50% defects on 1 arm')
        ttk.Entry(line,textvariable=self.command).pack(side='left',fill='x',expand=True)
        def apply_command():
            from ops90 import parse
            try:
                for k,v in parse(self.command.get()).items():self.fields[k].set(v)
            except ValueError as exc:messagebox.showerror('Command',str(exc))
        button(line,'Apply command',apply_command)
        def batch():
            if self.c.proc or self.c.queue:return messagebox.showinfo('Batch','Finish the current queue first.')
            from native90_core import spec
            d={k:v.get() for k,v in self.fields.items()}
            try:
                jobs=[spec(dict(d,seed=int(d['seed'])+i)) for i in range(3)]
                self.c.queue.extend(dict(job=j,at=time.time()) for j in jobs)
                self.c.held=False
            except ValueError as exc:messagebox.showerror('Batch',str(exc))
        button(line,'Run 3 orders',batch)
        self.status=label(body,'',10,muted);self.status.pack(fill='x',pady=(0,8))
        tabs=ttk.Notebook(body);tabs.pack(fill='both',expand=True)
        twin=tk.Frame(tabs,bg=panel,padx=8,pady=8);tabs.add(twin,text='Digital twin')
        self.selected=tk.StringVar(value='cell_A')
        ttk.Combobox(twin,textvariable=self.selected,values=['cell_A','cell_B'],state='readonly',width=10).pack(anchor='w')
        self.canvas=tk.Canvas(twin,height=180,bg='#162638',highlightthickness=0);self.canvas.pack(fill='both',expand=True)
        self.twin_status=tk.StringVar()
        tk.Label(twin,textvariable=self.twin_status,bg=panel,fg=muted).pack(anchor='w')
        self.text={}
        for t in ['Intelligence','Insights','Inspection','Activity','Queue','Final report','MES history','Fault log']:
            pane=tk.Frame(tabs,bg=panel);tabs.add(pane,text=t)
            w=tk.Text(pane,bg=panel,fg=ink,relief='flat',font=('Consolas',10),padx=14,pady=12,wrap='word',height=6,width=50)
            scroll=ttk.Scrollbar(pane,command=w.yview)
            scroll.pack(side='right',fill='y');w.configure(yscrollcommand=scroll.set,state='disabled');w.pack(fill='both',expand=True)
            self.text[t]=w
        self.save=None
        r.protocol('WM_DELETE_WINDOW',self.close)
        self.poll()
    def action(self,key):
        try:
            self.c.action(dict(action=key,**{k:v.get() for k,v in self.fields.items()}))
            if key=='start':self.selected.set('cell_A')
        except Exception as exc:messagebox.showerror('Order',str(exc))
    def export(self):
        if not self.save:return messagebox.showinfo('CSV','Wait for a completed report.')
        dest=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='parts_'+self.save['order_id'][:8]+'.csv')
        if dest:
            try:export_csv(self.save,dest)
            except OSError as e:messagebox.showerror('CSV',str(e))
    def fill(self,t,value):
        if self.cache.get(t)==value:return
        self.cache[t]=value
        w=self.text[t];w.config(state='normal');w.delete('1.0','end');w.insert('end',value);w.config(state='disabled')
    def close(self):
        if (self.c.proc or self.c.queue) and not messagebox.askyesno('Exit','Stop the simulation and discard queued orders?'):return
        self.closing=True;self.c.queue.clear()
        if self.c.proc and self.c.state!='Stopping':self.action('stop')
    def poll(self):
        try:
            self.c.tick()
            if self.closing and not self.c.proc:return self.root.destroy()
            x=self.c.snapshot(self.selected.get());r=x['report'] if 'report' in x else None
            self.save=r
            k=r['kpi'] if r else {}
            v=sum(c.get('verified',0) for c in x['cells'])
            job=x['job'] or {}
            values=[{'Pause requested':'Pausing'}.get(x['state'],x['state']),f"{k.get('verified',v)} / {job['count']}" if job else '—',
                f"{k['task_success_rate']:.0%}" if k else '—',f"{k['accept']} / {k['reject']}" if k else '—',f"{k['parts_per_minute']:.2f}" if k else '—']
            for widget,val in zip(self.metrics,values):widget.configure(text=val)
            self.metrics[0].configure(fg='#ff9c91' if x['state'] in ('FAILED','ABORTED') else mint)
            self.start.configure(state='disabled' if x['active'] or x['queue'] else 'normal')
            for b in (self.stop,self.pause):b.configure(state='normal' if x['active'] and x['state']!='Stopping' else 'disabled')
            self.pause.configure(text='Resume' if x['state']=='Pause requested' else 'Pause')
            cells=job.get('cells') if x['active'] else int(self.fields['cells'].get())
            line='One cell  •  Interactive PyBullet window' if cells==1 else 'Two cells  •  Headless simulation'
            self.status.configure(text=f"{line}    |    Queue {len(x['queue'])} {'(held)' if x['held'] else ''}    {x['message']}")
            cell=next((c for c in x['cells'] if c.get('cell')==self.selected.get()),{})
            frame=x.get('frame') or {}
            Dashboard.draw(self,{**frame,**cell,**(frame if x['active'] else {}),'state':cell.get('state','Ready')})
            from ops90 import summarize
            self.fill('Intelligence',summarize(x))
            from ops80 import analytics
            self.fill('Insights',analytics(x,time.monotonic()-getattr(self.c,'started',time.monotonic())))
            self.fill('Inspection','Part ID            Class        Height       Decision\n\n'+'\n'.join(f'{n:19}{a:13}{b*1000:5.1f} mm     {c}' for n,(a,b,c) in x.get('vision',{}).items()))
            self.fill('Activity','\n'.join(f"{time.strftime('%H:%M:%S',time.localtime(t))}   {c}    {s}   {a.get('part','')} {a.get('destination','')}" for t,c,s,a in x['events']))
            self.fill('Queue','\n'.join(time.ctime(q['at'])+'   '+str(q['job']) for q in x['queue']) or 'No pending orders.')
            self.fill('Final report',json.dumps(r,indent=2) if r else 'Waiting for results.')
            self.fill('Fault log',x.get('warning','')+'\n'+x.get('log',''))
            key=(self.c.folder,self.c.state)
            if self.last!=key:
                self.fill('MES history','\n'.join(f"{time.ctime(h['date'])}   {h['id'][:8]}   {h['status']:10}   {h['spec']['mode']:10}   Verified {h['kpi'].get('verified','—')}" for h in history()))
                self.last=key
        except Exception as exc:
            self.status.configure(text=str(exc))
            self.c.held=True
        self.root.after(240,self.poll)

if __name__=='__main__':
    root=tk.Tk()
    app=Desk(root)
    if '--check-window' in sys.argv:root.after(950,root.destroy)
    root.mainloop()
