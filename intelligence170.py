"""Offline research: supervised vision toy dataset, workload scheduling, and measured trace exports."""
import argparse,csv,json,math,random,time,hashlib
from pathlib import Path
from native91_camera import write,read

def schedule(durations,agents,offline=(),strategy='balanced'):
    if not durations or agents<1 or any(not math.isfinite(v) or v<=0 for v in durations):raise ValueError('invalid workload')
    live=[i for i in range(agents) if i not in offline]
    if not live:raise ValueError('no available station')
    load={i:0. for i in live};jobs=[]
    order=sorted(enumerate(durations),key=lambda x:-x[1]) if strategy=='balanced' else list(enumerate(durations))
    for index,(job,d) in enumerate(order):
        k=min(live,key=lambda k:(load[k],k)) if strategy=='balanced' else live[index%len(live)]
        jobs.append(dict(job=job,station=k,start=load[k],end=load[k]+d));load[k]+=d
    return dict(jobs=jobs,loads=load,makespan=max(load.values()),utilization=sum(load.values())/(len(live)*max(load.values())))

def synthetic_vision(seed,n):
    """Procedural sensor images of circles/squares; no external dataset."""
    import numpy as np
    rng=np.random.default_rng(seed);Y,X=np.mgrid[:16,:16]
    images=[];labels=[]
    for _ in range(n):
        y=int(rng.integers(0,2));cx,cy=rng.integers(5,11,size=2);r=int(rng.integers(3,5))
        mask=(X-cx)**2+(Y-cy)**2<=r*r if y==0 else (abs(X-cx)<=r)&(abs(Y-cy)<=r)
        img=rng.normal(.15,.07,(16,16))+mask*rng.uniform(.55,.85)
        images.append(np.clip(img,0,1));labels.append(y)
    return np.asarray(images),np.asarray(labels)

def train_vision(folder,epochs=80):
    import numpy as np
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    X,y=synthetic_vision(42,1000);test,t=synthetic_vision(90210,300)
    x=X.reshape(len(X),-1);z=test.reshape(len(test),-1);rng=np.random.default_rng(42)
    w=rng.normal(0,.08,(256,32));b=np.zeros(32);v=rng.normal(0,.08,(32,2));d=np.zeros(2)
    for epoch in range(epochs):
        if (folder/'stop.request').exists():raise InterruptedError('Training stopped')
        for ids in np.array_split(rng.permutation(len(x)),20):
            xx=x[ids];h=np.maximum(0,xx@w+b);score=h@v+d
            pr=np.exp(score-score.max(axis=1,keepdims=True));pr/=pr.sum(axis=1,keepdims=True)
            pr[np.arange(len(ids)),y[ids]]-=1;pr/=len(ids)
            dh=(pr@v.T)*(h>0);v-=.08*h.T@pr;d-=.08*pr.sum(axis=0);w-=.08*xx.T@dh;b-=.08*dh.sum(axis=0)
    predict=(np.maximum(0,z@w+b)@v+d).argmax(axis=1);cm=[[int(((t==i)&(predict==j)).sum()) for j in range(2)] for i in range(2)]
    np.savez_compressed(folder/'synthetic_dataset.npz',train_images=X,train_labels=y,test_images=test,test_labels=t)
    np.savez_compressed(folder/'vision_model.npz',w=w,b=b,v=v,d=d)
    return dict(scope='synthetic circle/square classifier; not a factory detector or VLA',train=1000,test=300,accuracy=float((predict==t).mean()),confusion_matrix=cm,epochs=epochs)

def trace_export(source,out):
    data=read(source)
    if not isinstance(data,dict) or data.get('schema')!=1 or data.get('simulation_only') is not True:raise ValueError('Not a supported SimVLA trace')
    records=[];last=-1
    for sample in data.get('samples',[]):
        if sample['step']<=last:raise ValueError('Unordered or duplicate time steps')
        last=sample['step']
        for name,robot in sample['robots'].items():
            q=robot['position'];v=robot['velocity'];xyz=robot['xyz']
            if len(q)!=7 or len(v)!=7 or len(xyz)!=3 or not all(math.isfinite(x) for x in q+v+xyz):raise ValueError('Invalid robot sample')
            records.append(dict(step=last,sim_s=sample['sim_s'],robot=name,**{f'q{i+1}':a for i,a in enumerate(q)},**{f'v{i+1}':a for i,a in enumerate(v)},x=xyz[0],y=xyz[1],z=xyz[2]))
    if not records:raise ValueError('Trace contains no samples')
    with (out/'joint_trace.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    # Transport-neutral JSON snapshots, NOT a ROS 2 message publisher or bag.
    with (out/'telemetry.jsonl').open('w',encoding='utf8') as f:
        for r in records:f.write(json.dumps(r)+'\n')
    return dict(records=len(records),robots=sorted({r['robot'] for r in records}),scope='offline read-only digital twin / transport-neutral telemetry')

def audit(root,out):
    rows=[]
    for p in sorted(root.glob('*/**/result.json')):
        if len(rows)>=2000:break
        d=read(p)
        if not isinstance(d,dict) or 'success' not in d:continue
        m=d.get('metrics',{}) or {}
        rows.append(dict(report=str(p.relative_to(root)),state=d.get('state'),success=d['success'] is True,
            scope=d.get('scope'),scenario=d.get('scenario',d.get('mode')),verified=sum(j.get('verified') is True for j in d.get('jobs',[]) if isinstance(j,dict)),
            seconds=d.get('elapsed_wall_s'),inter_robot_contacts=m.get('inter_robot_contacts',m.get('inter_robot_contact_events')),
            source_sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    with (out/'report_index.csv').open('w',newline='',encoding='utf8') as f:
        if rows:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    return dict(report_count=len(rows),success_count=sum(r['success'] for r in rows),scope='historical reports, mixed scenarios; not a new physics test')

def workload():
    rng=random.Random(121);results=[]
    for i in range(100):
        ds=[rng.uniform(.5,5) for _ in range(20)]
        results.append({k:schedule(ds,4,offline=(3,) if i%2==0 else (),strategy=k)['makespan'] for k in ('balanced','round_robin')})
    return dict(scope='abstract scheduling estimates, not measured robot throughput',trials=len(results),
        mean_makespan={k:sum(r[k] for r in results)/len(results) for k in results[0]},example=schedule([2,3,4,5,6,7],4))

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--mode',choices=('vision','workload','export','audit'),required=True)
    p.add_argument('--source',type=Path);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=True)
    r=dict(state='FAILED',success=False,mode=a.mode)
    try:
        if a.mode=='vision':d=train_vision(out)
        elif a.mode=='workload':d=workload()
        elif a.mode=='export':
            if not a.source:raise ValueError('Select an existing trace.json')
            d=trace_export(a.source,out)
        else:d=audit(a.source or Path(__file__).parent/'reports',out)
        r.update(d,state='COMPLETE',success=True)
    except (Exception,KeyboardInterrupt) as e:r.update(error=str(e),state='STOPPED' if (out/'stop.request').exists() else 'FAILED')
    write(out/'result.json',r);print(json.dumps(r,indent=2),flush=True);return int(not r['success'])
if __name__=='__main__':raise SystemExit(main())
