"""Collaborative lab: two real simulated Panda arms; no production MES writes."""
import argparse, math, time, sys, json
from pathlib import Path
from types import SimpleNamespace
from coord100 import Task, Zone, choose, joint_samples
from native91_camera import write, read
from coord110 import plan_candidates, dispatch, MODES

MARGIN=.025
BASES={'A':(0,-.48,0),'B':(0,.48,0)}

def run(folder,gui,mode="parallel",jobs=4,hold=10,policy=None):
    import numpy as np
    import pybullet as p, pybullet_data
    from pybullet_utils.bullet_client import BulletClient
    from simvla.robot.arm import RobotArm, HOME_POSE
    from simvla.factory.workcell import FactoryController
    from simvla.factory.placement import settled, floor_support_contacts
    from simvla.manipulation.controller import ManipulationError
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if (folder/'result.json').exists():raise ValueError('Choose a new lab output folder')
    if mode not in MODES:raise ValueError('Unknown mode')
    if jobs not in range(1,9):raise ValueError('Jobs must be 1–8')
    if mode in ('parallel','obstacle') and (jobs%2 or jobs<2 or (mode=='obstacle' and jobs<4)):
        raise ValueError('Paired motion requires even jobs (2–8); obstacle requires at least 4')
    stop=folder/'stop.request'
    c=BulletClient(connection_mode=p.GUI if gui else p.DIRECT)
    shadow=None;arms={};zone=Zone();events=[];counts={'A':0,'B':0};times={'A':[],'B':[]}
    measured={'steps':0,'preflight_samples':0,'clearance_violation_min_m':None,'inter_robot_contact_events':0,'scene_contact_events':0,'blocked':0,'reassignments':0,'simultaneous_steps':0,'obstacle_proximity_samples':0,'routes':[]}
    start=time.monotonic();result={'state':'FAILED','jobs':[], 'simulation_only':True,
        'scope':'experimental collaborative lab', 'mode':mode}
    table=None;objects={};holding={};active=None;obstacles={};shadow_obstacles={};vision_observations=[]
    def publish(state,**more):
        event=dict(state=state,time_s=round(time.monotonic()-start,3),owner=zone.owner,**more)
        events.append(event);print(json.dumps(event),flush=True)
        write(folder/'live.json',dict(event=event,completed=counts,metrics=measured,events=events[-50:]))
    def hold_arms():
        for arm in arms.values():arm.set_joint_targets(arm.get_joint_positions())
    def step(n=1):
        for _ in range(n):
            if stop.exists():raise RuntimeError('Operator stop requested')
            c.stepSimulation();measured['steps']+=1
            if len(arms)==2:
                a,b=(arms[k].body_id for k in ('A','B'))
                contacts=c.getContactPoints(a,b)
                if contacts:
                    measured['inter_robot_contact_events']+=1;hold_arms()
                    raise ManipulationError('Inter-robot contact; both arms stopped')
                near=c.getClosestPoints(a,b,MARGIN)
                if near:
                    distance=min(float(q[8]) for q in near)
                    measured['clearance_violation_min_m']=distance if measured['clearance_violation_min_m'] is None else min(measured['clearance_violation_min_m'],distance)
                    hold_arms();raise ManipulationError('Inter-robot proximity interlock')
                for key,body in holding.items():
                    other=arms['B' if key=='A' else 'A'].body_id
                    if c.getClosestPoints(body,other,MARGIN):
                        hold_arms();raise ManipulationError('Carried object proximity interlock')
            if len(arms)==2:
                if all(max(abs(float(v)) for v in arm.get_joint_velocities())>.04 for arm in arms.values()):
                    measured['simultaneous_steps']+=1
                for arm in arms.values():
                    for body in obstacles.values():
                        if c.getClosestPoints(arm.body_id,body,.15):measured['obstacle_proximity_samples']+=1
                        if c.getContactPoints(arm.body_id,body):
                            measured['scene_contact_events']+=1;hold_arms()
                            raise ManipulationError('Obstacle contact; both arms stopped')
                        if c.getClosestPoints(arm.body_id,body,MARGIN):
                            hold_arms();raise ManipulationError('Obstacle proximity interlock')
            if gui:time.sleep(1/480)
    def box(client,half,xyz,rgba,mass=0):
        col=client.createCollisionShape(p.GEOM_BOX,halfExtents=half)
        vis=client.createVisualShape(p.GEOM_BOX,halfExtents=half,rgbaColor=rgba)
        return client.createMultiBody(mass,col,vis,basePosition=xyz)
    def setup(client):
        client.setAdditionalSearchPath(pybullet_data.getDataPath())
        client.setGravity(0,0,-9.81);client.setTimeStep(1/240)
        client.loadURDF('plane.urdf',[0,0,-.70])
        return box(client,[.58,.86,.025],[.36,0,-.025],[.20,.24,.29,1])
    try:
        table=setup(c)
        shadow=BulletClient(connection_mode=p.DIRECT)
        shadow_table=setup(shadow)
        for key,pos in BASES.items():arms[key]=RobotArm(c,step,base_position=pos)
        shadows={key:RobotArm(shadow,lambda n:None,base_position=pos) for key,pos in BASES.items()}
        if gui:
            c.configureDebugVisualizer(p.COV_ENABLE_GUI,0)
            c.resetDebugVisualizerCamera(2.25,50,-35,[.35,0,.20])
            for k,pos in BASES.items():c.addUserDebugText('ROBOT '+k,[pos[0],pos[1],.8],[.2,.75,.9],1.4)
            c.addUserDebugText('SHARED TRANSFER STATION',[.48,0,.11],[1,.65,.15],1.3)
        marker=c.createVisualShape(p.GEOM_BOX,halfExtents=[.12,.20,.001],rgbaColor=[.90,.62,.15,1])
        c.createMultiBody(0,-1,marker,basePosition=[.49,0,.001])
        # Station marker is visual only; the common table supplies collision geometry.
        class Env:
            def __init__(self,key):
                self.arm=arms[key];self.client=c;self.mode='conveyor';self.feeding=False
                self.contact_events=0;self.motion_routes=[]
            @property
            def bodies(self):return {'table':table,**objects,**obstacles}
            def step(self,n=1):step(n)
            def wait_placement(self,name,check,steps=1440):
                stable=0
                for _ in range(steps//24):
                    step(24);stable=stable+1 if check() else 0
                    if stable>=3:return True
                return False
            def placement_diagnostics(self,name):
                body=objects[name];lo,hi=c.getAABB(body);lin,ang=c.getBaseVelocity(body)
                return dict(low=list(lo),high=list(hi),linear=list(lin),angular=list(ang))

        class Controller(FactoryController):
            def __init__(self,key):
                super().__init__(Env(key));self.key=key
            def move_joints(self,target,**kw):
                if zone.owner!=self.key:raise ManipulationError('Shared zone token missing')
                # Shadow client is exclusively for geometric planning. No live
                # robot or object is reset to validate the prospective motion.
                for k,arm in arms.items():
                    for j,q in zip(shadows[k].arm_joints+shadows[k].finger_joints,
                        [c.getJointState(arm.body_id,j)[0] for j in arm.arm_joints+arm.finger_joints]):
                        shadow.resetJointState(shadows[k].body_id,j,float(q))
                moving=shadows[self.key];other=shadows['B' if self.key=='A' else 'A']
                goal=self.arm.validate_joint_targets(target)
                for sample in joint_samples(list(self.arm.get_joint_positions()),list(goal)):
                    for j,q in zip(moving.arm_joints,sample):shadow.resetJointState(moving.body_id,j,q)
                    shadow.performCollisionDetection();measured['preflight_samples']+=1
                    if shadow.getClosestPoints(moving.body_id,other.body_id,MARGIN):
                        measured['blocked']+=1;raise ManipulationError('Preflight inter-robot clearance rejected')
                    if any(q[3]>=0 for q in shadow.getClosestPoints(moving.body_id,shadow_table,.005)):
                        measured['blocked']+=1;raise ManipulationError('Preflight table clearance rejected')
                    if any(shadow.getClosestPoints(moving.body_id,body,MARGIN) for body in shadow_obstacles.values()):
                        measured['blocked']+=1;raise ManipulationError('Preflight obstacle clearance rejected')
                return super().move_joints(goal,**kw)
            def _scene_collision(self,allowed_body=None):
                collision=super()._scene_collision(allowed_body)
                if collision:
                    measured['scene_contact_events']+=1;return collision
                other=arms['B' if self.key=='A' else 'A'].body_id
                if c.getClosestPoints(self.arm.body_id,other,MARGIN):return 'other robot proximity'
                if self.held_body is not None and c.getClosestPoints(self.held_body,other,MARGIN):return 'carried object near other robot'
                return None
            def _attach_after_contact(self,body):
                ok=super()._attach_after_contact(body)
                if ok:holding[self.key]=body
                return ok
            def _place(self,*args,**kw):
                out=super()._place(*args,**kw)
                holding.pop(self.key,None);return out
        controllers={k:Controller(k) for k in arms}
        step(120)
        def sync_shadow():
            for k,arm in arms.items():
                for j,q in zip(shadows[k].arm_joints+shadows[k].finger_joints,
                    [c.getJointState(arm.body_id,j)[0] for j in arm.arm_joints+arm.finger_joints]):
                    shadow.resetJointState(shadows[k].body_id,j,float(q))
        def check_pair(q):
            for k,values in q.items():
                for j,v in zip(shadows[k].arm_joints,values):shadow.resetJointState(shadows[k].body_id,j,float(v))
            shadow.performCollisionDetection();measured['preflight_samples']+=1
            if shadow.getClosestPoints(shadows['A'].body_id,shadows['B'].body_id,MARGIN):
                measured['blocked']+=1;return False
            for arm in shadows.values():
                if any(pnt[3]>=0 for pnt in shadow.getClosestPoints(arm.body_id,shadow_table,.005)):
                    measured['blocked']+=1;return False
                if any(shadow.getClosestPoints(arm.body_id,b,MARGIN) for b in shadow_obstacles.values()):
                    measured['blocked']+=1;return False
            return True
        def pair_move(goals,raised=None):
            sync_shadow()
            starts={k:list(arm.get_joint_positions()) for k,arm in arms.items()}
            goals={k:list(arms[k].validate_joint_targets(q)) for k,q in goals.items()}
            route,path=plan_candidates(starts,goals,check_pair,raised)
            if path is None:raise ManipulationError('No sampled joint path with inter-arm clearance')
            measured['routes'].append(route);publish('PAIR_PLAN',route=route,samples=len(path))
            for targets in path[1:]:
                for key,q in targets.items():arms[key].set_joint_targets(q)
                for _ in range(1200):
                    step(1)
                    for ctl in controllers.values():
                        fault=ctl._scene_collision(None)
                        if fault:hold_arms();raise ManipulationError('Pair motion collision: '+str(fault))
                    if all(max(abs(float(x)-float(y)) for x,y in zip(arms[k].get_joint_positions(),q))<=.018 for k,q in targets.items()):break
                else:raise ManipulationError('Paired waypoint timed out')
            for _ in range(480):
                step(1)
                for ctl in controllers.values():
                    fault=ctl._scene_collision(None)
                    if fault:hold_arms();raise ManipulationError('Pair settling collision: '+str(fault))
                if all(max(abs(float(x)-float(y)) for x,y in zip(arms[k].get_joint_positions(),q))<=.015
                       and max(abs(float(v)) for v in arms[k].get_joint_velocities())<=.04 for k,q in goals.items()):return
            raise ManipulationError('Paired motion did not settle')
        def register_obstacle():
            # Appears only between batches, never overlaps the parked arms.
            pos=(.58,-.17,.06);half=(.035,.04,.06)
            name='obstacle_dynamic';obstacles[name]=box(c,half,pos,[.9,.38,.12,1])
            shadow_obstacles[name]=box(shadow,half,pos,[.9,.38,.12,1])
            publish('OBSTACLE_DETECTED',aabb=[list(v) for v in c.getAABB(obstacles[name])],source='simulation geometry')
        def home(key):
            r=controllers[key].move_joints(HOME_POSE)
            if not r.success or not arms[key].wait_for_arm():raise ManipulationError('Home settling failed')
        def inspect(name,xy):
            # Two real RGB-D camera images. Known fixture XY only aims cameras;
            # segmentation identifies the simulated body; depth gives grasp XYZ.
            from simvla.sim.environment import CameraFrame
            from simvla.factory.vision import observed_position
            values=[]
            for eye in [(xy[0],xy[1],.82),(xy[0]+.22,xy[1]+.16,.82)]:
                vm=c.computeViewMatrix(eye,[*xy,0],[0,1,0])
                pm=c.computeProjectionMatrixFOV(48,640/480,.04,2.)
                w,h,rgba,depth,seg=c.getCameraImage(640,480,vm,pm,renderer=p.ER_TINY_RENDERER)
                frame=CameraFrame(np.asarray(rgba).reshape(h,w,4)[:,:,:3].astype(np.uint8),
                    np.asarray(depth).reshape(h,w),np.asarray(seg).reshape(h,w),tuple(vm),tuple(pm),w,h,.04,2.)
                v=observed_position(frame,objects[name])
                if v is not None:values.append(v)
            if len(values)!=2 or math.dist(*values)>.025:raise ManipulationError('Two camera localization views did not agree')
            xyz=[sum(v[i] for v in values)/2 for i in range(3)]
            if not .025<=xyz[2]<=.06:raise ManipulationError('Observed object height out of range')
            xyz[2]/=2
            obs=dict(kind='bolt',xyz=xyz,yaw_rad=0.,source='RGB-D depth + simulator instance mask',views=values)
            vision_observations.append(dict(part=name,**obs));publish('VISION_LOCALIZED',part=name,xyz=xyz)
            return obs
        def spawn(name,xy,color):
            uid=box(c,[.017,.017,.02],[*xy,.022],color,.045)
            c.changeDynamics(uid,-1,lateralFriction=.85,rollingFriction=.035,angularDamping=.35)
            objects[name]=uid;step(120)
        def verify(name,xy):
            body=objects[name];lo,hi=c.getAABB(body);lin,ang=c.getBaseVelocity(body)
            support=floor_support_contacts(c.getContactPoints(bodyA=body,bodyB=table),0)
            return settled(lo,hi,lin,ang,xy,.055,0,support)
        completed=[]
        def transfer_job(name,key,source,dest,stage,vision=True):
            nonlocal active
            active=Task(name,source,dest,(key,));zone.acquire(key)
            publish('RESERVED',robot=key,task=name,stage=stage);t=time.monotonic()
            ctl=controllers[key]
            obs=inspect(name,source) if vision else dict(kind='bolt',xyz=list(c.getBasePositionAndOrientation(objects[name])[0]),yaw_rad=0.)
            body,orn=ctl._pick(name,obs)
            ctl._place(name,body,orn,dest,dest,.055,.035,lambda:verify(name,dest))
            if not verify(name,dest):raise ManipulationError('Placement not verified')
            home(key)
            if not verify(name,dest):raise ManipulationError('Placement disturbed after return')
            zone.release(key);counts[key]+=1;times[key].append(time.monotonic()-t)
            result['jobs'].append(dict(task=name,robot=key,stage=stage,verified=True,seconds=round(times[key][-1],3)))
            publish('VERIFIED',robot=key,task=name,stage=stage)
        publish('READY',mode=mode)
        if mode in ('parallel','obstacle'):
            for index in range(jobs//2):
                if mode=='obstacle' and index==1:register_obstacle()
                targets={'A':(.43,-.29,.32),'B':(.43,.29,.32)}
                goals={k:ctl.solve_ik(targets[k]) for k,ctl in controllers.items()}
                raised={k:list(ctl.solve_ik((targets[k][0],targets[k][1],.40))) for k,ctl in controllers.items()}
                t=time.monotonic();before=measured['simultaneous_steps'];pair_move(goals,raised)
                for k,arm in arms.items():
                    if math.dist(arm.ee_pose()[0],targets[k])>.025:raise ManipulationError('Pair station target not reached')
                pair_move({k:HOME_POSE for k in arms})
                if mode=='parallel' and measured['simultaneous_steps']==before:raise ManipulationError('No concurrent measured arm movement')
                for k in arms:
                    counts[k]+=1;result['jobs'].append(dict(task=f'pair_{index+1}_{k}',robot=k,verified=True,seconds=round(time.monotonic()-t,3)))
                publish('PAIR_VERIFIED',batch=index+1,simultaneous_steps=measured['simultaneous_steps']-before)
        elif mode=='dispatch':
            # Learned scores only choose an eligible robot, never bypass checks.
            pending=[Task('inspection_'+str(i+1),(.43,0,.32),()) for i in range(jobs)]
            while pending:
                active=pending[0];key=dispatch(active.allowed,counts,times,policy);zone.acquire(key)
                publish('RESERVED',robot=key,task=active.name)
                t=time.monotonic()
                try:
                    r=controllers[key].move_to(active.source)
                    if not r.success:raise ManipulationError(r.message)
                except ManipulationError as exc:
                    other='B' if key=='A' else 'A'
                    parked=all(max(abs(float(q)-h) for q,h in zip(a.get_joint_positions(),HOME_POSE))<.015 and max(abs(float(v)) for v in a.get_joint_velocities())<.04 for a in arms.values())
                    if str(exc).startswith('Preflight ') and parked and other in active.allowed:
                        pending[0]=Task(active.name,active.source,(),(other,));zone.release(key);measured['reassignments']+=1
                        publish('REASSIGNED',task=active.name,robot=key,next_robot=other);continue
                    raise
                if math.dist(arms[key].ee_pose()[0],active.source)>.025:raise ManipulationError('Inspection target not reached')
                home(key);zone.release(key);counts[key]+=1;times[key].append(time.monotonic()-t)
                result['jobs'].append(dict(task=active.name,robot=key,verified=True,seconds=round(times[key][-1],3)))
                pending.pop(0);publish('VERIFIED',robot=key,task=active.name)
        elif mode=='handover':
            # Supported handover: A releases onto a verified buffer; B picks the
            # same physical body after A is home. No airborne gripper-to-gripper.
            name='handover_cube';source=(.36,-.29);station=(.43,0);dest=(.61,.31)
            spawn(name,source,[.2,.75,.95,1])
            transfer_job(name,'A',source,station,'buffer deposit')
            if not verify(name,station):raise ManipulationError('Handover buffer not verified')
            publish('HANDOVER_READY',body_id=objects[name])
            transfer_job(name,'B',station,dest,'buffer collection')
            completed.append((name,dest))
        elif mode=='vision':
            name='vision_cube';source=(.36,-.29);dest=(.61,-.31)
            spawn(name,source,[.2,.75,.95,1]);transfer_job(name,'A',source,dest,'vision guided pick')
            completed.append((name,dest))
        elif mode=='conveyor':
            # Velocity-indexed common belt, one part at a time; no moving grasp.
            marker=c.createVisualShape(p.GEOM_BOX,halfExtents=[.19,.055,.001],rgbaColor=[.08,.1,.13,1])
            c.createMultiBody(0,-1,marker,basePosition=[.35,0,.002])
            for index,key in enumerate(('A','B')):
                name=f'feed_{index+1}_cube';source=(.24,0);dest=(.61,-.31 if key=='A' else .31)
                spawn(name,source,[.2,.65,.9,1] if key=='A' else [.9,.5,.2,1]);body=objects[name]
                c.changeDynamics(body,-1,lateralFriction=0.)
                publish('BELT_FEEDING',task=name,robot=key)
                for _ in range(600):
                    pos=c.getBasePositionAndOrientation(body)[0]
                    if pos[0]>=.43:break
                    if abs(pos[1])>.025 or pos[2]<.01:raise ManipulationError('Part left feed lane')
                    c.resetBaseVelocity(body,linearVelocity=[.12,0,0],angularVelocity=[0,0,0]);step(1)
                else:raise ManipulationError('Feed gate timeout')
                c.resetBaseVelocity(body,linearVelocity=[0,0,0],angularVelocity=[0,0,0]);c.changeDynamics(body,-1,lateralFriction=.85);step(72)
                transfer_job(name,key,(.43,0),dest,'indexed feed transfer');completed.append((name,dest))
        for name,dest in completed:
            if not verify(name,dest):raise ManipulationError('Final batch recheck failed: '+name)
        result['vision_observations']=vision_observations
        result['verified_final_objects']=len(completed)
        result['state']='COMPLETE';publish('COMPLETE')
    except (Exception,KeyboardInterrupt) as exc:
        result['state']='STOPPED' if stop.exists() or isinstance(exc,KeyboardInterrupt) else 'FAILED'
        result['error']=str(exc);result['failed_task']=active.name if active else None
        try:hold_arms();publish(result['state'],error=str(exc))
        except Exception:pass
        # Never release held constraints or reassign mid-motion after a fault.
    finally:
        result['vision_observations']=vision_observations
        result.update(metrics=measured,allocation=counts,elapsed_wall_s=round(time.monotonic()-start,3),
                      zone_owner=zone.owner,success=result['state']=='COMPLETE')
        write(folder/'result.json',result)
        # Actual event trace from this run; not a learned policy ground truth.
        write(folder/'events.json',{'mode':mode,'events':events,'vision_observations':vision_observations})
        if gui:
            end=time.monotonic()+hold
            while time.monotonic()<end and not stop.exists():time.sleep(.1)
        if shadow is not None:shadow.disconnect()
        c.disconnect()
    return result

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--gui',action='store_true');a.add_argument('--mode',choices=MODES,default='parallel');a.add_argument('--policy',type=Path)
    a.add_argument('--jobs',type=int,choices=range(1,9),default=4)
    a.add_argument('--hold',type=int,choices=range(31),default=10)
    a.add_argument('--output',type=Path,required=True)
    cfg=a.parse_args()
    return int(not run(cfg.output,cfg.gui,cfg.mode,cfg.jobs,cfg.hold,(read(cfg.policy,{}) or {}).get('policy') if cfg.policy else None)['success'])
if __name__=='__main__':sys.exit(main())
