"""Grid planning and simulated velocity-driven mobile transport, not hardware."""
import argparse,heapq,math,time,json,sys
from pathlib import Path
from native91_camera import write,read,png_rgb
W,H=12,8
START=(1,1);GOAL=(10,6);CELL=.50
DEFAULT={(5,y) for y in range(1,7) if y!=3}|{(8,4),(8,5),(8,6),(3,5)}
STATIONS={'dock':START,'assembly':GOAL,'inspection':(10,1),'storage':(1,6)}

def validate(blocked):
    cells=set()
    for c in blocked:
        if not isinstance(c,(tuple,list)) or len(c)!=2 or any(type(v) is not int for v in c):raise ValueError('Invalid grid coordinate')
        x,y=c
        if not 0<=x<W or not 0<=y<H or (x,y) in STATIONS.values():raise ValueError('Invalid obstacle (protected station or out of range)')
        cells.add((x,y))
    return cells

def astar(start,goal,blocked):
    blocked=set(blocked)
    if any(not(0<=x<W and 0<=y<H) for x,y in (start,goal)) or start in blocked or goal in blocked:raise ValueError('Invalid route endpoint')
    h=lambda c:abs(c[0]-goal[0])+abs(c[1]-goal[1])
    pq=[(h(start),0,start)];parents={start:None};cost={start:0}
    while pq:
        _,g,c=heapq.heappop(pq)
        if g!=cost[c]:continue
        if c==goal:
            route=[]
            while c is not None:route.append(c);c=parents[c]
            return route[::-1]
        for dx,dy in ((1,0),(0,1),(-1,0),(0,-1)):
            n=(c[0]+dx,c[1]+dy)
            if 0<=n[0]<W and 0<=n[1]<H and n not in blocked and g+1<cost.get(n,1e9):
                cost[n]=g+1;parents[n]=c;heapq.heappush(pq,(g+1+h(n),g+1,n))
    return None

def command(text):
    # Explicit finite grammar, not an LLM.
    import re
    m=re.fullmatch(r'(?:deliver|navigate)(?: cargo)? from (dock|assembly|inspection|storage) to (dock|assembly|inspection|storage)', ' '.join(text.lower().split()))
    if not m or m[1]==m[2]:raise ValueError('Use: deliver cargo from dock to assembly (distinct named stations)')
    return m[1],m[2]

def plan(start,goal,blocked,changed=False):
    route=astar(start,goal,blocked)
    if not route:raise ValueError('No feasible route')
    if changed and len(route)>4:
        # Inject a blockage ahead of the planned route, not under the robot.
        middle=next((p for p in route[2:-1] if p not in STATIONS.values() and astar(start,goal,set(blocked)|{p})),None)
        if middle is not None:return route,middle,astar(start,goal,set(blocked)|{middle})
    return route,None,route

