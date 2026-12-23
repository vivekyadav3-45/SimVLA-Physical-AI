"""Experimental shared-world four-station lab. Simulation only, no real hardware."""
import argparse, itertools, json, math, time, sys
from pathlib import Path
from types import SimpleNamespace
from coord110 import synchronized
from native91_camera import write, png_rgb

def run(out, robots=4, cycles=2, gui=False, hold=5, scenario='inspection'):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if (out/'result.json').exists():raise ValueError('Use a new output folder.')
    if robots not in (2,3,4) or not 1<=cycles<=8:raise ValueError('Invalid robot count or cycles')
    if scenario not in ('inspection','fault','conveyor'):raise ValueError('Unknown scenario')
    start=time.monotonic();stop=out/'stop.request';c=shadow=None;arms={};events=[];trace=[]
    stats=dict(physics_steps=0,preflight_samples=0,inter_robot_contacts=0,scene_contacts=0,
               proximity_stops=0,simultaneous_steps=0,peak_moving_robots=0,dispatch_skips=0)
    result=dict(state='FAILED',success=False,simulation_only=True,scenario=scenario,robots=robots,cycles=cycles,
                scope='separated stations in a common physics world; no airborne handover',jobs=[],metrics=stats)
    def emit(state,**kw):
        row=dict(state=state,wall_s=round(time.monotonic()-start,3),**kw);events.append(row)
        print(json.dumps(row),flush=True);write(out/'live.json',dict(event=row,metrics=stats))
    def keep_trace():
        if trace and trace[-1]['step']==stats['physics_steps']:return
        trace.append(dict(step=stats['physics_steps'],sim_s=stats['physics_steps']/240,
                          robots={k:dict(position=list(map(float,a.get_joint_positions())),
                            velocity=list(map(float,a.get_joint_velocities())),xyz=list(map(float,a.ee_pose()[0])))
                            for k,a in arms.items()}))
    try:
        if stop.exists():raise InterruptedError('Operator stop')
        import numpy as np
        import pybullet as p,pybullet_data
        from pybullet_utils.bullet_client import BulletClient
        from simvla.robot.arm import RobotArm,HOME_POSE
        from simvla.manipulation.controller import ManipulationController
        c=BulletClient(connection_mode=p.GUI if gui else p.DIRECT)
        shadow=BulletClient(connection_mode=p.DIRECT)
        bases={chr(65+i):(0.,(i-(robots-1)/2)*1.42,0.) for i in range(robots)}
        table={};st={};sh={}; obstacles=[];shob=[];parts=[]
        def box(cl,half,pos,rgba,mass=0.,visual_only=False):
            col=-1 if visual_only else cl.createCollisionShape(p.GEOM_BOX,halfExtents=half)
            vis=cl.createVisualShape(p.GEOM_BOX,halfExtents=half,rgbaColor=rgba)
            return cl.createMultiBody(mass,col,vis,basePosition=pos)
        def setup(cl,tables,obs):
            cl.setAdditionalSearchPath(pybullet_data.getDataPath());cl.setGravity(0,0,-9.81);cl.setTimeStep(1/240)
            cl.setPhysicsEngineParameter(numSolverIterations=80)
            # Plain floor replaces checkerboard, table geometry is real.
            box(cl,[4.,4.,.05],[.4,0,-.78],[.25,.29,.34,1])
            for k,(_,y,_) in bases.items():
                tables[k]=box(cl,[.58,.56,.025],[.30,y,-.025],[.16,.21,.27,1])
                # Rails, metal base and fasteners: decorative geometry outside robot reach.
                for x in (-.19,.79):
                    for yy in (y-.46,y+.46):
                        box(cl,[.035,.035,.34],[x,yy,-.39],[.33,.39,.43,1],visual_only=True)
                box(cl,[.10,.16,.002],[.48,y,.002],[.1,.64,.53,1],visual_only=True)
                if cl is c and gui:
                    cl.addUserDebugText('STATION '+k,[.48,y,.10],[.25,.95,.75],1.25)
                    cl.addUserDebugText('PANDA '+k,[0,y,.78],[.75,.9,1],1.25)
            # Continuous transfer lane is physically separate from moving robot arms.
            lane=box(cl,[.13,robots*.71,.025],[1.32,0,-.025],[.09,.12,.15,1])
            for x in (1.18,1.46):
                obs.append(box(cl,[.014,robots*.71,.025],[x,0,.025],[.66,.72,.76,1]))
            for i in range(robots*5):
                y=(i-(robots*5-1)/2)*.27
                box(cl,[.12,.008,.002],[1.32,y,.002],[.20,.26,.31,1],visual_only=True)
            return lane
        lane=setup(c,table,obstacles);setup(shadow,st,shob)
        def clear(cl,robots_map,tables,obs,live=False):
            for a,b in itertools.combinations(robots_map.values(),2):
                if cl.getContactPoints(a.body_id,b.body_id):
                    if live:stats['inter_robot_contacts']+=1
                    return False
                if cl.getClosestPoints(a.body_id,b.body_id,.025):
                    if live:stats['proximity_stops']+=1
                    return False
            for a in robots_map.values():
                for body in tables.values():
                    if any(pt[3]>=0 for pt in cl.getContactPoints(a.body_id,body)):
                        if live:stats['scene_contacts']+=1
                        return False
                    if any(pt[3]>=0 for pt in cl.getClosestPoints(a.body_id,body,.004)):
                        if live:stats['proximity_stops']+=1
                        return False
                for body in obs:
                    if cl.getClosestPoints(a.body_id,body,.025):
                        if live:stats['proximity_stops']+=1
                        return False
            return True
        def step(n=1):
            for _ in range(n):
                if stop.exists():raise InterruptedError('Operator stop')
                c.stepSimulation();stats['physics_steps']+=1
                if not clear(c,arms,table,obstacles,True):
                    raise RuntimeError('Scene or inter-robot clearance interlock')
                moving=sum(max(abs(float(v)) for v in a.get_joint_velocities())>.04 for a in arms.values())
                if moving>=2:stats['simultaneous_steps']+=1
                stats['peak_moving_robots']=max(stats['peak_moving_robots'],moving)
                if stats['physics_steps']%48==0:keep_trace()
                if gui:time.sleep(1/720)
        for k,pos in bases.items():
            arms[k]=RobotArm(c,step,base_position=pos)
            sh[k]=RobotArm(shadow,lambda n:None,base_position=pos)
        if gui:
            c.configureDebugVisualizer(p.COV_ENABLE_GUI,0)
            c.resetDebugVisualizerCamera(3.5 if robots<4 else 4.8,55,-47,[.50,0,.06])
        ctrls={k:ManipulationController(SimpleNamespace(arm=a,client=c,bodies={'table':table[k]})) for k,a in arms.items()}
        def move(goals):
            starts={k:list(a.get_joint_positions()) for k,a in arms.items()}
            goals={k:list(a.validate_joint_targets(goals[k])) for k,a in arms.items()}
            path=synchronized(starts,goals,.07)
            for q in path:
                if stop.exists():raise InterruptedError('Operator stop')
                for k,row in q.items():
                    for j,v in zip(sh[k].arm_joints,row):shadow.resetJointState(sh[k].body_id,j,float(v))
                shadow.performCollisionDetection();stats['preflight_samples']+=1
                if not clear(shadow,sh,st,shob):raise RuntimeError('Joint path rejected before execution')
            for q in path[1:]:
                for k,v in q.items():arms[k].set_joint_targets(v)
                for _ in range(720):
                    step()
                    if all(max(abs(float(x)-y) for x,y in zip(arms[k].get_joint_positions(),v))<.018 for k,v in q.items()):break
                else:raise RuntimeError('Waypoint timeout')
            for _ in range(480):
                step()
                if all(max(abs(float(x)-y) for x,y in zip(arms[k].get_joint_positions(),v))<.015 and
                       max(abs(float(x)) for x in arms[k].get_joint_velocities())<.04 for k,v in goals.items()):return
            raise RuntimeError('Motion settling timeout')
        def camera(label):
            vm=c.computeViewMatrixFromYawPitchRoll([.45,0,.1],4.6,55,-50,0,2)
            pm=c.computeProjectionMatrixFOV(50,16/9,.08,12)
            w,h,rgba,depth,seg=c.getCameraImage(960,540,vm,pm,renderer=p.ER_TINY_RENDERER)
            raw=np.asarray(rgba,dtype=np.uint8).reshape(h,w,4)[:,:,:3].copy()
            (out/(label+'.png')).write_bytes(png_rgb(w,h,raw.tobytes()))
            np.savez_compressed(out/(label+'_rgbd.npz'),rgb=raw,depth_buffer=np.asarray(depth).reshape(h,w),
                                segmentation=np.asarray(seg).reshape(h,w),view=vm,projection=pm,near=.08,far=12.)
            write(out/(label+'_labels.json'),dict(robots={k:a.body_id for k,a in arms.items()},part_ids=parts,
                   source='simulator instance segmentation; depth buffer is not metric depth'))
        step(60);emit('READY')
        camera('initial')
        if scenario=='conveyor':
            # Continuous velocity-indexed stream, no robot pickup in this scenario.
            spacing=.24;begin=-robots*.71+.17;end=robots*.71-.17
            count=min(8,cycles*2);next_part=0;active={};arrivals=[]
            for tick in range(24000):
                if next_part<count and (not active or all(c.getBasePositionAndOrientation(b)[0][1]>begin+spacing for b in active)):
                    b=box(c,[.026,.026,.026],[1.32,begin,.028],[.82,.51,.12,1],.035)
                    c.changeDynamics(b,-1,lateralFriction=0.);parts.append(b);active[b]=next_part;next_part+=1
                    emit('FEED',part=next_part)
                for b,i in list(active.items()):
                    pos=c.getBasePositionAndOrientation(b)[0]
                    if abs(pos[0]-1.32)>.075 or pos[2]<.005:raise RuntimeError('Part left lane')
                    if pos[1]>=end:
                        arrivals.append(i);c.removeBody(b);active.pop(b);parts.remove(b)
                        emit('EXIT',part=i+1)
                    else:c.resetBaseVelocity(b,linearVelocity=[0,.25,0],angularVelocity=[0,0,0])
                for a,b in itertools.combinations(active,2):
                    if c.getContactPoints(a,b):raise RuntimeError('Conveyor part contact')
                step()
                if tick==240:camera('conveyor')
                if len(arrivals)==count:break
            if len(arrivals)!=count:raise RuntimeError('Feed timed out')
            result['jobs']=[dict(part=i+1,verified=True,scope='exit gate crossed') for i in arrivals]
            result['feed_count']=count
        else:
            for cycle in range(cycles):
                enabled=list(arms)
                if scenario=='fault' and cycle==0:
                    unavailable=enabled.pop(-1);stats['dispatch_skips']+=1
                    emit('QUARANTINED',robot=unavailable,reason='injected pre-motion unavailable flag')
                targets={k:(.43,bases[k][1]+(.11 if cycle%2 else -.11),.32) for k in enabled}
                goals={k:ctrls[k].solve_ik(targets[k]) if k in enabled else HOME_POSE for k in arms}
                emit('MOTION',cycle=cycle+1,active=enabled);move(goals)
                for k in enabled:
                    if math.dist(arms[k].ee_pose()[0],targets[k])>.025:raise RuntimeError('Inspection target not attained: '+k)
                    result['jobs'].append(dict(robot=k,cycle=cycle+1,verified=True,kind='inspection pose'))
                camera('cycle_'+str(cycle+1));move({k:HOME_POSE for k in arms})
                emit('CYCLE_VERIFIED',cycle=cycle+1)
            if stats['peak_moving_robots']<2:raise RuntimeError('No concurrent measured movement')
        keep_trace();result['state']='COMPLETE';result['success']=True;emit('COMPLETE')
    except (Exception,KeyboardInterrupt) as e:
        result.update(state='STOPPED' if stop.exists() or isinstance(e,(InterruptedError,KeyboardInterrupt)) else 'FAILED',error=str(e))
        if c:
            for a in arms.values():
                try:a.set_joint_targets(a.get_joint_positions())
                except Exception:pass
        emit(result['state'],error=str(e))
    finally:
        result['elapsed_wall_s']=round(time.monotonic()-start,3);write(out/'result.json',result)
        write(out/'trace.json',dict(schema=1,simulation_only=True,events=events,samples=trace))
        if c:
            if gui:
                end=time.monotonic()+hold
                while time.monotonic()<end and not stop.exists():time.sleep(.1)
            c.disconnect()
        if shadow:shadow.disconnect()
    return result

def main():
    a=argparse.ArgumentParser();a.add_argument('--output',required=True,type=Path);a.add_argument('--robots',type=int,choices=(2,3,4),default=4)
    a.add_argument('--cycles',type=int,choices=range(1,9),default=2);a.add_argument('--gui',action='store_true')
    a.add_argument('--scenario',choices=('inspection','conveyor','fault'),default='inspection');a.add_argument('--hold',type=int,default=5)
    x=a.parse_args();return int(not run(x.output,x.robots,x.cycles,x.gui,x.hold,x.scenario)['success'])
if __name__=='__main__':raise SystemExit(main())
