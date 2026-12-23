"""PyBullet RL experiment on a one-axis slider, not Panda manipulation or real hardware."""
import argparse,json,random,math
from pathlib import Path
from native91_camera import write

def run(out,episodes,seed):
    import pybullet as p
    from pybullet_utils.bullet_client import BulletClient
    c=BulletClient(connection_mode=p.DIRECT);rng=random.Random(seed)
    q={};actions=(-1.,0.,1.);target=.35
    def episode(train,index):
        c.resetSimulation();c.setGravity(0,0,0);c.setTimeStep(1/240)
        col=c.createCollisionShape(p.GEOM_BOX,halfExtents=[.04,.04,.04])
        b=c.createMultiBody(.15,col,basePosition=[rng.uniform(-.3,.1),0,0])
        c.changeDynamics(b,-1,linearDamping=.6)
        def observe():
            x=c.getBasePositionAndOrientation(b)[0][0];v=c.getBaseVelocity(b)[0][0]
            return (round((target-x)/.08),round(v/.15)),x,v
        total=0;reached=False
        for step in range(120):
            if (out/'stop.request').exists():raise InterruptedError('Stopped')
            s,x,v=observe()
            scores=q.setdefault(s,[0.,0.,0.]) if train else q.get(s,[0.,0.,0.])
            a=rng.randrange(3) if train and rng.random()<max(.08,.75*(1-index/max(episodes,1))) else max(range(3),key=lambda i:scores[i])
            for _ in range(12):
                c.applyExternalForce(b,-1,[actions[a]*.30,0,0],[0,0,0],p.WORLD_FRAME);c.stepSimulation()
            nxt,nx,nv=observe();reached=abs(target-nx)<.035 and abs(nv)<.12
            done=reached or abs(nx)>1.2 or step==119
            reward=4. if reached else -abs(target-nx)-.02*abs(nv)-(.8 if abs(nx)>1.2 else 0)
            total+=reward
            if train:
                follow=0. if done else .94*max(q.setdefault(nxt,[0.,0.,0.]))
                scores[a]+=.16*(reward+follow-scores[a])
            if done:break
        return reached,total
    try:
        train=[episode(True,i)[0] for i in range(episodes)]
        rng.seed(seed+50000);held=[episode(False,i) for i in range(50)]
        return dict(scope='physics-based one-axis slider Q-learning, not arm grasp RL',episodes=episodes,
            train_success_rate=sum(train)/episodes,evaluation_success_rate=sum(x[0] for x in held)/len(held),
            evaluation_mean_reward=sum(x[1] for x in held)/len(held),policy={str(k):v for k,v in q.items()})
    finally:c.disconnect()

def main():
    a=argparse.ArgumentParser();a.add_argument('--output',type=Path,required=True);a.add_argument('--episodes',type=int,choices=range(1,1001),default=300);a.add_argument('--seed',type=int,default=42)
    x=a.parse_args();x.output.mkdir(parents=True,exist_ok=True);r=dict(state='FAILED',success=False)
    try:r.update(run(x.output,x.episodes,x.seed),state='COMPLETE',success=True)
    except (Exception,KeyboardInterrupt) as e:r.update(error=str(e),state='STOPPED' if (x.output/'stop.request').exists() else 'FAILED')
    write(x.output/'result.json',r);print(json.dumps({k:v for k,v in r.items() if k!='policy'},indent=2),flush=True)
    return int(not r['success'])
if __name__=='__main__':raise SystemExit(main())
