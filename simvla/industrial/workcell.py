"""Separate PyBullet environment; base SimVLA 4.0 files are untouched."""
from __future__ import annotations
import math
import random
import time
import numpy as np
import pybullet as p
from simvla.config import SimConfig
from simvla.sim.environment import SimulationEnvironment
from simvla.robot import RobotArm
from simvla.manipulation.controller import ManipulationController, ManipulationError
from simvla.perception.vision import ColorObjectDetector
from .core import COLORS, NOMINAL_HEIGHT, DEFECT_HEIGHT, part_mesh

FEED_X = .43
FEED_START = -.19
FEED_TARGET = -.035
TRAYS = {"accept":(.69,.25), "reject":(.69,-.25)}
TRAY_INNER = .107
SLOT_OFFSETS = [(x,y) for x in (-.064,0,.064) for y in (-.064,0,.064)]

class Workcell(SimulationEnvironment):
    CAMERA_EYE=(.48,0,.84)
    CAMERA_TARGET=(.48,0,0)
    CAMERA_ALTERNATES={"positive_y":(.48,.37,.84),"negative_y":(.48,-.37,.84),
                       "front":(.86,0,.86)}
    def __init__(self, config, seed=42):
        super().__init__(config)
        self.rng=random.Random(seed)
        self.contact_events=0
        self.steps=0
        self.motion_routes=[]
        self.feeding=False
    def reset(self, **kwargs):
        c=self.client
        c.resetSimulation()
        c.setGravity(0,0,-9.81)
        c.setTimeStep(self.config.time_step)
        self.bodies={}
        self.steps=0
        self.feeding=False
        self.motion_routes=[]
        self.contact_events=0
        self._build_floor_and_table()
        # Visual conveyor on top of the supporting table. Feed is an explicit
        # velocity-controlled indexing abstraction, not dynamic belt contact.
        v=c.createVisualShape(p.GEOM_BOX,halfExtents=[.068,.23,.0004],rgbaColor=[.15,.19,.22,1])
        self.bodies["conveyor_visual"]=c.createMultiBody(0,-1,v,basePosition=[FEED_X,0,.0005])
        for y in np.linspace(-.22,.22,12):
            v=c.createVisualShape(p.GEOM_BOX,halfExtents=[.066,.001,.0004],rgbaColor=[.31,.35,.38,1])
            c.createMultiBody(0,-1,v,basePosition=[FEED_X,float(y),.001])
        for name,(x,y) in TRAYS.items():
            self.bodies[name+"_container"]=self._tray(name,x,y)
        self.arm=RobotArm(c,self.step,base_position=(0,0,0))
        self.bodies["robot"]=self.arm.body_id
        self.step(self.config.settle_steps)
        if self.config.gui:
            c.resetDebugVisualizerCamera(1.2,50,-38,[.48,0,.05])
            c.addUserDebugText("ACCEPT",[.69,.25,.13],[.2,.9,.3],1.25)
            c.addUserDebugText("REJECT",[.69,-.25,.13],[.95,.2,.2],1.25)
            c.addUserDebugText("INDEXED FEED",[.43,-.29,.10],[.9,.9,.9],1.1)
    def _tray(self,name,x,y):
        c=self.client
        t=.004; i=TRAY_INNER; h=.022
        ext=[[i+t,i+t,t],[i+t,t,h],[i+t,t,h],[t,i,h],[t,i,h]]
        pos=[[0,0,t],[0,i+t,2*t+h],[0,-i-t,2*t+h],[i+t,0,2*t+h],[-i-t,0,2*t+h]]
        color=[.13,.49,.22,1] if name=="accept" else [.62,.13,.15,1]
        col=c.createCollisionShapeArray(shapeTypes=[p.GEOM_BOX]*5,halfExtents=ext,collisionFramePositions=pos)
        vis=c.createVisualShapeArray(shapeTypes=[p.GEOM_BOX]*5,halfExtents=ext,visualFramePositions=pos,rgbaColors=[color]*5)
        return c.createMultiBody(0,col,vis,basePosition=[x,y,0])
    def step(self,n=1):
        super().step(n)
        self.steps+=n
        if self.config.gui and n>1:
            time.sleep(min(n*self.config.time_step,.12))
    def spawn(self,part):
        c=self.client
        h=DEFECT_HEIGHT if part.defect else NOMINAL_HEIGHT
        rgba=COLORS[part.kind]
        # Simple manufacturable proxy geometry, not CAD-exact gears/threads.
        if part.kind=="connector":
            col=c.createCollisionShape(p.GEOM_BOX,halfExtents=[.022,.015,h/2])
            vis=c.createVisualShape(p.GEOM_BOX,halfExtents=[.022,.015,h/2],rgbaColor=rgba)
        else:
            radius={"bolt":.014,"nut":.019,"gear":.024}[part.kind]
            col=c.createCollisionShape(p.GEOM_CYLINDER,radius=radius,height=h)
            vertices,indices=part_mesh(part.kind,h)
            vis=c.createVisualShape(p.GEOM_MESH,vertices=vertices,indices=indices,rgbaColor=rgba)
        x=FEED_X+self.rng.uniform(-.006,.006)
        orn=c.getQuaternionFromEuler([0,0,self.rng.uniform(-math.pi,math.pi)])
        body=c.createMultiBody(.045,col,vis,basePosition=[x,FEED_START,h/2+.002],baseOrientation=orn)
        c.changeDynamics(body,-1,lateralFriction=.85,spinningFriction=.009)
        self.bodies[part.name]=body
        self.step(60)
        return body
    def index(self,name):
        c=self.client; body=self.bodies[name]
        self.feeding=True
        try:
            # Bounded indexing by simulated drive velocity; no object pose reset.
            for _ in range(1200):
                pos,_=c.getBasePositionAndOrientation(body)
                if not (.35 < pos[0] < .51 and -.25 < pos[1] < .04 and .005 < pos[2] < .1):
                    raise RuntimeError("Part left indexed feeder bounds.")
                if pos[1]>=FEED_TARGET:
                    break
                c.resetBaseVelocity(body,linearVelocity=[0,.10,0],angularVelocity=[0,0,0])
                self.step(1)
            else:
                raise RuntimeError("Indexed feeder timed out.")
        finally:
            c.resetBaseVelocity(body,linearVelocity=[0,0,0],angularVelocity=[0,0,0])
            self.feeding=False
        self.step(48)
    def inspect(self,name,model=None):
        """RGB class baseline or optional YOLO; simulator mask assists depth.
        World position of the target is NOT used for grasp localisation.
        """
        body=self.bodies[name]
        for view in ("primary","positive_y","negative_y","front"):
            frame=self.capture(view=view)
            mask=(frame.segmentation>=0)&((frame.segmentation & ((1<<24)-1))==body)
            ys,xs=np.where(mask)
            if len(xs)<35:
                continue
            # Baseline derives class from RGB hue, never body's true class.
            pix=frame.rgb[mask].astype(float)
            mean=np.median(pix,axis=0); norm=max(float(np.linalg.norm(mean)),1.)
            if model is None:
                def distance(k):
                    rgb=np.array(COLORS[k][:3])
                    return np.linalg.norm(mean/norm-rgb/np.linalg.norm(rgb))
                kind=min(COLORS,key=distance)
                if distance(kind)>.37:
                    continue
                confidence=None
            else:
                pred=model.predict(frame.rgb[:,:,::-1].copy(),verbose=False,conf=.45)[0]
                # Require the detected image box to overlap observed target mask.
                matches=[]
                for box in pred.boxes:
                    x1,y1,x2,y2=map(int,box.xyxy[0].tolist())
                    x1,y1=max(0,x1),max(0,y1)
                    x2,y2=min(frame.width,x2),min(frame.height,y2)
                    if x2<=x1 or y2<=y1: continue
                    overlap=int(mask[y1:y2,x1:x2].sum())/len(xs)
                    label=str(pred.names[int(box.cls[0])])
                    if overlap>=.60 and label in COLORS:
                        matches.append((overlap,float(box.conf[0]),label))
                if not matches: continue
                _,confidence,kind=max(matches)
            stride=max(1,len(xs)//350)
            points=np.array([ColorObjectDetector._unproject(int(x),int(y),float(frame.depth_buffer[y,x]),frame)
                     for y,x in zip(ys[::stride],xs[::stride]) if 0<=frame.depth_buffer[y,x]<.99999])
            if len(points)<10 or not np.all(np.isfinite(points)):
                continue
            z=float(np.percentile(points[:,2],90))
            top=points[points[:,2]>=z-.003]
            if len(top)<6: continue
            center=np.median(top,axis=0)
            # PCA orientation (rectangular connector only); cylinders are symmetric.
            yaw=0.
            if kind=="connector":
                _,vec=np.linalg.eigh(np.cov(top[:,:2].T))
                yaw=float(math.atan2(vec[1,-1],vec[0,-1]))
                yaw=(yaw+math.pi/2)%math.pi-math.pi/2
            return {"kind":kind,"height_m":z,"xyz":[float(center[0]),float(center[1]),z/2],
                    "yaw_rad":yaw,"view":view,"visible_pixels":int(len(xs)),"confidence":confidence},frame,mask
        raise RuntimeError("No reliable camera detection; no grasp attempted.")
    def actual_bin(self,name):
        body=self.bodies[name]
        low,high=self.client.getAABB(body)
        vel,_=self.client.getBaseVelocity(body)
        if np.linalg.norm(vel)>.05: return None
        for dest,(x,y) in TRAYS.items():
            if (x-TRAY_INNER<=low[0]<=high[0]<=x+TRAY_INNER and
                y-TRAY_INNER<=low[1]<=high[1]<=y+TRAY_INNER and
                low[2]>=-.004 and high[2]<=.12):
                return dest
        return None

class IndustrialController(ManipulationController):
    """Reuse validated joint controller and contact-confirmed grasp."""
    def _scene_collision(self,allowed_body=None):
        result=super()._scene_collision(allowed_body)
        if result is not None:
            self.env.contact_events+=1
            return result
        if self.held_body is not None:
            for name,body in self.env.bodies.items():
                if name.endswith("_cube") and body!=self.held_body:
                    if self.client.getContactPoints(bodyA=self.held_body,bodyB=body):
                        self.env.contact_events+=1
                        return "carried part touched another part"
        return None
    def transfer(self,name,obs,dest,slot):
        c=self.client; body=self.env.bodies[name]
        if self.held_body is not None or self.env.feeding:
            raise ManipulationError("Interlock: gripper occupied or feeder moving.")
        xyz=np.array(obs["xyz"],dtype=float)
        grasp=xyz+np.array([0,0,.002])
        orn=self._orientation
        if obs["kind"]=="connector" and abs(obs["yaw_rad"])>.12:
            _,orn=c.multiplyTransforms([0,0,0],c.getQuaternionFromEuler([0,0,obs["yaw_rad"]]),[0,0,0],self._orientation)
        def move(pos,allowed=None,orientation=None):
            result=self.move_to(pos,orientation=orientation,allowed_contact_body=allowed)
            if not result.success: raise ManipulationError(result.message)
        self.arm.open_gripper()
        if not self.arm.wait_for_gripper(): raise ManipulationError("Gripper did not open.")
        move(grasp+[0,0,.14],body,orn)
        move(grasp,body,orn)
        self.arm.close_gripper(); self.arm.wait_for_gripper(max_steps=600); self.env.step(48)
        if not self._attach_after_contact(body):
            self.arm.open_gripper(); self.arm.wait_for_gripper()
            raise ManipulationError("Grasp contact not confirmed.")
        x,y=TRAYS[dest]; dx,dy=SLOT_OFFSETS[slot]
        move(grasp+[0,0,.19],body,orn)
        move([x+dx,y+dy,.24],body,orn)
        move([x+dx,y+dy,.115],self.env.bodies[dest+"_container"],orn)
        self.release()
        self.env.step(120)
        move([x+dx,y+dy,.24],self.env.bodies[dest+"_container"],orn)
        self.env.step(120)
        if self.env.actual_bin(name)!=dest:
            raise ManipulationError("Independent settled placement verification failed.")
