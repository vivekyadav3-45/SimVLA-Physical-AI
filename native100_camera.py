"""Bounded latest-frame pipeline. Only the physics thread calls PyBullet."""
import base64, time, threading
from pathlib import Path
from native91_camera import Camera as OldCamera, VIEWS, FINAL, read, write, png_rgb

QUALITY={'Fast':(320,240,.09), 'Smooth':(400,300,.065), 'Detail':(640,480,.20), 'Off':(0,0,0)}

class Latest:
    """One pending frame per camera; never queue a growing video backlog."""
    def __init__(self, consume, error):
        self.consume=consume;self.error=error
        self.cv=threading.Condition();self.pending=None;self.closed=False;self.dropped=0
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def submit(self, item):
        with self.cv:
            if self.closed:return
            if self.pending is not None:self.dropped+=1
            self.pending=item;self.cv.notify()
    def run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.pending is not None or self.closed)
                if self.pending is None:return
                item=self.pending;self.pending=None
            try:self.consume(item)
            except Exception as e:self.error(e)
    def finish(self):
        with self.cv:
            self.closed=True;self.cv.notify_all()
        self.thread.join()

class Camera(OldCamera):
    def __init__(self,folder,cell):
        super().__init__(folder,cell)
        self.config_at=-1e9;self.config={};self.due=0.;self.cost=0.
        self.rendered=0;self.began=time.monotonic();self.last_stats=0.
        self.writer=Latest(self.encode,self.warn)
        self.stats_lock=threading.Lock()
        self.written=0

    def encode(self,item):
        frame,rgb=item
        frame['png']=base64.b64encode(png_rgb(frame['width'],frame['height'],rgb)).decode('ascii')
        write(self.folder/(self.cell+'.'+frame['view']+'.render91.json'),frame)
        with self.stats_lock:self.written+=1

    def take(self,env,view,w,h,state):
        import numpy as np
        import pybullet as p
        c=env.client
        d,yaw,pitch,target=VIEWS[view]
        vm=c.computeViewMatrixFromYawPitchRoll(target,d,yaw,pitch,0,2)
        pm=c.computeProjectionMatrixFOV(49,w/h,.03,5.)
        width,height,rgba,_,_=c.getCameraImage(w,h,viewMatrix=vm,projectionMatrix=pm,
                 renderer=p.ER_TINY_RENDERER,flags=p.ER_NO_SEGMENTATION_MASK,
                 shadow=0 if w<640 else 1,lightDirection=[-1,-1,3])
        rgb=np.asarray(rgba,dtype=np.uint8).reshape(height,width,4)[:,:,:3].tobytes()
        self.sequence+=1
        return (dict(cell=self.cell,view=view,sequence=self.sequence,state=state,
               sim_time_s=env.steps*env.config.time_step,timestamp=time.time(),
               width=width,height=height),rgb)

    def stats(self,env):
        with self.stats_lock:written=self.written
        elapsed=max(.001,time.monotonic()-self.began)
        write(self.folder/(self.cell+'.perf100.json'),dict(rendered=self.rendered,published=written,
              dropped=self.writer.dropped,render_ms=round(self.cost*1000,1),
              mean_fps=round(written/elapsed,2),sim_time_s=env.steps*env.config.time_step,
              real_time_factor=round(env.steps*env.config.time_step/elapsed,2)))

    def capture(self,env,state='LIVE',force=False):
        if self.final:return
        now=time.monotonic()
        if not force and now<self.due:return
        if force or now-self.config_at>=.25:
            self.config=read(self.folder/'camera91.json',{}) or {}
            self.config_at=now
        try:
            if not self.config:return
            view=self.config.get('view','Orbit');quality=self.config.get('quality','Fast')
            w,h,interval=QUALITY[quality]
            if view not in VIEWS:raise ValueError('Unknown camera angle')
            if quality=='Off':
                self.due=now+.25
                if state in FINAL:self.final=True;self.writer.finish()
                return
            if state in FINAL:
                # Flush pending live image first; final images cannot be overwritten.
                self.writer.finish()
                for v in [view]+[v for v in VIEWS if v!=view]:
                    self.encode(self.take(env,v,max(w,480),max(h,360),state))
                self.final=True;self.stats(env);return
            item=self.take(env,view,w,h,state)
            cost=time.monotonic()-now
            self.cost=cost if not self.cost else .75*self.cost+.25*cost
            self.rendered+=1;self.writer.submit(item)
            # Adaptive cap: spend at most roughly 30% wall time taking images.
            self.due=now+max(interval,self.cost/.30)
            if now-self.last_stats>=1:
                self.stats(env);self.last_stats=now
        except Exception as e:
            self.warn(e);self.due=now+.5

    def close(self):
        self.writer.finish()
