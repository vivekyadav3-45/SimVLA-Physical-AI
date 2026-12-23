import sys, os, time, threading, json, sqlite3, uuid, subprocess, secrets, webbrowser, csv, io, math
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'reports'/'native90'
DB=ROOT/'reports'/'factory_mes.sqlite3'
lock=threading.RLock()
token=secrets.token_hex(24)
def read(p,default=None):
    try:return json.loads(p.read_text(encoding='utf8'))
    except (OSError,ValueError):return default
def write(p,obj):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj),encoding='utf8')
    for i in range(10):
        try:os.replace(tmp,p);return
        except PermissionError:time.sleep(.03)
    os.replace(tmp,p)
def history():
    if not DB.exists():return []
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True,timeout=1) as db:
        return [dict(id=k,date=t,status=s,spec=json.loads(a),kpi=json.loads(b or '{}') or {}) for k,t,s,a,b in db.execute('SELECT id,created,status,spec,summary FROM orders ORDER BY created DESC LIMIT 100')]
def spec(d):
    from simvla.factory.core import Order
    o=Order(seed=int(d['seed']),count=int(d['count']),defect_rate=float(d['rate'])/100,mode=d['mode'],cells=int(d['cells']),speed=float(d['speed'])).validate()
    return dict(seed=o.seed,count=o.count,rate=round(o.defect_rate*100,6),mode=o.mode,cells=o.cells,speed=o.speed,adaptive=d.get("adaptive","Baseline")=="Adaptive")
def args(d,folder):
    return [sys.executable,'-u',str(ROOT/'run_native90.py'),'--worker','--mode',d['mode'],'--parts',str(d['count']),'--seed',str(d['seed']),'--defect-rate',str(d['rate']/100),'--cells',str(d['cells']),'--speed',str(d['speed']),'--session-dir',str(folder),'--output',str(folder/'result.json'),'--hold','0']+(['--gui'] if d['cells']==1 else [])+(['--adaptive'] if d.get('adaptive') else [])
class Center:
    def __init__(self):
        DATA.mkdir(parents=True,exist_ok=True)
        self.queue=[]
        self.proc=None
        self.folder=None
        self.state='Ready'
        self.cfg={'camera':'Orbit','boxes':True,'pace':'Fast'}
        self.job=None
        self.presets=read(DATA/'presets.json',{})
        self.msg=''
    def tick(self):
        if self.proc and self.proc.poll()!=None:
            report=read(self.folder/'report.json',{})
            self.state=report.get('state','FAILED')
            self.proc=None
            if self.state!='COMPLETE':
                self.msg='Queue held. Review the fault before retrying.'
                self.held=True
        if not self.proc and self.queue and not self.held and self.queue[0]['at']<=time.time():
            job=self.queue[0]['job']
            folder=DATA/uuid.uuid4().hex
            folder.mkdir()
            write(folder/'view.json',self.cfg)
            with (folder/'log.txt').open('wb') as f:
                self.proc=subprocess.Popen(args(job,folder),cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
            self.started=time.monotonic()
            self.folder=folder
            self.queue.pop(0)
            self.job=job
            self.state='Running'
            self.msg=''
    held=False
    def action(self,d):
        a=d['action']
        if a in ('start','enqueue','save'):
            job=spec(d)
            if a=='save':
                name=d['name'].strip()[:36]
                if not name:raise ValueError('Enter a preset name')
                self.presets[name]=job
                write(DATA/'presets.json',self.presets)
            else:
                if len(self.queue)>=30:raise ValueError('Queue full')
                if a=='start' and (self.proc or self.queue):raise ValueError('Use Add to queue or clear pending orders first.')
                if a=='start':self.held=False
                delay=int(d.get('delay',0)) if a=='enqueue' else 0
                if not 0<=delay<=1440:raise ValueError('Delay must be 0–1440 minutes')
                self.queue.append(dict(job=job,at=time.time()+delay*60))
        elif a=='view':
            if d['camera'] not in ['Top','Side','Orbit','Depth'] or d['pace'] not in ['Smooth','Fast','Batch']:raise ValueError('Invalid view')
            self.cfg=dict(camera=d['camera'],pace=d['pace'],boxes=bool(d['boxes']))
            if self.folder:write(self.folder/'view.json',self.cfg)
        elif a=='clear':self.queue.clear()
        elif a=='continue':self.held=False
        elif a=='reset' and not self.proc:
            self.folder=self.job=None
            self.state='Ready'
            self.msg=''
        elif self.proc and a in ('pause','resume','stop') and self.state!='Stopping':
            pause=self.folder/'pause'
            if a=='pause':pause.touch();self.state='Pause requested'
            else:
                if a=='stop':
                    self.held=True
                    (self.folder/'stop.request').touch()
                    self.state='Stopping'
                else:self.state='Running'
                pause.unlink(missing_ok=True)
        else:raise ValueError('Control unavailable in current state')
        self.tick()
    def snapshot(self,cell):
        p=self.folder
        out=dict(job=self.job,state=self.state,active=bool(self.proc),queue=self.queue,held=self.held,config=self.cfg,presets=self.presets,message=self.msg,events=[],cells=[])
        if not p:return out
        def tail(name):
            try:return (p/name).read_text(encoding='utf8',errors='replace')[-4500:]
            except OSError:return ''
        for c in ['cell_A','cell_B'][:self.job['cells']]:
            out['cells'].append(read(p/(c+'.json'),{}))
            for line in tail(c+'.events').splitlines():
                try:out['events'].append(json.loads(line))
                except ValueError:pass
        out['events'].sort(key=lambda e:e[0],reverse=True)
        out.update(plan=read(p/'plan90.json',{}),actions={c:read(p/(c+'.action'),{}) for c in ['cell_A','cell_B'][:self.job['cells']]},track=read(p/(cell+'.track'),{}),vision=read(p/(cell+'.vision'),{}),frame=read(p/(cell+'.frame')),warning=tail(cell+'.warning'),report=read(p/'report.json'),log=tail('log.txt'),session=p.name)
        return out
