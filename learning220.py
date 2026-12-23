"""Imitation learning from A* demonstrations on synthetic known-map grid states."""
import argparse,random,json,math
from pathlib import Path
from navigation220 import W,H,astar,STATIONS
from native91_camera import write

ACTIONS=((1,0),(0,1),(-1,0),(0,-1))
def observation(pos,goal,blocked):
    # Local occupancy plus global goal vector, not image or language embeddings.
    x,y=pos
    return [(goal[0]-x)/W,(goal[1]-y)/H]+[float(not(0<=x+dx<W and 0<=y+dy<H) or (x+dx,y+dy) in blocked) for dx,dy in ACTIONS]
def cases(seed,count):
    r=random.Random(seed);res=[]
    while len(res)<count:
        start,goal=r.sample(list(STATIONS.values()),2)
        blocked={(x,y) for x in range(W) for y in range(H) if (x,y) not in STATIONS.values() and r.random()<.16}
        route=astar(start,goal,blocked)
        if route:res.append((start,goal,blocked,route))
    return res
def rows(cases):
    x=[];y=[]
    for start,goal,blocked,path in cases:
        for a,b in zip(path,path[1:]):
            x.append(observation(a,goal,blocked));y.append(ACTIONS.index((b[0]-a[0],b[1]-a[1])))
    return x,y
def run(out,epochs=60):
    import numpy as np
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    train=cases(42,300);test=cases(19042,100);x,y=rows(train);xt,yt=rows(test)
    x=np.asarray(x);y=np.asarray(y);xt=np.asarray(xt);yt=np.asarray(yt)
    rng=np.random.default_rng(42);w=rng.normal(0,.2,(6,32));b=np.zeros(32);v=rng.normal(0,.2,(32,4));d=np.zeros(4)
    hist=[]
    for i in range(epochs):
        if (out/'stop.request').exists():raise InterruptedError('Stopped')
        for ids in np.array_split(rng.permutation(len(x)),32):
            xx=x[ids];h=np.maximum(0,xx@w+b);s=h@v+d
            p=np.exp(s-s.max(axis=1,keepdims=True));p/=p.sum(axis=1,keepdims=True)
            p[np.arange(len(ids)),y[ids]]-=1;p/=len(ids);dh=(p@v.T)*(h>0)
            v-=.05*h.T@p;d-=.05*p.sum(axis=0);w-=.05*xx.T@dh;b-=.05*dh.sum(axis=0)
        acc=float(((np.maximum(0,xt@w+b)@v+d).argmax(axis=1)==yt).mean())
        hist.append({'epoch':i+1,'heldout_action_accuracy':acc})
        if i%5==0:write(out/'live.json',dict(event={'state':'TRAINING','epoch':i+1,'accuracy':acc},curve=hist))
    direct=0;guarded=0;fallbacks=0
    for start,goal,blocked,route in test:
        for guard in (False,True):
            pos=start;seen=set()
            for _ in range(W*H*2):
                if pos==goal:break
                if pos in seen:
                    if not guard:break
                    path=astar(pos,goal,blocked);fallbacks+=1
                    if path:
                        for node in path[1:]:pos=node
                    break
                seen.add(pos);scores=np.maximum(0,np.array(observation(pos,goal,blocked))@w+b)@v+d
                dx,dy=ACTIONS[int(scores.argmax())];n=(pos[0]+dx,pos[1]+dy)
                valid=0<=n[0]<W and 0<=n[1]<H and n not in blocked
                if not valid:
                    if not guard:break
                    path=astar(pos,goal,blocked);fallbacks+=1
                    if not path:break
                    n=path[1]
                pos=n
            if pos==goal:
                if guard:guarded+=1
                else:direct+=1
    np.savez_compressed(out/'imitation_model.npz',w=w,b=b,v=v,d=d)
    np.savez_compressed(out/'demonstrations.npz',train_x=x,train_y=y,test_x=xt,test_y=yt)
    return dict(scope='A* imitation on synthetic grid, not VLA or physics-trained navigation',train_maps=len(train),test_maps=len(test),action_accuracy=hist[-1]['heldout_action_accuracy'],
                learned_only_goal_rate=direct/len(test),guarded_goal_rate=guarded/len(test),astar_fallbacks=fallbacks,curve=hist)
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--epochs',type=int,choices=range(1,101),default=60);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);r=dict(state='FAILED',success=False)
    try:r.update(run(a.output,a.epochs),state='COMPLETE',success=True)
    except (Exception,KeyboardInterrupt) as e:r.update(error=str(e),state='STOPPED' if (a.output/'stop.request').exists() else 'FAILED')
    write(a.output/'result.json',r);print(json.dumps({k:v for k,v in r.items() if k!='curve'},indent=2),flush=True);return int(not r['success'])
if __name__=='__main__':raise SystemExit(main())
