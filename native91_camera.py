"""Read-only camera bridge. Camera pixels come from the existing physics client."""
import base64
import json
import struct
import time
import zlib
import os
from pathlib import Path

VIEWS = {
    'Orbit': (1.48, 48, -37, (.40, 0, .22)),
    'Front': (1.48, 90, -19, (.40, 0, .24)),
    'Side': (1.48, 0, -23, (.40, 0, .24)),
    'Top': (1.48, 0, -89, (.40, 0, .04)),
}
QUALITY = {'Fast': (400, 300, .30), 'Smooth': (480, 360, .18), 'Off': (0, 0, 0)}
FINAL = {'COMPLETE', 'FAULT', 'STOPPED'}

def read(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError, ValueError):
        return default

def write(path, value):
    path = Path(path)
    tmp = path.with_name(path.name + '.tmp')
    try:
        tmp.write_text(json.dumps(value, separators=(',', ':')), encoding='utf8')
        for _ in range(6):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(.015)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

def png_rgb(width, height, rgb):
    """PNG encoder without a Pillow dependency; Tk 8.6 can decode PNG."""
    if len(rgb) != width * height * 3:
        raise ValueError('Unexpected RGB buffer size')
    def chunk(tag, data):
        return struct.pack('!I', len(data)) + tag + data + struct.pack('!I', zlib.crc32(tag+data)&0xffffffff)
    stride=width*3
    raw=b''.join(b'\0'+rgb[i:i+stride] for i in range(0,len(rgb),stride))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw,1))+chunk(b'IEND',b'')

class Camera:
    def __init__(self, folder, cell):
        self.folder=Path(folder)
        self.cell=cell
        self.last=0.
        self.sequence=0
        self.final=False

    def warn(self, exc):
        try:
            (self.folder/(self.cell+'.camera_warning')).write_text(str(exc),encoding='utf8')
        except OSError:
            pass

    def capture(self, env, state='LIVE', force=False):
        if self.final:
            return
        now=time.monotonic()
        # Limit config reads even when step() is invoked at 240 Hz.
        if not force and now-self.last<.18:
            return
        self.last=now
        try:
            cfg=read(self.folder/'camera91.json',{})
            if not isinstance(cfg,dict) or not cfg:
                return
            view=cfg.get('view','Orbit')
            quality=cfg.get('quality','Fast')
            if view not in VIEWS or quality not in QUALITY:
                raise ValueError('Unknown camera setting')
            if quality=='Off':
                return
            w,h,interval=QUALITY[quality]
            # On terminal publication cache all angles before disconnecting.
            if state in FINAL:
                views=[view]+[v for v in VIEWS if v!=view]
            else:
                views=[view]
            if not force and now-getattr(self,'last_render',0)<interval:
                return
            for v in views:
                self.render(env,v,w,h,state)
            self.last_render=time.monotonic()
            if state in FINAL:
                self.final=True
        except Exception as exc:
            # A display failure must not turn a valid physical transfer into a fault.
            self.warn(exc)

    def render(self, env, view, w, h, state):
        import numpy as np
        import pybullet as p
        c=env.client
        distance,yaw,pitch,target=VIEWS[view]
        vm=c.computeViewMatrixFromYawPitchRoll(target,distance,yaw,pitch,0,2)
        pm=c.computeProjectionMatrixFOV(49,w/h,.03,5.)
        width,height,rgba,_,_=c.getCameraImage(w,h,viewMatrix=vm,projectionMatrix=pm,
                      renderer=p.ER_TINY_RENDERER,flags=p.ER_NO_SEGMENTATION_MASK,
                      shadow=1,lightDirection=[-1,-1,3])
        rgb=np.asarray(rgba,dtype=np.uint8).reshape(height,width,4)[:,:,:3].tobytes()
        image=base64.b64encode(png_rgb(width,height,rgb)).decode('ascii')
        self.sequence+=1
        frame=dict(cell=self.cell,view=view,sequence=self.sequence,state=state,
                   sim_time_s=env.steps*env.config.time_step,timestamp=time.time(),
                   width=width,height=height,png=image)
        write(self.folder/(self.cell+'.'+view+'.render91.json'),frame)
