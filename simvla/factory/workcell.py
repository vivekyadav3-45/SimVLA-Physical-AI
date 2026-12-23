"""Physics-backed factory cell; separate from SimVLA 5.0."""
from __future__ import annotations
import math
import time
import numpy as np
import pybullet as p
from simvla.industrial.workcell import Workcell, IndustrialController, TRAYS, TRAY_INNER
from simvla.industrial.core import COLORS, NOMINAL_HEIGHT, DEFECT_HEIGHT, part_mesh
from simvla.manipulation.controller import ManipulationError
from .core import track_velocity,select_bin_target
from .vision import inspect_many,observed_position
from .placement import SLOTS, TRAY_FLOOR, TRAY_RELEASE_BOTTOM, release_target, fits_xy, settled, grasp_constraint_frames, motion_stable, floor_support_contacts

FIXTURE=(.43,.26)
FIXTURE_Z=.008
PICK_Y=-.035
SOURCE_Z=.008

class FactoryCell(Workcell):
    def __init__(self,config,seed,mode,speed):
        self.mode=mode;self.speed=speed;self.torque_samples=[]
        self.active_station="HOME";self.pending=[];self.cancel_path=None
        super().__init__(config,seed)
    def reset(self,**kw):
        super().reset(**kw)
        self.torque_samples=[]
        self.pending=[]
        self.active_station="READY"
        # Simulated receiving surfaces dissipate rolling energy rather than
        # letting round components roll indefinitely in an idealized tray.
        for dest in TRAYS:
            self.client.changeDynamics(self.bodies[dest+"_container"],-1,
                                       lateralFriction=.9,rollingFriction=.025,
                                       spinningFriction=.02,restitution=0.)
        if self.mode=="bin":
            self._source_tray()
        if self.mode=="cnc":
            self._plate("cnc_fixture_container",FIXTURE, (.055,.055),FIXTURE_Z,[.52,.54,.57,1])
            self.client.changeDynamics(self.bodies["cnc_fixture_container"],-1,lateralFriction=.9,
                                       rollingFriction=.025,spinningFriction=.02,restitution=0.)
            if self.config.gui:self.client.addUserDebugText("CNC FIXTURE (SIM)",[FIXTURE[0],FIXTURE[1],.11],[.9,.7,.25],1.15)
        if self.config.gui:
            # Hide costly camera preview panels; capture() still obtains RGB-D data.
            for flag in ("COV_ENABLE_RGB_BUFFER_PREVIEW","COV_ENABLE_DEPTH_BUFFER_PREVIEW","COV_ENABLE_SEGMENTATION_MARK_PREVIEW"):
                value=getattr(p,flag,None)
                if value is not None:self.client.configureDebugVisualizer(value,0)
            self.client.removeAllUserDebugItems()
            for text,xy,col in (("ACCEPT",TRAYS["accept"],[.2,.9,.3]),("REJECT",TRAYS["reject"],[1,.2,.2]),
                                ("RANDOM BIN" if self.mode=="bin" else "TRACKED FEED",(.43,-.15),[.9,.9,.9])):
                self.client.addUserDebugText(text,[xy[0],xy[1],.12],col,1.2)
            if self.mode=="cnc":self.client.addUserDebugText("CNC FIXTURE (SIM)",[FIXTURE[0],FIXTURE[1],.11],[.9,.7,.25],1.15)
    def _plate(self,name,xy,extent,thickness,color):
        c=self.client;half=[*extent,thickness/2]
        col=c.createCollisionShape(p.GEOM_BOX,halfExtents=half)
        vis=c.createVisualShape(p.GEOM_BOX,halfExtents=half,rgbaColor=color)
        self.bodies[name]=c.createMultiBody(0,col,vis,basePosition=[*xy,thickness/2])
    def _source_tray(self):
        # Wide, low walls; parts are deliberately separated, not piled.
        c=self.client;x,y=.43,0.
        ext=[[.115,.145,.004],[.115,.003,.008],[.115,.003,.008],[.003,.145,.008],[.003,.145,.008]]
        pos=[[0,0,.004],[0,.145,.016],[0,-.145,.016],[.115,0,.016],[-.115,0,.016]]
        col=c.createCollisionShapeArray(shapeTypes=[p.GEOM_BOX]*5,halfExtents=ext,collisionFramePositions=pos)
        vis=c.createVisualShapeArray(shapeTypes=[p.GEOM_BOX]*5,halfExtents=ext,visualFramePositions=pos,rgbaColors=[[.43,.45,.48,1]]*5)
        self.bodies["source_container"]=c.createMultiBody(0,col,vis,basePosition=[x,y,0])
    def step(self,n=1):
        if self.cancel_path is not None and (n>1 or self.steps%12==0) and self.cancel_path.exists():
            raise RuntimeError("Operator stop requested.")
        super().step(n)
        # Simulated applied joint motor torques, not temperature or real wear.
        if self.arm is not None and self.steps%24<n and "robot" in self.bodies:
            try:
                forces=[float(self.client.getJointState(self.arm.body_id,j)[3]) for j in self.arm.arm_joints]
                if forces and all(math.isfinite(f) for f in forces):
                    self.torque_samples.append(sum(f*f for f in forces)/len(forces))
            except Exception:raise RuntimeError("Joint telemetry unavailable.")
    def spawn_at(self,part,x,y,z=0.):
        c=self.client;h=DEFECT_HEIGHT if part.defect else NOMINAL_HEIGHT;rgba=COLORS[part.kind]
        if part.kind=="connector":
            col=c.createCollisionShape(p.GEOM_BOX,halfExtents=[.022,.015,h/2])
            vis=c.createVisualShape(p.GEOM_BOX,halfExtents=[.022,.015,h/2],rgbaColor=rgba)
        else:
            radius={"bolt":.014,"nut":.019,"gear":.024}[part.kind]
            col=c.createCollisionShape(p.GEOM_CYLINDER,radius=radius,height=h)
            vertices,indices=part_mesh(part.kind,h)
            vis=c.createVisualShape(p.GEOM_MESH,vertices=vertices,indices=indices,rgbaColor=rgba)
        orn=c.getQuaternionFromEuler([0,0,self.rng.uniform(-math.pi,math.pi)])
        body=c.createMultiBody(.045,col,vis,basePosition=[x,y,z+h/2+.002],baseOrientation=orn)
        c.changeDynamics(body,-1,lateralFriction=.85,spinningFriction=.009)
        self.bodies[part.name]=body
        self.step(60)
    def bin_batch(self,parts):
        cells=[(.38,-.075),(.48,-.075),(.38,.075),(.48,.075)]
        self.rng.shuffle(cells)
        for part,(x,y) in zip(parts,cells):
            self.spawn_at(part,x+self.rng.uniform(-.009,.009),y+self.rng.uniform(-.009,.009),SOURCE_Z)
    def feed(self,parts,on_track):
        """Translate a queue of up to two parts together; optical pickup gate.
        A velocity-driven feed abstraction, not contact-model conveyor or moving grasp."""
        c=self.client
        self.feeding=True;self.active_station="BELT_RUNNING"
        tracks={n:[] for n in parts};max_steps=1600
        def snapshot():
            frame=self.capture(view="primary")
            positions={n:observed_position(frame,self.bodies[n]) for n in parts}
            if any(v is None for v in positions.values()):
                side=self.capture(view="positive_y")
                for name in parts:
                    if positions[name] is None:positions[name]=observed_position(side,self.bodies[name])
            t=self.steps*self.config.time_step
            for name,xyz in positions.items():
                if xyz is not None:tracks[name].append({"t":t,"xyz":xyz})
            return positions
        # Velocity indexing over a static table. Remove opposing sliding
        # friction only during commanded feed, then restore before pickup.
        index_friction={}
        try:
            if self.mode=="conveyor":
                for n in parts:
                    uid=self.bodies[n]
                    index_friction[uid]=c.getDynamicsInfo(uid,-1)[1]
                    c.changeDynamics(uid,-1,lateralFriction=0.)
            leader=None
            for i in range(max_steps//24):
                positions=snapshot()
                visible={n:v for n,v in positions.items() if v is not None}
                if not visible and i>=10:raise RuntimeError("Conveyor tracking lost.")
                if visible:
                    candidate=max(visible,key=lambda n:visible[n][1])
                    if visible[candidate][1]>=PICK_Y:
                        if len(tracks[candidate])<3:raise RuntimeError("Pickup gate reached without three optical observations.")
                        velocity=track_velocity(tracks[candidate])
                        if velocity is None or not .01<=velocity<=.22:raise RuntimeError("Implausible optical belt velocity.")
                        leader=candidate;break
                # Ground truth only used as a bounding watchdog, never as pickup pose.
                for _ in range(24):
                    for name in parts:
                        xyz,_=c.getBasePositionAndOrientation(self.bodies[name])
                        if not (.34<=xyz[0]<=.52 and -.27<=xyz[1]<=.019 and .006<xyz[2]<.11):
                            raise RuntimeError("Feeder watchdog: part left controlled lane or pickup gate missed.")
                        c.resetBaseVelocity(self.bodies[name],linearVelocity=[0,self.speed,0],angularVelocity=[0,0,0])
                    self.step(1)
                    for a,b in zip(parts,parts[1:]):
                        if c.getContactPoints(bodyA=self.bodies[a],bodyB=self.bodies[b]):
                            self.contact_events+=1;raise RuntimeError("Feeder parts collided.")
                if i%5==0:on_track(tracks)
            if leader is None:raise RuntimeError("Optical gate timeout.")
        finally:
            for n in parts:c.resetBaseVelocity(self.bodies[n],linearVelocity=[0,0,0],angularVelocity=[0,0,0])
            for uid,mu in index_friction.items():
                c.changeDynamics(uid,-1,lateralFriction=mu)
            self.feeding=False;self.active_station="BELT_STOPPED"
        self.step(48)
        on_track(tracks)
        if self.mode=="conveyor":
            # Simulation pose interlock only. Quality still comes from vision.
            q=c.getBasePositionAndOrientation(self.bodies[leader])[1]
            up=c.getMatrixFromQuaternion(q)[8]
            if not up>=math.cos(math.radians(8)):
                raise RuntimeError(f"Part tilted before inspection: {leader}, up={up:.4f}")
        return leader,tracks
    def placement_diagnostics(self,name):
        body=self.bodies[name];c=self.client
        xyz,_=c.getBasePositionAndOrientation(body)
        low,high=c.getAABB(body);linear,angular=c.getBaseVelocity(body)
        contacts={dest:c.getContactPoints(bodyA=body,bodyB=self.bodies[dest+"_container"]) for dest in TRAYS}
        return {"xyz_m":list(map(float,xyz)),"aabb_min_m":list(map(float,low)),"aabb_max_m":list(map(float,high)),
                "linear_m_s":list(map(float,linear)),"angular_rad_s":list(map(float,angular)),
                "tray_contacts":{dest:len(points) for dest,points in contacts.items()},
                "floor_contacts":{dest:floor_support_contacts(points,TRAY_FLOOR) for dest,points in contacts.items()}}
    def actual_bin(self,name):
        d=self.placement_diagnostics(name)
        for dest,xy in TRAYS.items():
            if settled(d["aabb_min_m"],d["aabb_max_m"],d["linear_m_s"],d["angular_rad_s"],
                       xy,TRAY_INNER,TRAY_FLOOR,d["floor_contacts"][dest]):
                return dest
        return None
    def wait_placement(self,name,check,steps=1440):
        # Three consecutive stationary observations, bounded simulation time.
        stable=0
        for _ in range(steps//24):
            self.step(24)
            stable=stable+1 if check() else 0
            if stable>=3:return True
        return False
    def at_fixture(self,name):
        body=self.bodies[name];c=self.client
        low,high=c.getAABB(body);linear,angular=c.getBaseVelocity(body)
        contact=c.getContactPoints(bodyA=body,bodyB=self.bodies["cnc_fixture_container"])
        return settled(low,high,linear,angular,FIXTURE,.054,FIXTURE_Z,floor_support_contacts(contact,FIXTURE_Z))
    def twin(self,part_names,state,extra=None):
        # Actual measured simulator coordinates for telemetry, never used to infer classes.
        parts={}
        for n in part_names:
            if n in self.bodies:
                pos,quat=self.client.getBasePositionAndOrientation(self.bodies[n])
                parts[n]={"xyz":[float(v) for v in pos],"orientation_xyzw":[float(v) for v in quat],"bin":self.actual_bin(n)}
        return {"state":state,"mode":self.mode,"station":self.active_station,"simulation_only":True,
                "sim_time_s":self.steps*self.config.time_step,"parts":parts,"timestamp_unix":time.time(),
                "robot_joints_rad":[float(v) for v in self.arm.get_joint_positions()],
                "end_effector_xyz":[float(v) for v in self.arm.ee_pose()[0]],"extra":extra or {}}

class FactoryController(IndustrialController):
    def _attach_after_contact(self,body_id):
        """Preserve actual relative pose: parent-local object pose, child identity."""
        if self._active_constraint is not None or self.held_body is not None:
            raise ManipulationError("Grasp constraint already active.")
        if not self._finger_contact(body_id):return False
        c=self.client
        # Bullet constraint link frames are relative to the parent link inertial frame.
        link=c.getLinkState(self.arm.body_id,self.arm.ee_link,computeForwardKinematics=True)
        parent_pos,parent_orn=link[0],link[1]
        obj_pos,obj_orn=c.getBasePositionAndOrientation(body_id)
        frames=grasp_constraint_frames(c,parent_pos,parent_orn,obj_pos,obj_orn)
        self._active_constraint=c.createConstraint(
            parentBodyUniqueId=self.arm.body_id,parentLinkIndex=self.arm.ee_link,
            childBodyUniqueId=body_id,childLinkIndex=-1,jointType=c.JOINT_FIXED,jointAxis=[0,0,0],
            **frames)
        self._held_body=body_id
        return True
    def _move(self,xyz,orn,allowed):
        r=self.move_to(xyz,orientation=orn,allowed_contact_body=allowed)
        if not r.success:raise ManipulationError(r.message)
    def _pick(self,name,obs):
        env=self.env;c=self.client;body=env.bodies[name]
        if self.held_body is not None or env.feeding:raise ManipulationError("Grasp interlock.")
        grasp=np.array(obs["xyz"],dtype=float)+np.array([0,0,.002])
        orn=self._orientation
        if obs["kind"]=="connector" and abs(obs["yaw_rad"])>.12:
            _,orn=c.multiplyTransforms([0,0,0],c.getQuaternionFromEuler([0,0,obs["yaw_rad"]]),[0,0,0],self._orientation)
        self.arm.open_gripper()
        if not self.arm.wait_for_gripper():raise ManipulationError("Gripper failed to open.")
        self._move(grasp+[0,0,.14],orn,body)
        self._move(grasp,orn,body)
        self.arm.close_gripper();self.arm.wait_for_gripper(max_steps=600);env.step(48)
        if not self._attach_after_contact(body):
            self.arm.open_gripper();self.arm.wait_for_gripper()
            raise ManipulationError("Grasp contact not confirmed.")
        self._move(grasp+[0,0,.19],orn,body)
        return body,orn
    def _place(self,name,body,orn,target_xy,container_xy,half,bottom,check):
        env=self.env;c=self.client
        # Holding feedback in simulation only, never used to choose the part or grasp pose.
        # Keep the object high while moving horizontally toward the destination.
        ee=self.arm.ee_pose()[0];low,high=c.getAABB(body)
        above=release_target(ee,low,high,target_xy,.20)
        self._move(above,orn,body)
        ee=self.arm.ee_pose()[0];low,high=c.getAABB(body)
        target=release_target(ee,low,high,target_xy,bottom)
        self._move(target,orn,body)
        # Stabilize the held part before release. While the fingers open the
        # contact-confirmed simulation constraint still carries the part.
        c.changeDynamics(body,-1,rollingFriction=.035,spinningFriction=.02,
                         restitution=0.,linearDamping=.12,angularDamping=.35)
        def ready_to_release():
            low,high=c.getAABB(body)
            linear,angular=c.getBaseVelocity(body)
            return (fits_xy(low,high,container_xy,half,margin=.004)
                    and bottom-.018<=low[2]<=bottom+.025
                    and motion_stable(linear,angular))
        if not env.wait_placement(name,ready_to_release,steps=480):
            raise ManipulationError(f"Pre-release stability/footprint check failed: {env.placement_diagnostics(name)}")
        self.arm.open_gripper()
        if not self.arm.wait_for_gripper():
            raise ManipulationError("Gripper failed to open at destination.")
        if not env.wait_placement(name,ready_to_release,steps=480):
            raise ManipulationError(f"Held part moved during gripper opening: {env.placement_diagnostics(name)}")
        if env.mode=="conveyor" and self._finger_contact(body):
            for _ in range(60):
                env.step(1)
                if not self._finger_contact(body): break
            if not ready_to_release():
                raise ManipulationError("Part unstable during finger clearance check.")
        # SIMVLA81_RELEASE_RECOVERY
        # In conveyor mode, a stable held part may still touch an open finger.
        # Allow natural release, then verify separation after vertical retreat.
        if self._finger_contact(body) and env.mode != "conveyor":
            raise ManipulationError(f"Gripper remains in contact at release: {name}, {env.placement_diagnostics(name)}")
        if not ready_to_release():
            raise ManipulationError("Part unstable before release.")
        collision=self._scene_collision(body)
        if collision is not None:
            raise ManipulationError(f"Collision before release: {collision}")
        if self._active_constraint is None or self.held_body!=body:
            raise ManipulationError("Grasp constraint missing at release.")
        c.removeConstraint(self._active_constraint)
        self._active_constraint=None
        self._held_body=None
        # Only natural gravity/contact integration, never reset pose or velocity.
        env.step(48)
        # Move vertically upward from the measured pose, not the nominal waypoint.
        ee=list(self.arm.ee_pose()[0]);ee[2]=max(.24,ee[2]+.12)
        self._move(ee,orn,body)
        if env.mode == "conveyor":
            if self._finger_contact(body):
                raise ManipulationError(f"Gripper remains in contact after retreat: {name}")
            collision=self._scene_collision(None)
            if collision is not None:
                raise ManipulationError(f"Collision after release: {collision}")
        if not env.wait_placement(name,check):
            raise ManipulationError(f"Independent settled placement verification failed: {env.placement_diagnostics(name)}")
    def transfer(self,name,obs,dest,slot):
        if dest not in TRAYS or not 0<=slot<len(SLOTS):
            raise ManipulationError("Invalid tray or slot.")
        xy=TRAYS[dest];dx,dy=SLOTS[slot]
        body,orn=self._pick(name,obs)
        self._place(name,body,orn,(xy[0]+dx,xy[1]+dy),xy,TRAY_INNER,TRAY_RELEASE_BOTTOM,
                    lambda:self.env.actual_bin(name)==dest)
    def load_fixture(self,name,obs):
        env=self.env
        if any(key!=name and key.endswith("_cube") and env.at_fixture(key) for key in env.bodies):
            raise ManipulationError("CNC fixture occupied.")
        body,orn=self._pick(name,obs)
        self._place(name,body,orn,FIXTURE,FIXTURE,.054,FIXTURE_Z+.040,lambda:env.at_fixture(name))
    def machine_cycle(self,name):
        env=self.env
        # No cutting or simulated machining geometry; process-state dwell only.
        if not env.at_fixture(name) or self.held_body is not None or env.feeding:
            raise ManipulationError("Machine-cycle interlock.")
        if float(self.arm.ee_pose()[0][2])<.18:raise ManipulationError("Robot has not cleared the fixture.")
        env.active_station="CNC_SIM_CYCLE"
        if env.config.gui:
            label=env.client.addUserDebugText("SIMULATED CYCLE",[FIXTURE[0],FIXTURE[1],.20],[.9,.8,.15],1.4)
        env.step(240)
        if env.config.gui:env.client.removeUserDebugItem(label)
        if not env.at_fixture(name):raise ManipulationError("Fixture no longer occupied at cycle end.")
        env.active_station="CNC_CYCLE_COMPLETE"
