"""Experimental shared-client Panda lab. No production MES or KPIs are changed."""
import argparse, math, time, sys, json
from pathlib import Path
from types import SimpleNamespace
from coord100 import Task, Zone, choose, joint_samples
from native91_camera import write

MARGIN=.025
BASES={'A':(0,-.48,0),'B':(0,.48,0)}

def run(folder,gui,transfer=False,jobs=4,hold=10):
    import numpy as np
    import pybullet as p, pybullet_data
    from pybullet_utils.bullet_client import BulletClient
    from simvla.robot.arm import RobotArm, HOME_POSE
    from simvla.factory.workcell import FactoryController
    from simvla.factory.placement import settled, floor_support_contacts
    from simvla.manipulation.controller import ManipulationError
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    stop=folder/'stop.request'
    c=BulletClient(connection_mode=p.GUI if gui else p.DIRECT)
    shadow=None;arms={};zone=Zone();events=[];counts={'A':0,'B':0};times={'A':[],'B':[]}
    measured={'steps':0,'preflight_samples':0,'clearance_violation_min_m':None,'inter_robot_contact_events':0,'scene_contact_events':0,'blocked':0,'reassignments':0}
    start=time.monotonic();result={'state':'FAILED','jobs':[], 'simulation_only':True,
        'scope':'shared transfer lab (known fixtures)' if transfer else 'shared motion lab'}
    table=None;objects={};holding={};active=None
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
            c.addUserDebugText('EXCLUSIVE SHARED STATION',[.48,0,.11],[1,.65,.15],1.3)
        marker=c.createVisualShape(p.GEOM_BOX,halfExtents=[.12,.20,.001],rgbaColor=[.90,.62,.15,1])
        c.createMultiBody(0,-1,marker,basePosition=[.49,0,.001])
        # Station marker is visual only; the common table supplies collision geometry.
        class Env:
            def __init__(self,key):
                self.arm=arms[key];self.client=c;self.mode='conveyor';self.feeding=False
                self.contact_events=0;self.motion_routes=[]
            @property
            def bodies(self):return {'table':table,**objects}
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
        if transfer:
            # Known fixture locations, not a perception/defect classification test.
            # Each arm has a transfer reachable from its own base. Transfers run
            # sequentially under the same shared-zone lock.
            pending=[]
            for key,sign in [('A',-1),('B',1)]:
                name='sample_'+key+'_cube';source=(.36,sign*.29,.02);dest=(.61,sign*.31)
                objects[name]=box(c,[.017,.017,.02],source,[.2,.75,.95,1] if key=='A' else [.95,.55,.18,1],.045)
                c.changeDynamics(objects[name],-1,lateralFriction=.85,rollingFriction=.035,angularDamping=.35)
                if gui:c.addUserDebugText('DEST '+key,[*dest,.085],[.4,1,.5],1.1)
                pending.append(Task(name,source,dest,(key,)))
            step(120)
        else:
            pending=[Task('inspection_'+str(i+1),(.43,0,.32),()) for i in range(jobs)]
        completed_transfers=[]
        publish('READY',pending=len(pending))
        while pending:
            active,robot=choose(pending,tuple(arms),counts,times);zone.acquire(robot)
            publish('RESERVED',robot=robot,task=active.name)
            t=time.monotonic();ctl=controllers[robot];arm=arms[robot]
            if transfer:
                body=objects[active.name]
                xyz=list(c.getBasePositionAndOrientation(body)[0])
                obs=dict(xyz=xyz,kind='bolt',yaw_rad=0.)
                body,orn=ctl._pick(active.name,obs)
                def verify():
                    lo,hi=c.getAABB(body);lin,ang=c.getBaseVelocity(body)
                    support=floor_support_contacts(c.getContactPoints(bodyA=body,bodyB=table),0)
                    return settled(lo,hi,lin,ang,active.destination,.055,0,support)
                ctl._place(active.name,body,orn,active.destination,active.destination,.055,.035,verify)
                if not verify():raise ManipulationError('Final placement verification failed')
                completed_transfers.append((active.name,active.destination))
            else:
                # Real IK joint motion to shared inspection station, not object sorting.
                try:
                    r=ctl.move_to(active.source)
                    if not r.success:raise ManipulationError(r.message)
                except ManipulationError as exc:
                    other='B' if robot=='A' else 'A'
                    at_home=all(max(abs(float(q)-h) for q,h in zip(a.get_joint_positions(),HOME_POSE))<.015 and
                                max(abs(float(v)) for v in a.get_joint_velocities())<.04 for a in arms.values())
                    # Only an unexecuted geometric rejection at home can be
                    # reallocated. A physical fault never retries blindly.
                    if str(exc).startswith('Preflight ') and at_home and other in active.allowed:
                        pending[pending.index(active)]=Task(active.name,active.source,active.destination,(other,))
                        zone.release(robot);measured['reassignments']+=1
                        publish('REASSIGNED',task=active.name,robot=robot,next_robot=other,reason=str(exc))
                        continue
                    raise
                if math.dist(arm.ee_pose()[0],active.source)>.025:raise ManipulationError('Station target not reached')
            # Exclusive zone is released only once arm has returned home.
            r=ctl.move_joints(HOME_POSE)
            if not r.success:raise ManipulationError(r.message)
            if not arm.wait_for_arm():raise ManipulationError('Home settling failed')
            elapsed=time.monotonic()-t
            counts[robot]+=1;times[robot].append(elapsed)
            result['jobs'].append(dict(task=active.name,robot=robot,verified=True,seconds=round(elapsed,3)))
            pending.remove(active);zone.release(robot)
            publish('VERIFIED',robot=robot,task=active.name)
        for name,dest in completed_transfers:
            body=objects[name];lo,hi=c.getAABB(body);lin,ang=c.getBaseVelocity(body)
            support=floor_support_contacts(c.getContactPoints(bodyA=body,bodyB=table),0)
            if not settled(lo,hi,lin,ang,dest,.055,0,support):
                raise ManipulationError('Final batch recheck failed: '+name)
        result['state']='COMPLETE';publish('COMPLETE')
    except (Exception,KeyboardInterrupt) as exc:
        result['state']='STOPPED' if stop.exists() or isinstance(exc,KeyboardInterrupt) else 'FAILED'
        result['error']=str(exc);result['failed_task']=active.name if active else None
        try:hold_arms();publish(result['state'],error=str(exc))
        except Exception:pass
        # Never release held constraints or reassign mid-motion after a fault.
    finally:
        result.update(metrics=measured,allocation=counts,elapsed_wall_s=round(time.monotonic()-start,3),
                      zone_owner=zone.owner,success=result['state']=='COMPLETE')
        write(folder/'result.json',result)
        if gui:
            end=time.monotonic()+hold
            while time.monotonic()<end and not stop.exists():time.sleep(.1)
        if shadow is not None:shadow.disconnect()
        c.disconnect()
    return result

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--gui',action='store_true');a.add_argument('--transfer',action='store_true')
    a.add_argument('--jobs',type=int,choices=range(1,9),default=4)
    a.add_argument('--hold',type=int,choices=range(31),default=10)
    a.add_argument('--output',type=Path,required=True)
    cfg=a.parse_args()
    return int(not run(cfg.output,cfg.gui,cfg.transfer,cfg.jobs,cfg.hold)['success'])
if __name__=='__main__':sys.exit(main())
