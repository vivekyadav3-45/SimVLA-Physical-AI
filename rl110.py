"""Small tabular Q-learning scheduler in an ABSTRACT dispatch environment.
No claim of physics RL, neural network, or learned grasp controller."""
import argparse,random,math,json,time
from pathlib import Path
from native91_camera import write

def state(counts,history):
    diff=max(-3,min(3,int(counts.get('A',0)-counts.get('B',0))))
    a=history.get('A',[]);b=history.get('B',[])
    ratio=(sum(a)/len(a))/(sum(b)/len(b)) if a and b and sum(b)>0 else 1.
    speed='A' if ratio<.85 else 'B' if ratio>1.18 else 'equal'
    return f'{diff}|{speed}'

class DispatchEnv:
    def __init__(self,seed,horizon=12):
        self.r=random.Random(seed);self.horizon=horizon;self.reset()
    def reset(self):
        self.counts={'A':0,'B':0};self.times={'A':[],'B':[]};self.loads={'A':0.,'B':0.}
        self.base={'A':self.r.uniform(.7,1.5),'B':self.r.uniform(.7,1.5)}
        self.n=0;return state(self.counts,self.times)
    def step(self,a):
        if a not in self.loads or self.n>=self.horizon:raise ValueError('Invalid dispatch')
        before=max(self.loads.values());duration=self.base[a]*self.r.uniform(.85,1.15)
        self.loads[a]+=duration;self.times[a].append(duration);self.counts[a]+=1;self.n+=1
        reward=-(max(self.loads.values())-before)-.03*abs(self.counts['A']-self.counts['B'])
        return state(self.counts,self.times),reward,self.n==self.horizon

def train(seed=42,episodes=1500,stop=None):
    rng=random.Random(seed);q={}
    for i in range(episodes):
        if stop and Path(stop).exists():raise RuntimeError('Training stopped')
        env=DispatchEnv(seed+i);s=state(env.counts,env.times)
        while True:
            vals=q.setdefault(s,{'A':0.,'B':0.})
            a=rng.choice(['A','B']) if rng.random()<max(.07,.8*(1-i/episodes)) else max(vals,key=vals.get)
            nxt,reward,done=env.step(a)
            target=reward if done else reward+.95*max(q.setdefault(nxt,{'A':0.,'B':0.}).values())
            vals[a]+=.15*(target-vals[a]);s=nxt
            if done:break
    return q

def evaluate(q,seed=100000,n=100):
    totals={k:[] for k in ('learned','round_robin')}
    for i in range(n):
        for k in totals:
            env=DispatchEnv(seed+i)
            while env.n<env.horizon:
                s=state(env.counts,env.times)
                a=max(q[s],key=q[s].get) if k=='learned' and s in q else ('A' if env.n%2==0 else 'B')
                env.step(a)
            totals[k].append(max(env.loads.values()))
    return {k:sum(v)/len(v) for k,v in totals.items()}

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--episodes',type=int,default=1500,choices=range(1,10001),metavar='1..10000')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    q=train(episodes=a.episodes,stop=a.output/'stop.request')
    result=dict(state='COMPLETE',success=True,scope='abstract scheduler; not PyBullet RL',episodes=a.episodes,
                states=len(q),held_out_mean_makespan=evaluate(q),policy=q)
    write(a.output/'result.json',result);print(json.dumps({k:v for k,v in result.items() if k!='policy'},indent=2),flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
