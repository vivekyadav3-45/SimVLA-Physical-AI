"""SimVLA simulation training utilities. No hardware interfaces."""
from __future__ import annotations
import argparse, json, math, random, re, sys, time, uuid
from pathlib import Path
import numpy as np

def save(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf8');tmp.replace(path)
def load(path):return json.loads(Path(path).read_text(encoding='utf8'))
def parse(command):
    """Strict supported command language; unknown operations fail closed."""
    text=' '.join(command.lower().strip().rstrip('.').split())
    m=re.fullmatch(r'(?:sort|inspect and sort|classify and sort|quality-check and sort|route) (\d+) (?:parts|components|cubes|items|workpieces) (?:on|using|with|across) (\d+) (?:arms|robots|panda arms|robotic arms)(?: (with cart|without cart))?',text)
    if not m:raise ValueError('Use: sort 4 parts on 2 arms [with cart|without cart]. Arbitrary commands are not supported.')
    n,r=map(int,m.group(1,2))
    if r not in (2,4,6) or n%r or not 1<=n//r<=3:raise ValueError('Choose 2/4/6 arms and exactly 1–3 parts per arm.')
    return dict(intent='sort',parts=n,robots=r,cycles=n//r,cart=m.group(3)=='with cart')
def observation(rgb,mask):
    a=np.asarray(rgb,dtype=float)[np.asarray(mask,dtype=bool)]
    if len(a)<30:raise ValueError('Insufficient visible pixels')
    med=np.median(a,axis=0)/255; spread=np.std(a,axis=0)/255
    return np.r_[med,spread].tolist()
def fit(x,y,steps=500,lr=.3):
    x=np.asarray(x,float);y=np.asarray(y,float)
    if x.ndim!=2 or not len(x) or set(y)!={0.,1.}:raise ValueError('Training requires both accept and reject labels')
    if not np.isfinite(x).all():raise ValueError('Nonfinite features')
    x=np.c_[np.ones(len(x)),x];w=np.zeros(x.shape[1])
    for _ in range(steps):
        z=np.clip(x@w,-40,40);p=1/(1+np.exp(-z));w-=lr*((x.T@(p-y))/len(y)+.002*np.r_[0,w[1:]])
    return w.tolist()
def predict(model,features):
    x=np.array([1,*features],float);w=np.array(model['weights'],float)
    if x.shape!=w.shape or not np.isfinite(x).all() or not np.isfinite(w).all():raise ValueError('Invalid model or observation')
    p=float(1/(1+np.exp(-np.clip(x@w,-40,40))))
    return ('reject' if p>=.5 else 'accept'),max(p,1-p)
def read_runs(root):
    """Each folder is one physics run; keep failures in reports."""
    result=[]
    for p in sorted(Path(root).rglob('result.json')):
        d=load(p)
        if d.get('training_schema')!='simvla320-v1':continue
        d['folder']=str(p.parent);result.append(d)
    return result
def examples(runs):
    rows=[]
    for d in runs:
        verified={j['part'] for j in d.get('jobs',[]) if j.get('verified') and j.get('correct')}
        for o in d.get('observations',[]):
            if o['part'] in verified:rows.append((o['features'],int(o['expert']=='reject')))
    return rows
def balanced_split(runs):
    # Split by unique seed, not frame or view; avoids leakage.
    seeds=sorted(set(d['seed'] for d in runs))
    if len(seeds)<2:raise ValueError('Collect at least two distinct seeds (recommend 10+).')
    test=set(seeds[::4]);return [d for d in runs if d['seed'] not in test],[d for d in runs if d['seed'] in test]
def metrics(model,rows):
    if not rows:raise ValueError('No verified held-out examples')
    confusion=[[0,0],[0,0]]
    confidence=[]
    for f,y in rows:
        pred,c=predict(model,f);confusion[y][int(pred=='reject')]+=1;confidence.append(c)
    n=len(rows)
    return dict(samples=n,accuracy=(confusion[0][0]+confusion[1][1])/n,confusion_matrix=confusion,mean_confidence=float(np.mean(confidence)),class_order=['accept','reject'])
def train(root,out):
    runs=[d for d in read_runs(root) if d.get('policy_mode')=='expert']
    tr,te=balanced_split(runs);a,b=examples(tr),examples(te)
    if len(a)<2 or not b:raise ValueError('Not enough verified demonstrations in train/test groups')
    model=dict(schema='simvla320-router-v1',task='route imitation from masked RGB statistics',weights=fit(*zip(*a)),train_seeds=sorted({d['seed'] for d in tr}),test_seeds=sorted({d['seed'] for d in te}),training_samples=len(a))
    model['heldout']=metrics(model,b);save(out,model);return model
def collect(root,command,seeds,gui=False,model=None,stop=None,start_seed=0):
    from factory320 import run
    p=parse(command);root=Path(root);root.mkdir(parents=True,exist_ok=True);reports=[]
    for seed in range(start_seed,start_seed+seeds):
        if stop and Path(stop).exists():break
        folder=root/('run_'+uuid.uuid4().hex[:12]);folder.mkdir()
        d=run(folder,p['robots'],p['cycles'],gui,2,'inspection' if p['intent']=='inspect' else 'production','fast','station',p['cart'],seed=seed,model=model,external_stop=stop)
        reports.append({k:d.get(k) for k in ('state','seed','success','verified_parts','correct_routes','inter_robot_contacts','scene_contacts','elapsed_wall_s','policy_decisions','requested','error')})
        print(json.dumps(reports[-1]),flush=True)
        if d['state']=='STOPPED':break
    report=dict(runs=len(reports),complete=sum(x['success'] is True for x in reports),verified=sum(x['verified_parts'] or 0 for x in reports),requested=sum(x['requested'] or 0 for x in reports),run_results=reports)
    save(root/('summary_'+uuid.uuid4().hex[:8]+'.json'),report);return report
def language_data(out,n=2000,seed=42):
    """Synthetic instruction examples, not robot trajectories."""
    rng=random.Random(seed);p=Path(out);p.parent.mkdir(parents=True,exist_ok=True)
    if not 1<=n<=10000:raise ValueError('count must be between 1 and 10000')
    combos=[(r,c,v,w,cart,connective,arm_word) for r in (2,4,6) for c in (1,2,3) for v in ('sort','inspect and sort','classify and sort','quality-check and sort','route') for w in ('parts','components','cubes','items','workpieces') for cart in ('',' with cart',' without cart') for connective in ('on','using','with','across') for arm_word in ('arms','robots','panda arms','robotic arms')]
    rng.shuffle(combos)
    with p.open('w',encoding='utf8') as f:
        for r,c,v,w,cart,connective,arm_word in combos[:n]:
            cmd=f'{v} {r*c} {w} {connective} {r} {arm_word}{cart}'
            f.write(json.dumps(dict(instruction=cmd,output=parse(cmd),source='synthetic validated grammar'))+'\n')
    return min(n,len(combos))
def joint_clone(root,out):
    """Offline ridge behavior cloning, predicting expert target increments. Not executed on robot."""
    tr,te=balanced_split([d for d in read_runs(root) if d.get('success') and d.get('policy_mode')=='expert'])
    def dataset(runs):
        X,Y=[],[]
        for d in runs:
            path=Path(d['folder'])/'joint_trace.jsonl'
            if not path.exists():continue
            for line in path.read_text().splitlines():
                s=json.loads(line)
                if s.get('stage') not in ('pick','place','home'):continue
                q=np.array(s['q']);target=np.array(s['target'])
                X.append([*q,*s['object_xyz'],*s['destination'],int(s['stage']=='pick'),int(s['stage']=='place'),int(s['stage']=='home')])
                Y.append(target-q)
        return np.array(X),np.array(Y)
    x,y=dataset(tr);xt,yt=dataset(te)
    if len(x)<20 or len(xt)<10:raise ValueError('Collect more successful traces on distinct seeds.')
    mu=x.mean(0);std=np.maximum(x.std(0),.001)
    a=np.c_[np.ones(len(x)),(x-mu)/std];test=np.c_[np.ones(len(xt)),(xt-mu)/std]
    w=np.linalg.solve(a.T@a+.05*np.eye(a.shape[1]),a.T@y);pred=test@w
    m=dict(schema='simvla320-joint-ridge-v1',scope='offline joint target delta imitation; NOT deployed',mean=mu.tolist(),scale=std.tolist(),weights=w.tolist(),train_samples=len(x),heldout_samples=len(xt),mae_rad=float(np.mean(abs(pred-yt))),zero_delta_baseline_mae_rad=float(np.mean(abs(yt))))
    save(out,m);return m
def scheduler(episodes=2000,seed=42):
    """Tabular Q-learning in an abstract two-worker queue; not robot motor RL."""
    rng=random.Random(seed);q=np.zeros((9,9,2))
    for ep in range(episodes):
        a=b=0
        for _ in range(12):
            s=(min(a,8),min(b,8));act=rng.randrange(2) if rng.random()<max(.05,.5*(1-ep/episodes)) else int(np.argmax(q[s]));cost=rng.randint(1,3)
            a=max(0,a-1);b=max(0,b-1)
            if act==0:a+=cost
            else:b+=cost
            reward=-max(a,b)-.2*abs(a-b);ns=(min(a,8),min(b,8))
            q[s+(act,)]+=.15*(reward+.9*q[ns].max()-q[s+(act,)])
    def evaluate(learned):
        rr=random.Random(seed+10000);tot=[]
        for _ in range(200):
            a=b=0;peak=0
            for _ in range(12):
                act=int(np.argmax(q[min(a,8),min(b,8)])) if learned else int(a>b)
                cost=rr.randint(1,3);a=max(0,a-1);b=max(0,b-1)
                if act==0:a+=cost
                else:b+=cost
                peak=max(peak,a,b)
            tot.append(peak)
        return float(np.mean(tot))
    return dict(scope='abstract two-worker queue, no physical execution',episodes=episodes,q=q.tolist(),learned_mean_peak=evaluate(True),least_loaded_mean_peak=evaluate(False))
def main():
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='mode',required=True)
    p=sub.add_parser('plan');p.add_argument('command')
    p=sub.add_parser('collect');p.add_argument('root');p.add_argument('--command',default='sort 4 parts on 2 arms');p.add_argument('--seeds',type=int,default=2);p.add_argument('--start-seed',type=int,default=0);p.add_argument('--gui',action='store_true');p.add_argument('--model');p.add_argument('--stop')
    for name in ('train','clone'):
        p=sub.add_parser(name);p.add_argument('root');p.add_argument('output')
    p=sub.add_parser('language-data');p.add_argument('output');p.add_argument('--count',type=int,default=2000)
    p=sub.add_parser('scheduler');p.add_argument('output');p.add_argument('--episodes',type=int,default=2000)
    p=sub.add_parser('benchmark');p.add_argument('root')
    p=sub.add_parser('compare');p.add_argument('root');p.add_argument('model');p.add_argument('--command',default='sort 4 parts on 2 arms');p.add_argument('--seeds',type=int,default=3);p.add_argument('--start-seed',type=int,default=1000000000);p.add_argument('--stop')
    x=a.parse_args()
    if x.mode=='plan':r=parse(x.command)
    elif x.mode=='collect':
        if not 1<=x.seeds<=100:raise ValueError('seeds must be 1–100')
        r=collect(x.root,x.command,x.seeds,x.gui,load(x.model) if x.model else None,x.stop,x.start_seed)
    elif x.mode=='train':r=train(x.root,x.output)
    elif x.mode=='clone':r=joint_clone(x.root,x.output)
    elif x.mode=='language-data':r={'examples':language_data(x.output,x.count)}
    elif x.mode=='scheduler':r=scheduler(x.episodes);save(x.output,r);r={k:v for k,v in r.items() if k!='q'}
    elif x.mode=='compare':
        if not 1<=x.seeds<=100:raise ValueError('seeds must be 1–100')
        model=load(x.model);used=set(model.get('train_seeds',[])+model.get('test_seeds',[]))
        if used.intersection(range(x.start_seed,x.start_seed+x.seeds)):raise ValueError('Comparison seeds must be unseen')
        folder=Path(x.root)/('paired_'+uuid.uuid4().hex[:8]);a=collect(folder/'expert',x.command,x.seeds,stop=x.stop,start_seed=x.start_seed);b=collect(folder/'learned',x.command,x.seeds,model=model,stop=x.stop,start_seed=x.start_seed);r=dict(scope='paired seed experiment; learned routing guarded by expert',expert=a,learned=b);save(folder/'comparison.json',r)
    else:
        runs=read_runs(x.root);r={}
        for mode in ('expert','learned'):
            d=[v for v in runs if v['policy_mode']==mode];n=sum(v['requested'] for v in d)
            r[mode]=dict(runs=len(d),successes=sum(v['success'] for v in d),requested=n,verified=sum(v['verified_parts'] for v in d),correct=sum(v['correct_routes'] for v in d),arm_contacts=sum(v['inter_robot_contacts'] for v in d),scene_contacts=sum(v['scene_contacts'] for v in d),wall_s=sum(v['elapsed_wall_s'] for v in d))
    print(json.dumps(r,indent=2));return int(x.mode=='collect' and (r['runs']!=x.seeds or r['complete']!=r['runs']))
if __name__=='__main__':raise SystemExit(main())
