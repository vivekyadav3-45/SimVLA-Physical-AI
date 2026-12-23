"""Simulated colored-part inspection; optional local YOLO inference, no downloaded models."""
import argparse,math,json,time
from pathlib import Path
from native91_camera import write,png_rgb

def detections(rgb,min_area=30):
    import numpy as np
    img=np.asarray(rgb)
    if img.ndim!=3 or img.shape[2]!=3:raise ValueError('Expected HxWx3 RGB')
    r,g,b=img.astype(float).transpose(2,0,1)
    masks={'red':(r>75)&(r>g*1.55)&(r>b*1.55),'green':(g>65)&(g>r*1.45)&(g>b*1.35),
           'blue':(b>75)&(b>r*1.45)&(b>g*1.35)}
    out=[];h,w=r.shape
    for label,mask in masks.items():
        seen=np.zeros((h,w),bool)
        for yy,xx in zip(*np.where(mask)):
            if seen[yy,xx]:continue
            stack=[(int(yy),int(xx))];seen[yy,xx]=True;xs=[];ys=[]
            while stack:
                y,x=stack.pop();xs.append(x);ys.append(y)
                for dy,dx in ((0,1),(1,0),(0,-1),(-1,0)):
                    ny,nx=y+dy,x+dx
                    if 0<=ny<h and 0<=nx<w and mask[ny,nx] and not seen[ny,nx]:
                        seen[ny,nx]=True;stack.append((ny,nx))
            if len(xs)>=min_area:
                out.append(dict(label=label,area=len(xs),bbox=[min(xs),min(ys),max(xs)+1,max(ys)+1],
                                centroid=[sum(xs)/len(xs),sum(ys)/len(ys)],decision='reject' if label=='red' else 'accept'))
    return out

def track(previous,current,next_id,max_dist=80):
    pairs=sorted((math.dist(a['centroid'],b['centroid']),i,j) for i,a in enumerate(previous) for j,b in enumerate(current) if a['label']==b['label'])
    used_i=set();used_j=set()
    for d,i,j in pairs:
        if d>max_dist:break
        if i not in used_i and j not in used_j:current[j]['track_id']=previous[i]['track_id'];used_i.add(i);used_j.add(j)
    for j,b in enumerate(current):
        if j not in used_j:b['track_id']=next_id;next_id+=1
    return current,next_id

def iou(a,b):
    ax,ay,bx,by=a;cx,cy,dx,dy=b
    overlap=max(0,min(bx,dx)-max(ax,cx))*max(0,min(by,dy)-max(ay,cy))
    union=(bx-ax)*(by-ay)+(dx-cx)*(dy-cy)-overlap
    return overlap/union if union else 0.

def compare(pred,truth):
    matches=sorted(((iou(a['bbox'],b['bbox']),i,j) for i,a in enumerate(pred) for j,b in enumerate(truth) if a['label']==b['label']),reverse=True)
    used_i=set();used_j=set();score=[]
    for v,i,j in matches:
        if v<.5:break
        if i not in used_i and j not in used_j:score.append(v);used_i.add(i);used_j.add(j)
    return dict(tp=len(score),fp=len(pred)-len(score),fn=len(truth)-len(score),iou_sum=sum(score))

def annotate(rgb,items):
    import numpy as np
    a=np.asarray(rgb,dtype=np.uint8).copy()
    h,w=a.shape[:2]
    for r in items:
        x,y,X,Y=map(int,r['bbox']);x=max(0,min(w-1,x));X=max(x+1,min(w,X));y=max(0,min(h-1,y));Y=max(y+1,min(h,Y))
        color=[255,70,80] if r.get('decision')=='reject' else [75,255,180]
        a[y:min(y+2,Y),x:X]=color;a[max(y,Y-2):Y,x:X]=color;a[y:Y,x:min(x+2,X)]=color;a[y:Y,max(x,X-2):X]=color
    return a

