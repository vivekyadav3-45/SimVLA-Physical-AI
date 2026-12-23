"""Experimental physical Panda joint-space Q-learning. Not grasp RL or safety-certified."""
import argparse,json,random,time
from pathlib import Path
import numpy as np
from training320 import save

def run(output,episodes=100,seed=42,gui=False):
    if not 1<=episodes<=5000:raise ValueError('Episodes must be 1–5000')
    import pybullet as p,pybullet_data
    from pybullet_utils.bullet_client import BulletClient
    from simvla.robot.arm import RobotArm,HOME_POSE
    root=Path(output);root.mkdir(parents=True,exist_ok=True)
    if (root/'reach_result.json').exists():raise ValueError('Use a fresh result folder')
    c=BulletClient(connection_mode=p.GUI if gui else p.DIRECT);rng=random.Random(seed)
    q=np.zeros((11,11,4));actions=[(0,.055),(0,-.055),(1,.055),(1,-.055)]
    def step(n):
        for _ in range(n):
            if (root/'stop.request').exists():raise InterruptedError('Operator stop')
            c.stepSimulation()
            if gui:time.sleep(1/480)
    try:
        c.setAdditionalSearchPath(pybullet_data.getDataPath());c.setGravity(0,0,-9.81);c.setTimeStep(1/240)
        plane=c.loadURDF('plane.urdf');arm=RobotArm(c,step)
        # Verified rigid wrist assembly collision filter.
        a,b=6,8
        if (c.getJointInfo(arm.body_id,a)[12]!=b'panda_link7' or
                c.getJointInfo(arm.body_id,b)[12]!=b'panda_hand'):
            raise RuntimeError('Unexpected Panda link mapping')
        link=b
        while link!=a:
            if link<0:
                raise RuntimeError('Not rigidly connected')
            info=c.getJointInfo(arm.body_id,link)
            if info[2]!=p.JOINT_FIXED:
                raise RuntimeError('Not rigidly connected')
            link=info[16]
        c.setCollisionFilterPair(arm.body_id,arm.body_id,a,b,0)
        print('RL wrist collision fix active',flush=True)
        if gui:c.resetDebugVisualizerCamera(1.4,50,-28,[.3,0,.35])
        idx=[0,1];home=np.array(HOME_POSE,dtype=float)
        def state(err):return tuple(np.clip(np.round(err/.055).astype(int)+5,0,10))
        def episode(target,learn=False,ep=0,baseline=False):
            arm.reset_to_home();step(48);contacts=0;reward=0
            for tick in range(24):
                current=arm.get_joint_positions();err=target-current[idx]
                if np.linalg.norm(err)<.045:return True,tick,contacts,reward
                s=state(err)
                if baseline:
                    axis=int(np.argmax(abs(err)));act=axis*2+int(err[axis]<0)
                else:act=rng.randrange(4) if learn and rng.random()<max(.08,.7*(1-ep/episodes)) else int(np.argmax(q[s]))
                axis,delta=actions[act];goal=current.copy();goal[idx[axis]]=np.clip(goal[idx[axis]]+delta,home[idx[axis]]-.28,home[idx[axis]]+.28)
                arm.set_joint_targets(goal)
                # terminate on any non-base plane contact; same-robot contact monitored too.
                for _ in range(48):
                    step(1)
                    if any(pt[3]>=0 for pt in c.getContactPoints(arm.body_id,plane)) or c.getContactPoints(arm.body_id,arm.body_id):
                        contacts+=1;break
                newerr=target-arm.get_joint_positions()[idx];done=np.linalg.norm(newerr)<.045
                r=float(8*(np.linalg.norm(err)-np.linalg.norm(newerr))-.04+int(done)*2-contacts*10);reward+=r
                if learn:q[s+(act,)]+=.2*(r+(0 if done or contacts else .95*q[state(newerr)].max())-q[s+(act,)])
                if done or contacts:return done and not contacts,tick+1,contacts,reward
            return False,24,contacts,reward
        logs=[]
        for ep in range(episodes):
            target=home[idx]+np.array([rng.uniform(-.22,.22),rng.uniform(-.22,.22)])
            good,n,contacts,reward=episode(target,True,ep);logs.append(dict(episode=ep,success=bool(good),steps=n,contacts=contacts,reward=reward))
            if (ep+1)%10==0:print(json.dumps(logs[-1]),flush=True)
        test_rng=random.Random(seed+10000);goals=[home[idx]+np.array([test_rng.uniform(-.22,.22),test_rng.uniform(-.22,.22)]) for _ in range(20)]
        def evaluate(base):
            arr=[episode(t,baseline=base) for t in goals]
            return dict(episodes=len(arr),successes=sum(bool(x[0]) for x in arr),mean_steps=float(np.mean([x[1] for x in arr])),contacts=sum(x[2] for x in arr))
        result=dict(scope='actual PyBullet Panda two-joint target control; no grasp or Cartesian policy',seed=seed,episodes=episodes,learned=evaluate(False),greedy=evaluate(True),training=logs,q=q.tolist(),state='COMPLETE')
    except (Exception,KeyboardInterrupt) as e:result=dict(state='STOPPED' if isinstance(e,InterruptedError) else 'FAILED',error=str(e))
    finally:c.disconnect()
    save(root/'reach_result.json',result);return result
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('output');a.add_argument('--episodes',type=int,default=100);a.add_argument('--seed',type=int,default=42);a.add_argument('--gui',action='store_true');x=a.parse_args();r=run(x.output,x.episodes,x.seed,x.gui);print(json.dumps({k:v for k,v in r.items() if k not in ('training','q')},indent=2));raise SystemExit(int(r['state']!='COMPLETE'))
