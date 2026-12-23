"""Unified Panda factory research lab: existing contact-confirmed grasp controller.
Simulation only. No hardware connections or production MES writes.
"""
import argparse, itertools, json, math, os, time, random
from training320 import observation,predict
from pathlib import Path
from native91_camera import write, png_rgb

COUNTS=(2,4,6)
COLORS={'accept':(.09,.80,.20,1),'reject':(.90,.07,.07,1)}

def station_plan(robots,cycles):
    if robots not in COUNTS or cycles not in (1,2,3):raise ValueError('Choose 2, 4 or 6 robots and 1–3 cycles')
    return [{'robot':chr(65+i),'y':(i-(robots-1)/2)*1.42,'cycle':j+1,
             'expected':'reject' if (i+j)%2 else 'accept'} for j in range(cycles) for i in range(robots)]

def drop_xy(y,decision,slot):
    if decision not in COLORS or slot not in range(3):raise ValueError('Invalid destination/slot')
    return (.49+(.08*slot),y+(.25 if decision=='accept' else -.25))

def classify(rgb,mask):
    import numpy as np
    values=np.asarray(rgb)[mask]
    if len(values)<30:raise ValueError('Insufficient inspection pixels')
    r,g,b=np.median(values.astype(float),axis=0)
    if r>75 and r>1.5*g and r>1.5*b:return 'reject'
    if g>65 and g>1.45*r and g>1.35*b:return 'accept'
    raise ValueError('Ambiguous paint inspection; stopping rather than guessing')

