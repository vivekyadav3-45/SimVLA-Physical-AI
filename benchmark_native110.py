"""Record real headless simulation results, never synthesize passing metrics."""
import argparse, subprocess, sys, time, csv, json
from pathlib import Path
from native91_camera import read,write

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--timeout',type=int,default=180);a=p.parse_args()
    if a.timeout<10:p.error('timeout must be >=10 seconds')
    root=Path(__file__).resolve().parent;out=a.output;out.mkdir(parents=True,exist_ok=True)
    results=[]
    cases=[('legacy_motion','shared100.py',[]),('legacy_transfer','shared100.py',['--transfer'])]
    cases += [(m,'collab110.py',['--mode',m]) for m in ('parallel','obstacle','handover','conveyor','dispatch','vision')]
    for name,script,args in cases:
        if (out/'stop.request').exists():break
        folder=out/name;folder.mkdir()
        start=time.monotonic();status='EXITED'
        with (folder/'log.txt').open('wb') as f:
            proc=subprocess.Popen([sys.executable,'-u',str(root/script),'--output',str(folder),'--hold','0',*args],cwd=root,stdout=f,stderr=subprocess.STDOUT)
            while proc.poll() is None:
                if (out/'stop.request').exists() or time.monotonic()-start>a.timeout:
                    status='STOPPED' if (out/'stop.request').exists() else 'TIMEOUT'
                    (folder/'stop.request').touch()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
                    break
                time.sleep(.1)
        report=read(folder/'result.json',{}) or {};metrics=report.get('metrics',{})
        success=bool(status=='EXITED' and report.get('success') and proc.returncode==0)
        row=dict(scenario=name,success=success,state=report.get('state',status) if status=='EXITED' else status,
                 jobs_verified=sum(j.get('verified') is True for j in report.get('jobs',[])),wall_s=round(time.monotonic()-start,3),
                 simultaneous_steps=metrics.get('simultaneous_steps'),inter_robot_contacts=metrics.get('inter_robot_contact_events'),
                 scene_contacts=metrics.get('scene_contact_events'),error=report.get('error'))
        results.append(row);print(json.dumps(row),flush=True)
    with (out/'benchmark.csv').open('w',newline='',encoding='utf8') as f:
        if results:
            w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
    success=len(results)==len(cases) and all(r['success'] for r in results)
    write(out/'result.json',dict(state='COMPLETE' if success else 'INCOMPLETE',success=success,cases=results,
        scope='measured simulation scenarios, different workloads; not direct speed comparison'))
    return int(not success)
if __name__=='__main__':raise SystemExit(main())