def world(c):return ((c[0]-(W-1)/2)*CELL,(c[1]-(H-1)/2)*CELL)
def run(out,layout=None,request='deliver cargo from dock to assembly',gui=False,replan=False,preview=False):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);stop=out/'stop.request';client=None
    result=dict(state='FAILED',success=False,simulation_only=True,scope='known-map A* and velocity-driven simulated AMR; no SLAM, wheel model or physical pickup')
    events=[];samples=[];start_t=time.monotonic();obstacles=[];steps=0
    def emit(state,**kw):
        row=dict(state=state,wall_s=round(time.monotonic()-start_t,3),**kw);events.append(row)
        print(json.dumps(row),flush=True);write(out/'live.json',{'event':row})
    try:
        a,b=command(request);blocked=validate(layout if layout is not None else DEFAULT)
        initial,new_block,route=plan(STATIONS[a],STATIONS[b],blocked,replan)
        result.update(start=a,goal=b,initial_route=initial,route=route,new_obstacle=new_block,replans=int(new_block is not None),
                      scope='offline known-map route planning' if preview else result['scope'])
        if replan and new_block is None:raise RuntimeError('Layout has no safe alternate route for obstacle injection')
        write(out/'plan.json',dict(width=W,height=H,blocked=sorted(blocked),route=route,initial_route=initial,new_obstacle=new_block,stations=STATIONS))
        if preview:
            result.update(state='COMPLETE',success=True,route_steps=len(route)-1)
            return result
        if stop.exists():raise InterruptedError('Stopped')
        import pybullet as p, numpy as np
        from pybullet_utils.bullet_client import BulletClient
        client=BulletClient(connection_mode=p.GUI if gui else p.DIRECT);c=client
        c.setTimeStep(1/240);c.setGravity(0,0,-9.81);c.setPhysicsEngineParameter(numSolverIterations=80)
        def box(half,xyz,rgba,mass=0.,visual_only=False):
            col=-1 if visual_only else c.createCollisionShape(p.GEOM_BOX,halfExtents=half)
            vis=c.createVisualShape(p.GEOM_BOX,halfExtents=half,rgbaColor=rgba)
            return c.createMultiBody(mass,col,vis,basePosition=xyz)
        box([W*CELL/2+.18,H*CELL/2+.18,.05],[0,0,-.05],[.26,.30,.33,1])
        # Grid markings and station pads are decorative.
        for x in range(W+1):box([.006,H*CELL/2,.001],[(x-W/2)*CELL,0,.001],[.39,.43,.46,1],visual_only=True)
        for y in range(H+1):box([W*CELL/2,.006,.001],[0,(y-H/2)*CELL,.001],[.39,.43,.46,1],visual_only=True)
        for name,cell in STATIONS.items():
            x,y=world(cell);box([.20,.20,.002],[x,y,.003],[.17,.67,.52,1],visual_only=True)
            if gui:c.addUserDebugText(name.upper(),[x,y,.18],[.35,1,.75],1.2)
        def obstacle(cell,new=False):
            x,y=world(cell);obstacles.append(box([.20,.20,.20],[x,y,.20],[.95,.42,.16,1] if new else [.31,.38,.46,1]))
        for cell in blocked:obstacle(cell)
        # Boundary rails keep the known-map experiment bounded.
        for x in (-W*CELL/2-.08,W*CELL/2+.08):obstacles.append(box([.05,H*CELL/2+.10,.15],[x,0,.15],[.2,.24,.29,1]))
        for y in (-H*CELL/2-.08,H*CELL/2+.08):obstacles.append(box([W*CELL/2+.10,.05,.15],[0,y,.15],[.2,.24,.29,1]))
        sx,sy=world(STATIONS[a]);col=c.createCollisionShape(p.GEOM_CYLINDER,radius=.135,height=.13)
        vis=c.createVisualShape(p.GEOM_CYLINDER,radius=.135,length=.13,rgbaColor=[.20,.70,.92,1])
        body=c.createMultiBody(1.,col,vis,basePosition=[sx,sy,.066]);c.changeDynamics(body,-1,lateralFriction=.7,linearDamping=.3,angularDamping=.9)
        if gui:
            c.configureDebugVisualizer(p.COV_ENABLE_GUI,0);c.resetDebugVisualizerCamera(6.8,40,-65,[0,0,0])
        for _ in range(40):c.stepSimulation()
        if new_block:
            emit('ROUTE_PLANNED',waypoints=len(initial));obstacle(new_block,True);emit('REPLANNED',obstacle=new_block,waypoints=len(route))
        def camera(name):
            vm=c.computeViewMatrixFromYawPitchRoll([0,0,0],6.8,40,-65,0,2);pm=c.computeProjectionMatrixFOV(50,16/9,.08,15)
            w,h,rgba,_,_=c.getCameraImage(800,450,vm,pm,renderer=p.ER_TINY_RENDERER)
            data=np.asarray(rgba,dtype=np.uint8).reshape(h,w,4)[:,:,:3].copy()
            (out/(name+'.png')).write_bytes(png_rgb(w,h,data.tobytes()))
        def lidar(x,y):
            angles=[2*math.pi*i/36 for i in range(36)]
            rays=[([x+.15*math.cos(t),y+.15*math.sin(t),.10],[x+1.6*math.cos(t),y+1.6*math.sin(t),.10]) for t in angles]
            hits=c.rayTestBatch([r[0] for r in rays],[r[1] for r in rays])
            return [round(.15+1.45*float(h[2]),4) for h in hits]
        camera('000_start');result.update(obstacle_contacts=0,proximity_stops=0,route_steps=0)
        emit('MOVING',waypoints=len(route))
        for index,cell in enumerate(route[1:],1):
            gx,gy=world(cell)
            for _ in range(1400):
                if stop.exists():raise InterruptedError('Stopped')
                x,y,z=c.getBasePositionAndOrientation(body)[0];dx,dy=gx-x,gy-y;dist=math.hypot(dx,dy)
                if dist<.009:break
                if z<.045 or z>.12:raise RuntimeError('AMR left its expected vertical range')
                speed=min(.60,dist*8)
                c.resetBaseVelocity(body,linearVelocity=[speed*dx/dist,speed*dy/dist,0],angularVelocity=[0,0,0])
                c.stepSimulation();steps+=1
                if any(c.getContactPoints(body,o) for o in obstacles):result['obstacle_contacts']+=1;raise RuntimeError('AMR obstacle contact')
                if any(c.getClosestPoints(body,o,.025) for o in obstacles):result['proximity_stops']+=1;raise RuntimeError('AMR proximity stop')
                if steps%48==0:samples.append(dict(step=steps,sim_s=steps/240,xyz=[x,y,z],ranges_m=lidar(x,y)))
                if gui:time.sleep(1/720)
            else:raise RuntimeError('Waypoint timeout')
            c.resetBaseVelocity(body,linearVelocity=[0,0,0],angularVelocity=[0,0,0]);result['route_steps']=index
            camera(f'{index:03d}_waypoint');emit('WAYPOINT',index=index,cell=cell)
        final=c.getBasePositionAndOrientation(body)[0]
        if math.dist(final[:2],world(STATIONS[b]))>.025:raise RuntimeError('Final goal verification failed')
        result.update(state='COMPLETE',success=True,final_xyz=list(final),physics_steps=steps,path_distance_m=(len(route)-1)*CELL)
        emit('COMPLETE')
    except (Exception,KeyboardInterrupt) as e:
        result.update(state='STOPPED' if stop.exists() or isinstance(e,(InterruptedError,KeyboardInterrupt)) else 'FAILED',error=str(e));emit(result['state'],error=str(e))
    finally:
        result['wall_s']=round(time.monotonic()-start_t,3);write(out/'result.json',result);write(out/'navigation_trace.json',dict(events=events,samples=samples,simulation_only=True))
        if client:
            if gui:
                end=time.monotonic()+5
                while time.monotonic()<end and not stop.exists():time.sleep(.1)
            client.disconnect()
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--layout',type=Path)
    p.add_argument('--command',default='deliver cargo from dock to assembly');p.add_argument('--gui',action='store_true');p.add_argument('--replan',action='store_true');p.add_argument('--preview',action='store_true')
    a=p.parse_args();layout=read(a.layout) if a.layout else None
    if a.layout and (not isinstance(layout,dict) or 'blocked' not in layout):p.error('Invalid layout file')
    return int(not run(a.output,layout['blocked'] if layout else None,a.command,a.gui,a.replan,a.preview)['success'])
if __name__=='__main__':raise SystemExit(main())
