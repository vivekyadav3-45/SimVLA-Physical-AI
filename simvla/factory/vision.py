"""Multi-view RGB-D observations. Instance matching uses simulator segmentation."""
import math
import numpy as np
from simvla.industrial.core import COLORS
from .core import LABELS, fuse

VIEWS=("primary","positive_y","negative_y","front")

def mask_for(frame,body):
    seg=frame.segmentation
    return (seg>=0)&((seg&((1<<24)-1))==body)

def top_points(frame,mask):
    ys,xs=np.where(mask & np.isfinite(frame.depth_buffer) & (frame.depth_buffer>=0) & (frame.depth_buffer<.99999))
    if len(xs)<30:return None
    stride=max(1,len(xs)//450);ys=ys[::stride];xs=xs[::stride]
    z=frame.depth_buffer[ys,xs]
    clip=np.stack([2*(xs+.5)/frame.width-1,1-2*(ys+.5)/frame.height,2*z-1,np.ones(len(xs))],axis=1)
    proj=np.asarray(frame.proj_matrix).reshape(4,4,order="F")
    view=np.asarray(frame.view_matrix).reshape(4,4,order="F")
    h=clip@np.linalg.inv(proj@view).T
    h=h[np.abs(h[:,3])>1e-9]
    if len(h)<10:return None
    points=h[:,:3]/h[:,3:]
    if not np.all(np.isfinite(points)):return None
    top=float(np.percentile(points[:,2],90))
    points=points[points[:,2]>=top-.003]
    if len(points)<6:return None
    return top,points

def observed_position(frame,body):
    top=top_points(frame,mask_for(frame,body))
    if top is None:return None
    z,points=top;center=np.median(points,axis=0)
    return [float(center[0]),float(center[1]),z]

def detect(frame,body,view,base_z=0.,prediction=None):
    mask=mask_for(frame,body)
    top=top_points(frame,mask)
    if top is None:return None
    z,points=top;center=np.median(points,axis=0)
    quality=None;confidence=None
    if prediction is None:
        median=np.median(frame.rgb[mask].astype(float),axis=0)
        median/=max(float(np.linalg.norm(median)),1.)
        distances={k:float(np.linalg.norm(median-np.array(c[:3])/np.linalg.norm(c[:3]))) for k,c in COLORS.items()}
        kind=min(distances,key=distances.get)
        if distances[kind]>.37:return None
    else:
        matches=[];pixels=int(mask.sum())
        for box in prediction.boxes:
            label=str(prediction.names[int(box.cls[0])])
            if label not in LABELS:continue
            x1,y1,x2,y2=map(int,box.xyxy[0].tolist())
            x1,y1=max(0,x1),max(0,y1);x2,y2=min(frame.width,x2),min(frame.height,y2)
            if x2<=x1 or y2<=y1:continue
            coverage=float(mask[y1:y2,x1:x2].sum())/pixels
            # Avoid attributing a large box containing multiple visible parts.
            purity=float(mask[y1:y2,x1:x2].sum())/((x2-x1)*(y2-y1))
            if coverage>=.60 and purity>=.20:matches.append((coverage,float(box.conf[0]),label))
        if not matches:return None
        _,confidence,label=max(matches);kind,quality=label.rsplit("_",1)
        quality="accept" if quality=="ok" else "reject"
    yaw=0.
    if kind=="connector":
        _,vectors=np.linalg.eigh(np.cov(points[:,:2].T))
        yaw=float(math.atan2(vectors[1,-1],vectors[0,-1]))
        yaw=(yaw+math.pi/2)%math.pi-math.pi/2
    height=z-base_z
    return {"kind":kind,"height_m":height,
          "xyz":[float(center[0]),float(center[1]),base_z+height/2],
          "yaw_rad":yaw,"view":view,"visible_pixels":int(mask.sum()),"quality":quality,"confidence":confidence}

def inspect_many(env,names,base_z=0.,model=None):
    observations={n:[] for n in names}
    for view in VIEWS:
        frame=env.capture(view=view)
        prediction=model.predict(frame.rgb[:,:,::-1].copy(),verbose=False,conf=.45)[0] if model is not None else None
        for name in names:
            d=detect(frame,env.bodies[name],view,base_z,prediction)
            if d is not None:observations[name].append(d)
    fused={};errors={}
    for name,obs in observations.items():
        try:fused[name]=fuse(obs)
        except ValueError as e:errors[name]=str(e)
    return fused,errors
