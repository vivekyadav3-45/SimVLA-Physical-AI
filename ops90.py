"""Simulation-only planning, data collection and empirical slot policy."""
import json, math, re, statistics, os
from pathlib import Path
from collections import defaultdict
from ops80 import parse as parse80, choose

def parse(text):
    text=' '.join(text.lower().split())
    # Explicit grammar. All settings still go through Order.validate.
    mode='conveyor'
    if text.startswith('bin pick '):mode='bin';text='sort '+text[9:]
    elif text.startswith('machine '):mode='cnc';text='sort '+text[8:]
    speed=None
    m=re.search(r' at (0\.\d+) m/s$',text)
    if m:
        speed=float(m.group(1));text=text[:m.start()]
        if not .05<=speed<=.15:raise ValueError('Belt speed must be .05 to .15 m/s.')
    data=parse80(text)
    data['mode']=mode
    if speed is not None:data['speed']=str(speed)
    return data

def read_json(path,default=None):
    try:return json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError,ValueError):return default

def atomic(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf8')
    os.replace(tmp,path)

def records(root):
    """Read 9.0 datasets only. Each session has one immutable file per cell."""
    for file in sorted(Path(root).glob('*/cell_*.dataset.json')):
        data=read_json(file,[])
        if isinstance(data,list):
            for row in data:
                if isinstance(row,dict):yield row

def train(rows):
    counts=defaultdict(lambda:[0,0]);cycles=defaultdict(list)
    for r in rows:
        k=(r.get('mode'),r.get('kind'),r.get('decision'),r.get('slot'))
        if k[0]!='conveyor' or k[1] not in ('bolt','nut','gear','connector') or k[2] not in ('accept','reject') or type(k[3])!=int or not 0<=k[3]<9:continue
        key='|'.join(map(str,k))
        counts[key][1]+=1
        if r.get('verified') is True:
            counts[key][0]+=1
            t=r.get('cycle_seconds')
            if isinstance(t,(int,float)) and math.isfinite(t) and t>0:
                cycles[r['cell']].append(t)
    return {'counts':dict(counts),'cycle_medians':{c:statistics.median(v) for c,v in cycles.items() if len(v)>=4},'samples':sum(n for _,n in counts.values())}

def select_slot(slots,tray,boxes,preferred,mode,obs,policy,adaptive):
    safe=[]
    for i in dict.fromkeys([preferred,*range(len(slots))]):
        xy=[x+y for x,y in zip(tray,slots[i])]
        if all(any(x<lo[k]-.031 or x>hi[k]+.031 for k,x in enumerate(xy)) for lo,hi in boxes):safe.append(i)
    if not safe:raise RuntimeError('No clear tray slot. Transfer stopped before pickup.')
    baseline=safe[0]
    if not adaptive or mode!='conveyor':return baseline,'baseline'
    def stats(i):
        s,n=policy.get('counts',{}).get(f"{mode}|{obs['kind']}|{obs['quality']}|{i}",[0,0])
        return (s+1)/(n+2),n
    # Conservative empirical classifier. No random exploration during production.
    b,n=stats(baseline)
    if n<3:return baseline,'insufficient baseline samples'
    choices=[i for i in safe if stats(i)[1]>=3 and stats(i)[0]>b+.10]
    if not choices:return baseline,'baseline retained'
    return max(choices,key=lambda i:(stats(i)[0],-safe.index(i))),'learned success estimate'

def allocate_balanced(original,policy,adaptive):
    if not adaptive or len(original)!=2:return original
    a,b=original
    times=policy.get('cycle_medians',{})
    if any(c not in times or not math.isfinite(times[c]) or times[c]<=0 for c in (a,b)):return original
    parts=sorted(original[a]+original[b],key=lambda p:p.name)
    n=len(parts)
    # Limit deviation from count balance to one part per cell.
    candidates=[k for k in range(1,n) if abs(k-len(original[a]))<=1]
    if not candidates:return original
    k=min(candidates,key=lambda k:(max(k*times[a],(n-k)*times[b]),abs(k-len(original[a]))))
    if k==len(original[a]):return original
    return {a:parts[:k],b:parts[k:]}

def grasp_candidates(obs):
    xyz=[float(x) for x in obs['xyz']]
    if len(xyz)!=3 or not all(math.isfinite(x) for x in xyz) or not math.isfinite(float(obs['yaw_rad'])) or len(set(obs['views']))<2:
        raise ValueError('Invalid multi-camera grasp observation')
    # Candidate offsets relative to the measured center; baseline first.
    return [{'xyz':[xyz[0],xyz[1],xyz[2]+z],'yaw_rad':float(obs['yaw_rad']) if obs['kind']=='connector' else 0.,'offset_m':z} for z in (.002,0.)]

def summarize(x):
    plan=x.get('plan') or {}
    lines=['AUTONOMOUS PLAN','Mode: '+str(plan.get('mode','Waiting for order')),'Adaptive policy: '+str(plan.get('adaptive',False)),f"Training samples: {plan.get('samples',0)}"]
    for c,names in plan.get('allocation',{}).items():lines.append(c+'  '+', '.join(names))
    for c,action in x.get('actions',{}).items():
        lines.extend(['',c+'  '+str(action.get('part','')),json.dumps(action,indent=2)])
    lines+=['','Training data and reports are saved per session.','Learned slot scores are empirical estimates. Physics remains authoritative.']
    return '\n'.join(lines)