def run(out,robots=4,cycles=1,gui=False,hold=6,scenario='production',pace='fast',view='factory',cart_enabled=True,*,seed=0,model=None,external_stop=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if (out/'result.json').exists():raise ValueError('Use a new output folder')
    plan=station_plan(robots,cycles);rng=random.Random(seed)
    # Randomized station order, independent quality label and bounded paint variation.
    for job in plan:job['expected']=rng.choice(('accept','reject'))
    rng.shuffle(plan)
    stop=out/'stop.request';t0=time.monotonic();c=shadow=None
    arms={};sh={};tables={};st={};parts={};controllers={};events=[];allowed={};stats=dict(physics_steps=0,preflight_samples=0,verified_parts=0,correct_routes=0,accepted=0,rejected=0,inter_robot_contacts=0,scene_contacts=0,proximity_stops=0,cart_arrivals=0,cart_payload_verified=0)
    result=dict(state='FAILED',success=False,simulation_only=True,scope='shared Panda factory; indexed local belts; contact-confirmed simulated grasp; painted quality proxy; separate preloaded cart',robots=robots,requested=len(plan) if scenario=='production' else 0,jobs=[],**stats)
    result.update(training_schema='simvla320-v1',seed=seed,policy_mode='learned' if model else 'expert',observations=[],policy_decisions=[])
    trace=None;context=None;stage=None
    def stopped():return stop.exists() or (external_stop is not None and Path(external_stop).exists())
    def emit(state,**extra):
        row=dict(state=state,wall_s=round(time.monotonic()-t0,3),**extra);events.append(row);print(json.dumps(row),flush=True);write(out/'live.json',dict(event=row,metrics=dict(stats)))
    def check_stop():
        if stopped():raise InterruptedError('Operator stop')
    try:
        check_stop()
        if model and model.get('schema')!='simvla320-router-v1':raise ValueError('Invalid router model schema')
        trace=(out/'joint_trace.jsonl').open('x',encoding='utf8')
        import numpy as np, pybullet as p, pybullet_data
        from pybullet_utils.bullet_client import BulletClient
        from simvla.robot.arm import RobotArm,HOME_POSE
        from simvla.factory.workcell import FactoryController
        from simvla.factory.placement import settled,floor_support_contacts
        from simvla.factory.vision import observed_position,mask_for
        from simvla.sim.environment import CameraFrame
        from coord100 import joint_samples
        c=BulletClient(connection_mode=p.GUI if gui else p.DIRECT);shadow=BulletClient(connection_mode=p.DIRECT)
        bases={chr(65+i):(0.,(i-(robots-1)/2)*1.42,0.) for i in range(robots)}; span=robots*.71
        floor_z=-.72;cart=None;payload=None;last_frame=0.;active_robot='A'
        def box(cl,half,pos,color,mass=0,visual=False):
            co=-1 if visual else cl.createCollisionShape(p.GEOM_BOX,halfExtents=half)
            vi=cl.createVisualShape(p.GEOM_BOX,halfExtents=half,rgbaColor=color)
            return cl.createMultiBody(mass,co,vi,basePosition=pos)
        def setup(cl,ts):
            cl.setAdditionalSearchPath(pybullet_data.getDataPath());cl.setGravity(0,0,-9.81);cl.setTimeStep(1/240);cl.setPhysicsEngineParameter(numSolverIterations=80)
            floor=box(cl,[1.6,span+.5,.05],[.55,0,floor_z-.05],[.24,.28,.32,1])
            for k,(_,y,_) in bases.items():
                ts[k]=box(cl,[.58,.56,.025],[.30,y,-.025],[.18,.23,.28,1])
                if cl is c:
                    for x in (-.19,.79):
                        for yy in (y-.45,y+.45):box(cl,[.035,.035,.34],[x,yy,-.36],[.44,.49,.53,1],visual=True)
                    box(cl,[.21,.068,.001],[.59,y,.001],[.09,.12,.15,1],visual=True)
                    for z in range(8):box(cl,[.003,.063,.001],[.40+z*.052,y,.003],[.34,.39,.43,1],visual=True)
                    for dest,col in COLORS.items():
                        x,yy=drop_xy(y,dest,1);box(cl,[.124,.063,.001],[x,yy,.001],col,visual=True)
                    if gui:
                        cl.addUserDebugText('PANDA '+k,[0,y,.79],[.8,.92,1],1.25)
                        cl.addUserDebugText('FEED '+k,[.74,y,.10],[.95,.78,.32],.9)
            if cl is c:
                # A marked transport aisle on the floor, not collision geometry.
                box(cl,[.24,span+.14,.001],[1.27,0,floor_z+.001],[.10,.16,.21,1],visual=True)
                for xx in (1.02,1.52):
                    box(cl,[.012,span+.14,.001],[xx,0,floor_z+.003],[.90,.67,.19,1],visual=True)
                for i in range(robots*5):
                    yy=(i-(robots*5-1)/2)*.27
                    box(cl,[.009,.055,.001],[1.27,yy,floor_z+.003],[.59,.65,.68,1],visual=True)
            return floor
        floor=setup(c,tables);setup(shadow,st)
        def capture(force=False):
            nonlocal last_frame
            if not force and time.monotonic()-last_frame<.75:return
            last_frame=time.monotonic()
            target=[.40,bases[active_robot][1],.2] if view=='station' else [.55,0,-.02]
            if cart is not None and view=='station':target=list(c.getBasePositionAndOrientation(cart)[0])
            distance=1.55 if view=='station' else 2.8+robots*.48
            vm=c.computeViewMatrixFromYawPitchRoll(target,distance,55,-39,0,2);pm=c.computeProjectionMatrixFOV(50,16/9,.05,20)
            w,h,rgba,_,_=c.getCameraImage(800,450,vm,pm,renderer=p.ER_TINY_RENDERER)
            raw=np.asarray(rgba,dtype=np.uint8).reshape(h,w,4)[:,:,:3].copy();tmp=out/'camera.tmp';tmp.write_bytes(png_rgb(w,h,raw.tobytes()))
            try:os.replace(tmp,out/'camera.png')
            except PermissionError:tmp.unlink(missing_ok=True)
        def view_reset():
            if gui:
                target=[.4,bases[active_robot][1],.2] if view=='station' else [.55,0,-.02]
                c.resetDebugVisualizerCamera(1.55 if view=='station' else 2.8+robots*.48,55,-39,target)
        def step(n=1):
            for _ in range(n):
                check_stop();c.stepSimulation();stats['physics_steps']+=1
                for a,b in itertools.combinations(arms.values(),2):
                    if c.getContactPoints(a.body_id,b.body_id):stats['inter_robot_contacts']+=1;raise RuntimeError('Inter-arm contact')
                    if c.getClosestPoints(a.body_id,b.body_id,.025):stats['proximity_stops']+=1;raise RuntimeError('Inter-arm proximity')
                for k,a in arms.items():
                    for table in tables.values():
                        if any(q[3]>=0 for q in c.getContactPoints(a.body_id,table)):stats['scene_contacts']+=1;raise RuntimeError('Arm/table contact')
                    for name,b in parts.items():
                        if allowed.get(k)==b:continue
                        if c.getContactPoints(a.body_id,b):stats['scene_contacts']+=1;raise RuntimeError('Unexpected arm/part contact: '+name)
                    if cart is not None and c.getClosestPoints(a.body_id,cart,.025):stats['proximity_stops']+=1;raise RuntimeError('Arm/cart proximity')
                if context and stats['physics_steps']%12==0:
                    a=arms[context['robot']]
                    row=dict(step=stats['physics_steps'],stage=stage,robot=context['robot'],part=context['part'],q=a.get_joint_positions().tolist(),target=a._targets.tolist(),object_xyz=list(c.getBasePositionAndOrientation(parts[context['part']])[0]),destination=context['destination'],gripper_width=a.gripper_width())
                    trace.write(json.dumps(row)+'\n')
                if gui:time.sleep(1/(720 if pace=='fast' else 240))
                if stats['physics_steps']%96==0:capture()
        for k,pos in bases.items():
            arms[k]=RobotArm(c,step,base_position=pos);sh[k]=RobotArm(shadow,lambda n:None,base_position=pos)
        if gui:c.configureDebugVisualizer(p.COV_ENABLE_GUI,0);view_reset()
        class Env:
            def __init__(self,k):self.arm=arms[k];self.client=c;self.mode='conveyor';self.feeding=False;self.contact_events=0;self.motion_routes=[];self.k=k
            @property
            def bodies(self):return {'table':tables[self.k],**parts}
            def step(self,n=1):step(n)
            def wait_placement(self,name,check,steps=1440):
                stable=0
                for _ in range(steps//24):
                    step(24);stable=stable+1 if check() else 0
                    if stable>=3:return True
                return False
            def placement_diagnostics(self,name):
                b=parts[name];lo,hi=c.getAABB(b);lin,ang=c.getBaseVelocity(b);return dict(lo=list(lo),hi=list(hi),linear=list(lin),angular=list(ang))
        class Controller(FactoryController):
            def __init__(self,k):super().__init__(Env(k),waypoint_count=24);self.key=k
            def move_joints(self,target,**kw):
                goal=self.arm.validate_joint_targets(target);moving=sh[self.key]
                for k,a in arms.items():
                    for j in a.arm_joints+a.finger_joints:shadow.resetJointState(sh[k].body_id,j,float(c.getJointState(a.body_id,j)[0]))
                for q in joint_samples(list(self.arm.get_joint_positions()),list(goal)):
                    check_stop()
                    for j,v in zip(moving.arm_joints,q):shadow.resetJointState(moving.body_id,j,float(v))
                    shadow.performCollisionDetection();stats['preflight_samples']+=1
                    if any(shadow.getClosestPoints(moving.body_id,b.body_id,.025) for k,b in sh.items() if k!=self.key):raise RuntimeError('Preflight arm clearance rejected')
                    if any(pt[3]>=0 for tab in st.values() for pt in shadow.getClosestPoints(moving.body_id,tab,.004)):raise RuntimeError('Preflight table clearance rejected')
                return super().move_joints(goal,**kw)
        controllers={k:Controller(k) for k in arms}
        step(60);capture(True);emit('READY')
        slots={(k,d):0 for k in arms for d in COLORS}
        def verify(name,xy,k):
            b=parts[name];lo,hi=c.getAABB(b);lin,ang=c.getBaseVelocity(b)
            return settled(lo,hi,lin,ang,xy,.037,0,floor_support_contacts(c.getContactPoints(bodyA=b,bodyB=tables[k]),0))
        if scenario=='production':
            for i,job in enumerate(plan):
                check_stop();k=job['robot'];y=job['y'];active_robot=k
                if view=='station':view_reset()
                name=f'part_{i+1:03d}_cube';col=tuple(max(0,min(1,v+rng.uniform(-.045,.045))) for v in COLORS[job['expected']][:3])+(1.,);b=box(c,[.017,.017,.020],[.75,y,.022],col,.045);parts[name]=b
                c.changeDynamics(b,-1,lateralFriction=.0,rollingFriction=.0,angularDamping=.35)
                ctl=controllers[k];ctl.env.feeding=True;emit('FEED',robot=k,part=name)
                try:
                    for tick in range(1000):
                        pos=c.getBasePositionAndOrientation(b)[0]
                        if abs(pos[1]-y)>.045 or pos[2]<.01:raise RuntimeError('Part left feed lane')
                        if pos[0]<=.43:break
                        c.resetBaseVelocity(b,linearVelocity=[-.24,0,0],angularVelocity=[0,0,0]);step()
                    else:raise RuntimeError('Feed gate timeout')
                finally:
                    c.resetBaseVelocity(b,linearVelocity=[0,0,0],angularVelocity=[0,0,0]);c.changeDynamics(b,-1,lateralFriction=.85,rollingFriction=.035);ctl.env.feeding=False
                step(72);positions=[];decisions=[];features=[]
                for eye in [(.43,y,.82),(.65,y+.16,.82)]:
                    vm=c.computeViewMatrix(eye,[.43,y,0],[0,1,0]);pm=c.computeProjectionMatrixFOV(48,640/480,.04,2.)
                    w,h,rgba,dep,seg=c.getCameraImage(640,480,vm,pm,renderer=p.ER_TINY_RENDERER)
                    frame=CameraFrame(np.asarray(rgba).reshape(h,w,4)[:,:,:3].astype(np.uint8),np.asarray(dep).reshape(h,w),np.asarray(seg).reshape(h,w),tuple(vm),tuple(pm),w,h,.04,2.)
                    xyz=observed_position(frame,b)
                    if xyz is None:raise RuntimeError('Camera could not localize part')
                    positions.append(xyz);mask=mask_for(frame,b);decisions.append(classify(frame.rgb,mask));features.append(observation(frame.rgb,mask))
                    np.savez_compressed(out/f'{name}_view{len(features)}.npz',rgb=frame.rgb[::4,::4],depth_buffer=frame.depth_buffer[::4,::4],mask=mask[::4,::4],view=np.asarray(vm),projection=np.asarray(pm))
                if decisions[0]!=decisions[1] or math.dist(*positions)>.025:raise RuntimeError('Camera views disagree')
                xyz=np.mean(positions,axis=0).tolist()
                if not .025<=xyz[2]<=.06:raise RuntimeError('Part height outside known cube range')
                xyz[2]/=2;expert=decisions[0]
                feat=np.mean(features,axis=0).tolist()
                result['observations'].append(dict(part=name,robot=k,features=feat,xyz=xyz,expert=expert,expected=job['expected']))
                dest=expert
                if model:
                    guess,conf=predict(model,feat)
                    # Guard: no unverified or conflicting learned decision reaches motion.
                    result['policy_decisions'].append(dict(part=name,predicted=guess,expert=expert,confidence=conf,executed=guess==expert and conf>=.65))
                    if guess!=expert or conf<.65:raise RuntimeError('Learned router rejected by expert/confidence guard')
                    dest=guess
                slot=slots[k,dest];xy=drop_xy(y,dest,slot)
                context=dict(robot=k,part=name,destination=list(xy));stage='pick'
                emit('INSPECTED',robot=k,part=name,decision=dest,xyz=xyz);allowed[k]=b
                body,orn=ctl._pick(name,dict(kind='bolt',xyz=xyz,yaw_rad=0.))
                emit('GRASP_CONFIRMED',robot=k,part=name)
                stage='place';ctl._place(name,body,orn,xy,xy,.037,.035,lambda:verify(name,xy,k))
                allowed.pop(k,None)
                stage='home';motion=ctl.move_joints(HOME_POSE)
                if not motion.success or not arms[k].wait_for_arm() or not verify(name,xy,k):raise RuntimeError('Home or final placement failed')
                slots[k,dest]+=1;stats['verified_parts']+=1;stats['correct_routes']+=int(dest==job['expected']);stats['accepted' if dest=='accept' else 'rejected']+=1
                result['jobs'].append(dict(robot=k,part=name,decision=dest,expected=job['expected'],verified=True,correct=dest==job['expected'],destination=list(xy)))
                context=None;stage=None;capture(True);emit('PLACEMENT_VERIFIED',robot=k,part=name,decision=dest)
            if stats['correct_routes']!=len(plan):raise RuntimeError('One or more paint routes incorrect')
        else:
            for job in plan:
                active_robot=job['robot'];k=active_robot;y=job['y'];view_reset();ctl=controllers[k]
                target=(.43,y,.32);r=ctl.move_to(target)
                if not r.success or math.dist(arms[k].ee_pose()[0],target)>.025:raise RuntimeError('Inspection pose failed')
                capture(True);r=ctl.move_joints(HOME_POSE)
                if not r.success or not arms[k].wait_for_arm():raise RuntimeError('Home failed')
                result['jobs'].append(dict(robot=k,cycle=job['cycle'],verified=True,scope='pose inspection'));emit('POSE_VERIFIED',robot=k)
        if cart_enabled:
            # Separate preloaded payload. Velocity-driven chassis with decorative wheels.
            begin=-span+.25;end=span-.25;x=1.27;z=floor_z+.095
            shape=c.createCollisionShape(p.GEOM_BOX,halfExtents=[.16,.22,.095])
            wheels=[(xx,yy,-.042) for xx in (-.154,.154) for yy in (-.14,.14)]
            vis=c.createVisualShapeArray(shapeTypes=[p.GEOM_BOX]+[p.GEOM_CYLINDER]*4,
                halfExtents=[[.16,.22,.095]]+[[0,0,0]]*4,radii=[0]+[.052]*4,lengths=[0]+[.035]*4,
                rgbaColors=[[.12,.55,.82,1]]+[[.055,.065,.075,1]]*4,
                visualFramePositions=[[0,0,0]]+wheels,
                visualFrameOrientations=[[0,0,0,1]]+[c.getQuaternionFromEuler([0,math.pi/2,0])]*4)
            cart=c.createMultiBody(2.4,shape,vis,basePosition=[x,begin,z])
            c.changeDynamics(cart,-1,lateralFriction=.6,angularDamping=.95)
            payload=box(c,[.055,.065,.045],[x,begin,z+.095+.047],[.95,.65,.14,1],.14)
            c.changeDynamics(payload,-1,lateralFriction=.95,angularDamping=.8);step(90)
            if gui:c.addUserDebugText('AMR / PRELOADED CARGO',[0,0,.29],[.95,.79,.3],1.2,parentObjectUniqueId=cart)
            emit('CART_TRANSPORT');speed=0.
            if gui and view=='station':c.resetDebugVisualizerCamera(2.0,55,-35,[x,begin,z])
            for tick in range(24000):
                pos,orn=c.getBasePositionAndOrientation(cart);delta=end-pos[1]
                if abs(pos[0]-x)>.07 or c.getMatrixFromQuaternion(orn)[8]<.97:raise RuntimeError('Cart deviated from lane')
                if delta<=.015:break
                speed=min(.50,speed+.008,max(.06,delta*1.5));c.resetBaseVelocity(cart,linearVelocity=[0,speed,0],angularVelocity=[0,0,0]);step()
                if gui and view=='station' and tick%120==0:c.resetDebugVisualizerCamera(2.0,55,-35,pos)
                if any(c.getContactPoints(cart,b) for b in tables.values()):raise RuntimeError('Cart touched station')
            else:raise RuntimeError('Cart timeout')
            c.resetBaseVelocity(cart,linearVelocity=[0,0,0],angularVelocity=[0,0,0]);step(120)
            pos=c.getBasePositionAndOrientation(cart)[0];cargo=c.getBasePositionAndOrientation(payload)[0];lo,hi=c.getAABB(payload)
            if abs(pos[1]-end)>.06 or not c.getContactPoints(payload,cart) or abs(cargo[0]-pos[0])>.11 or abs(cargo[1]-pos[1])>.15:raise RuntimeError('Cart delivery/support not verified')
            stats['cart_arrivals']=1;stats['cart_payload_verified']=1;emit('CART_VERIFIED');capture(True)
        result.update(state='COMPLETE',success=True);emit('COMPLETE')
    except (Exception,KeyboardInterrupt) as exc:
        result.update(state='STOPPED' if stopped() or isinstance(exc,(InterruptedError,KeyboardInterrupt)) else 'FAILED',error=str(exc));emit(result['state'],error=str(exc))
        for a in arms.values():
            try:a.set_joint_targets(a.get_joint_positions())
            except Exception:pass
    finally:
        if trace:trace.close()
        result.update(stats);result['elapsed_wall_s']=round(time.monotonic()-t0,3);write(out/'result.json',result);write(out/'events.json',events)
        if c:
            if gui:
                until=time.monotonic()+hold
                while time.monotonic()<until and not stopped():time.sleep(.1)
            c.disconnect()
        if shadow:shadow.disconnect()
    return result

def main():
    a=argparse.ArgumentParser();a.add_argument('--output',required=True);a.add_argument('--robots',type=int,choices=COUNTS,default=4);a.add_argument('--cycles',type=int,choices=(1,2,3),default=1);a.add_argument('--gui',action='store_true');a.add_argument('--hold',type=int,default=6);a.add_argument('--scenario',choices=('production','inspection'),default='production');a.add_argument('--pace',choices=('fast','realtime'),default='fast');a.add_argument('--view',choices=('factory','station'),default='factory');a.add_argument('--no-cart',action='store_true');x=a.parse_args();return int(not run(x.output,x.robots,x.cycles,x.gui,x.hold,x.scenario,x.pace,x.view,not x.no_cart)['success'])
if __name__=='__main__':raise SystemExit(main())
