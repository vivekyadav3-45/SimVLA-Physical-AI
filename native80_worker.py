"""Process-local instrumentation for 6.2. No changes to simulator sources."""
import time, os, json, math, base64
from pathlib import Path

def run_cell(*args):
    from simvla.factory import runner, workcell

    import io, numpy as np
    base=workcell.FactoryCell
    cell,parts,order,weights,folder,history,gui,hold,stop=args
    path=Path(folder)
    original=runner.atomic_json
    def journal(file,data):
        original(file,data)
        if Path(file).stem==cell:
            with (path/(cell+'.events')).open('a',encoding='utf8') as f:
                print(json.dumps([time.time(),cell,data['state'],data.get('extra')]),file=f)
    from simvla.factory import vision
    inspect=vision.inspect_many
    measurements={}
    def observe(*a,**kw):
        seen,errors=inspect(*a,**kw)
        if errors and not kw.get('model'):
            print(cell,'Retrying inspection once at full resolution',flush=True)
            a[0].step(12)
            seen,errors=inspect(*a,**kw)
        for name,v in seen.items():
            measurements[name]=[v['kind'],float(v['height_m']),v['quality']]
        original(path/(cell+'.vision'),measurements)
        return seen,errors
    vision.inspect_many=observe
    from ops80 import choose,estimate
    controller=workcell.FactoryController
    class Planner(controller):
        def transfer(self,name,obs,dest,slot):
            boxes=[self.env.client.getAABB(self.env.bodies[q.name]) for q in parts
                   if q.name!=name and q.name in self.env.bodies]
            index=choose(workcell.SLOTS,workcell.TRAYS[dest],boxes,slot)
            print(cell,name,'slot',index,flush=True)
            return super().transfer(name,obs,dest,index)
    workcell.FactoryController=Planner
    class Live(base):
        def reset(self,**kw):
            result=super().reset(**kw)
            if self.config.gui:
                c=self.client
                c.configureDebugVisualizer(workcell.p.COV_ENABLE_GUI,0)
                c.resetDebugVisualizerCamera(1.28,48,-36,[.39,0,.19])
                for x in (.34,.52):
                    c.addUserDebugLine([x,-.24,.012],[x,.02,.012],[1,.68,.14],2)
                c.addUserDebugLine([.34,workcell.PICK_Y,.013],[.52,workcell.PICK_Y,.013],[.1,1,.9],3)
                c.addUserDebugText('CELL  /  '+cell[-1],[0,0,.8],[.05,.22,.36],1.4)
            return result
        def spawn_at(self,part,x,y,z=0.):
            if self.mode=='conveyor' and y==-.11 and self.speed>=.12:
                y=-.093
            return super().spawn_at(part,x,y,z)

        last=0
        period=.16
        def capture(self,*,view="primary"):
            # Smaller RGB-D tracking frames only. Retain full inspection resolution.
            if not self.feeding or self.mode!="conveyor" or getattr(self,'quality_mode',False):
                return super().capture(view=view)
            from dataclasses import replace
            from simvla.factory.vision import observed_position
            cfg=self.config
            try:
                self.config=replace(cfg,camera_width=384,camera_height=288)
                frame=super().capture(view=view)
            finally:
                self.config=cfg
            if any(observed_position(frame,self.bodies[n]) is None for n in self.track_names):
                return super().capture(view=view)
            return frame
        def feed(self,parts,on_track):
            self.track_names=list(parts)
            def track(samples):
                original(path/(cell+'.track'),{k:estimate(v,workcell.PICK_Y) for k,v in samples.items()})
                on_track(samples)
            return super().feed(parts,track)
        def step(self,n=1):
            if getattr(self,'cancel_path',None) is not None:
                while (path/'pause').exists() and not stop.exists():
                    time.sleep(.06)
                if stop.exists(): raise RuntimeError('Operator stop requested.')
            super().step(n)
            if getattr(self,'arm',None) is None or not hasattr(self,'bodies') or 'robot' not in self.bodies:return
            now=time.monotonic()
            if now-self.last<.12:return
            self.last=now
            try:
                raw=self.twin([part.name for part in parts],"Telemetry")
                original(path/(cell+'.frame'),raw)
            except Exception as exc:
                (path/(cell+'.warning')).write_text(str(exc),encoding="utf8")
    workcell.FactoryCell=Live
    runner.atomic_json=journal
    try:return runner._original_cell(*args) if hasattr(runner,'_original_cell') else runner.run_cell(*args)
    finally:
        vision.inspect_many=inspect
        runner.atomic_json=original
        workcell.FactoryCell=base
        workcell.FactoryController=controller

def main():
    from simvla.factory import runner
    runner._original_cell=runner.run_cell
    runner.run_cell=run_cell
    return runner.cli()
