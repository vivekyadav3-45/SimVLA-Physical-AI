"""Offline ROS-style joint messages and URDF model export, no hardware command topics."""
import argparse,math,json,xml.etree.ElementTree as ET
from pathlib import Path
from native91_camera import write,read
def joint_messages(data):
    if data.get('schema')!=1 or data.get('simulation_only') is not True:raise ValueError('Expected recorded SimVLA simulation trace')
    prev=-1
    for s in data.get('samples',[]):
        step=s['step'];t=float(s['sim_s'])
        if step<=prev or t<0 or not math.isfinite(t):raise ValueError('Invalid trace time')
        prev=step
        for name,r in s['robots'].items():
            if not name.isalnum():raise ValueError('Invalid robot identifier')
            q=r['position'];v=r['velocity']
            if len(q)!=7 or len(v)!=7 or not all(math.isfinite(x) for x in q+v):raise ValueError('Invalid joint state')
            ns=int(round(t*1e9));yield dict(topic=f'/simvla/research/{name}/joint_states',type='sensor_msgs/msg/JointState',
                header={'stamp':{'sec':ns//1000000000,'nanosec':ns%1000000000},'frame_id':''},
                name=[f'panda_joint{i}' for i in range(1,8)],position=q,velocity=v,effort=[])
def urdf():
    # Simple diagnostic AMR visual/collision model, no wheel joints/controller.
    root=ET.Element('robot',name='simvla_amr_preview');link=ET.SubElement(root,'link',name='base_link')
    for tag in ('visual','collision'):
        g=ET.SubElement(ET.SubElement(link,tag),'geometry');ET.SubElement(g,'cylinder',radius='0.135',length='0.13')
    inertial=ET.SubElement(link,'inertial');ET.SubElement(inertial,'mass',value='1')
    ET.SubElement(inertial,'inertia',ixx='.00597',iyy='.00597',izz='.00911',ixy='0',ixz='0',iyz='0')
    return ET.tostring(root,encoding='unicode')
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--source',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);r=dict(state='FAILED',success=False)
    try:
        data=read(a.source,{}) or {};rows=list(joint_messages(data))
        if not rows:raise ValueError('No samples')
        with (a.output/'joint_states.jsonl').open('w',encoding='utf8') as f:
            for row in rows:
                if (a.output/'stop.request').exists():raise InterruptedError('Stopped')
                f.write(json.dumps(row)+'\n')
        (a.output/'amr_preview.urdf').write_text(urdf(),encoding='utf8')
        r.update(state='COMPLETE',success=True,scope='offline ROS-shaped message export and simple URDF; no ROS runtime or real hardware',messages=len(rows))
    except (Exception,KeyboardInterrupt) as e:r.update(error=str(e),state='STOPPED' if isinstance(e,InterruptedError) else 'FAILED')
    write(a.output/'result.json',r);print(json.dumps(r,indent=2),flush=True);return int(not r['success'])
if __name__=='__main__':raise SystemExit(main())
