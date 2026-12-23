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
            if now-self.last<self.period:return
            self.last=now
            try:
                cfg=json.loads((path/'view.json').read_text())
                self.quality_mode=cfg['pace']=='Smooth'
                self.period={'Fast':.16,'Smooth':.055,'Batch':1.5}[cfg['pace']]
                self.render(cfg)
                self.last=time.monotonic()
            except Exception as exc:
                (path/(cell+'.warning')).write_text(str(exc),encoding='utf8')
        def render(self,cfg):
            c=self.client
            w,h={'Fast':(432,270),'Smooth':(672,420),'Batch':(288,180)}[cfg['pace']]
            camera=cfg['camera']
            yaw,pitch,distance={'Orbit':(47,-30,1.46),'Top':(0,-89,1.12),'Side':(90,-15,1.52)}.get(camera,(0,-89,1.12))
            v=c.computeViewMatrixFromYawPitchRoll([.34,0,.31],distance,yaw,pitch,0,2)
            proj=c.computeProjectionMatrixFOV(51,w/h,.02,4.)
            import pybullet as p
            _,_,rgb,depth,mask=c.getCameraImage(w,h,viewMatrix=v,projectionMatrix=proj,renderer=p.ER_TINY_RENDERER)
            if camera=='Depth':
                z=np.array(depth).reshape(h,w)
                a=np.clip((1-.08/(4-3.98*z)/2)*255,0,255).astype('uint8')
                img=Image.fromarray(np.stack([a//3,a,np.minimum(255,a.astype(int)+32).astype('uint8')],axis=2))
            else:
                a=np.asarray(rgb,dtype='uint8').reshape(h,w,4)[:,:,:3].copy()
                ids=np.asarray(mask).reshape(h,w)
                bg=(ids<0)|((ids&0xffffff)==self.bodies.get('floor',-2))
                if not hasattr(self,'backdrops'):self.backdrops={}
                if w not in self.backdrops:
                    y,x=np.ogrid[:h,:w]
                    glow=np.maximum(0,1-((x/w-.48)**2+(y/h-.45)**2)*2.2)
                    backdrop=np.array([17,26,41])+glow[:,:,None]*np.array([28,41,51])
                    backdrop+=(((x+2*y)%(w//8)==0)|((x-2*y)%(w//8)==0))[:,:,None]*7
                    self.backdrops[w]=backdrop.astype('uint8')
                a[bg]=self.backdrops[w][bg]
                img=Image.fromarray(a)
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
