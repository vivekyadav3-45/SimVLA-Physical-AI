"""Process-local instrumentation for 6.2. No changes to simulator sources."""
import time, os, json, math, base64
from pathlib import Path

def run_cell(*args):
    from simvla.factory import runner, workcell
    from PIL import Image, ImageDraw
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
        tick=0
        def step(self,n=1):
            if getattr(self,'cancel_path',None) is not None:
                while (path/'pause').exists() and not stop.exists():
                    time.sleep(.06)
                if stop.exists(): raise RuntimeError('Operator stop requested.')
            super().step(n)
            if getattr(self,'arm',None) is None or not hasattr(self,'bodies') or 'robot' not in self.bodies:return
            now=time.monotonic()
            if now-self.last<.14:return
            self.last=now
            try:
                cfg=json.loads((path/'view.json').read_text())
                self.render(cfg)
            except Exception as exc:
                (path/(cell+'.warning')).write_text(str(exc),encoding='utf8')
        def render(self,cfg):
            c=self.client
            w,h=576,324
            camera=cfg['camera']
            yaw,pitch,distance={'Orbit':(48,-32,1.25),'Top':(0,-89,1.12),'Side':(90,-15,1.35)}.get(camera,(0,-89,1.12))
            v=c.computeViewMatrixFromYawPitchRoll([.39,0,.16],distance,yaw,pitch,0,2)
            proj=c.computeProjectionMatrixFOV(51,w/h,.02,4.)
            import pybullet as p
            _,_,rgb,depth,mask=c.getCameraImage(w,h,viewMatrix=v,projectionMatrix=proj,renderer=p.ER_TINY_RENDERER)
            if camera=='Depth':
                z=np.array(depth).reshape(h,w)
                a=np.clip((1-.08/(4-3.98*z)/2)*255,0,255).astype('uint8')
                img=Image.fromarray(np.stack([a//3,a,np.minimum(255,a.astype(int)+32).astype('uint8')],axis=2))
            else:img=Image.fromarray(np.asarray(rgb,dtype='uint8').reshape(h,w,4)).convert('RGB')
            draw=ImageDraw.Draw(img)
            seg=np.array(mask).reshape(h,w)
            positions={}
            for part in parts:
                name=part.name
                if name not in self.bodies:continue
                uid=self.bodies[name]
                positions[name]=c.getBasePositionAndOrientation(uid)[0]
                y,x=np.where((seg>=0)&((seg&0xffffff)==uid))
                if len(x)>3 and cfg['boxes']:
                    l,t,r,b=map(int,(min(x),min(y),max(x),max(y)))
                    draw.rectangle((l-2,t-2,r+2,b+2),outline='#00ffcf')
                    draw.text((l-3,t-16),name.split('_')[1],fill='#00ffcf')
            buf=io.BytesIO()
            img.save(buf,'JPEG',quality=83)
            original(path/(cell+'.frame'),dict(ts=time.time(),seconds=self.steps*self.config.time_step,
                 joints=[round(math.degrees(float(j)),1) for j in self.arm.get_joint_positions()],
                 xyz=positions,image=base64.b64encode(buf.getvalue()).decode(),camera=camera))
            if cfg['pace']!='Fast':
                time.sleep(.045 if cfg['pace']=='Normal' else .10)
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
