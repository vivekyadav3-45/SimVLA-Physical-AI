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
        for name,v in seen.items():
            measurements[name]=[v['kind'],float(v['height_m']),v['quality']]
        original(path/(cell+'.vision'),measurements)
        return seen,errors
    vision.inspect_many=observe
    class Live(base):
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
            return super().feed(parts,on_track)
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

def main():
    from simvla.factory import runner
    runner._original_cell=runner.run_cell
    runner.run_cell=run_cell
    return runner.cli()