def run(out,gui=False,frames=12,seed=42):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);stop=out/'stop.request';c=None;start=time.monotonic()
    result=dict(state='FAILED',success=False,simulation_only=True,scope='RGB color segmentation and tracking; painted red denotes simulated defect; reference from simulator masks')
    try:
        if stop.exists():raise InterruptedError('Stopped')
        import numpy as np,pybullet as p
        from pybullet_utils.bullet_client import BulletClient
        rng=np.random.default_rng(seed);c=BulletClient(connection_mode=p.GUI if gui else p.DIRECT)
        c.setGravity(0,0,-9.81);c.setTimeStep(1/240)
        def box(half,pos,color,mass=0):
            col=c.createCollisionShape(p.GEOM_BOX,halfExtents=half);vis=c.createVisualShape(p.GEOM_BOX,halfExtents=half,rgbaColor=color)
            return c.createMultiBody(mass,col,vis,basePosition=pos)
        box([1.5,.65,.04],[0,0,-.04],[.28,.28,.30,1])
        color={'red':[.90,.06,.06,1],'green':[.06,.83,.10,1],'blue':[.05,.18,.92,1]}
        ids={}
        for i,label in enumerate(('red','green','blue','red','green','blue')):
            x=-.65+(i%3)*.60;y=-.28+(i//3)*.50
            body=box([.065,.065,.045],[x,y,.05],color[label],.07)
            c.changeDynamics(body,-1,lateralFriction=0.);ids[body]=label
        if gui:c.configureDebugVisualizer(p.COV_ENABLE_GUI,0);c.resetDebugVisualizerCamera(2.8,35,-65,[0,0,0])
        vm=c.computeViewMatrix([0,0,2.6],[0,0,0],[0,1,0]);pm=c.computeProjectionMatrixFOV(42,16/9,.05,6.)
        prev=[];nextid=1;metrics=dict(tp=0,fp=0,fn=0,iou_sum=0.);allrows=[];lat=[]
        for index in range(frames):
            for _ in range(24):
                if stop.exists():raise InterruptedError('Stopped')
                for body in ids:c.resetBaseVelocity(body,linearVelocity=[.12,0,0],angularVelocity=[0,0,0])
                c.stepSimulation()
                if gui:time.sleep(1/480)
            w,h,rgba,depth,seg=c.getCameraImage(640,360,vm,pm,renderer=p.ER_TINY_RENDERER)
            rgb=np.asarray(rgba,dtype=np.uint8).reshape(h,w,4)[:,:,:3].copy();seg=np.asarray(seg).reshape(h,w);dep=np.asarray(depth).reshape(h,w)
            t=time.monotonic();pred,nextid=track(prev,detections(rgb),nextid);lat.append(time.monotonic()-t);prev=pred
            truth=[]
            for body,label in ids.items():
                ys,xs=np.where((seg>=0)&((seg&((1<<24)-1))==body))
                if len(xs)>=30:truth.append(dict(body=body,label=label,bbox=[int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)]))
            score=compare(pred,truth)
            for k in metrics:metrics[k]+=score[k]
            row=dict(frame=index,detections=pred,reference=truth,score=score);allrows.append(row)
            np.savez_compressed(out/f'frame_{index:03d}.npz',rgb=rgb,depth_buffer=dep,segmentation=seg,view=vm,projection=pm,near=.05,far=6.)
            (out/f'frame_{index:03d}.png').write_bytes(png_rgb(w,h,annotate(rgb,pred).tobytes()))
            write(out/'live.json',dict(event={'state':'INSPECTING','frame':index+1,'detections':len(pred)}))
            print(json.dumps({'frame':index+1,**score}),flush=True)
        precision=metrics['tp']/max(1,metrics['tp']+metrics['fp']);recall=metrics['tp']/max(1,metrics['tp']+metrics['fn'])
        write(out/'annotations.json',{'frames':allrows,'scope':'simulated references and RGB detections'})
        result.update(state='COMPLETE',success=True,frames=frames,metrics=metrics,precision=precision,recall=recall,
                      mean_iou=metrics['iou_sum']/max(1,metrics['tp']),mean_detector_ms=1000*sum(lat)/len(lat),tracks_created=nextid-1)
    except (Exception,KeyboardInterrupt) as e:result.update(state='STOPPED' if stop.exists() or isinstance(e,(InterruptedError,KeyboardInterrupt)) else 'FAILED',error=str(e))
    finally:
        result['wall_s']=round(time.monotonic()-start,3);write(out/'result.json',result);print(json.dumps(result,indent=2),flush=True)
        if c:
            if gui:
                end=time.monotonic()+4
                while time.monotonic()<end and not stop.exists():time.sleep(.1)
            c.disconnect()
    return result

def yolo(out,weights,source):
    # Only explicit user-supplied files, no automatic network/model downloads.
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    r=dict(state='FAILED',success=False,scope='single-image local YOLO inference, not a trained factory model or real-time stream')
    try:
        weights=Path(weights).resolve();source=Path(source).resolve()
        if not weights.is_file() or weights.suffix.lower() not in ('.onnx','.pt') or not source.is_file() or source.suffix.lower() not in ('.png','.jpg','.jpeg','.bmp','.webp'):raise ValueError('Choose local trusted .pt/.onnx weights and a local image')
        if (out/'stop.request').exists():raise InterruptedError('Stopped')
        from ultralytics import YOLO
        import numpy as np
        model=YOLO(str(weights),task='detect');pred=model.predict(source=str(source),verbose=False,device='cpu')[0]
        boxes=[] if pred.boxes is None else [dict(bbox=list(map(float,xy)),confidence=float(cf),label=str(pred.names[int(cl)])) for xy,cf,cl in zip(pred.boxes.xyxy.cpu().tolist(),pred.boxes.conf.cpu().tolist(),pred.boxes.cls.cpu().tolist())]
        rgb=np.asarray(pred.plot())[:,:,::-1].copy();h,w=rgb.shape[:2]
        (out/'prediction.png').write_bytes(png_rgb(w,h,rgb.tobytes()))
        r.update(state='COMPLETE',success=True,detections=boxes,count=len(boxes))
    except (Exception,KeyboardInterrupt) as e:r.update(error=str(e),state='STOPPED' if isinstance(e,InterruptedError) else 'FAILED')
    write(out/'result.json',r);print(json.dumps(r,indent=2),flush=True);return r

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--gui',action='store_true');p.add_argument('--frames',type=int,choices=range(1,31),default=12)
    p.add_argument('--weights',type=Path);p.add_argument('--source',type=Path);a=p.parse_args()
    if bool(a.weights)!=bool(a.source):p.error('Both local weights and source needed')
    r=yolo(a.output,a.weights,a.source) if a.weights else run(a.output,a.gui,a.frames)
    return int(not r['success'])
if __name__=='__main__':raise SystemExit(main())
