"""Run new and legacy experiments in separate processes, report actual results."""
import argparse,csv,json,subprocess,sys,time
from pathlib import Path
from native91_camera import read,write
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);p.add_argument('--timeout',type=int,default=240);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=True);root=Path(__file__).resolve().parent
    cases=[('three_arms','factory170.py',['--robots','3']),('four_arms','factory170.py',['--robots','4']),
           ('conveyor','factory170.py',['--scenario','conveyor']),('fault','factory170.py',['--scenario','fault']),
           ('legacy_handover','collab110.py',['--mode','handover','--hold','0']),
           ('legacy_vision','collab110.py',['--mode','vision','--hold','0']),
           ('vision_model','intelligence170.py',['--mode','vision']),('workload','intelligence170.py',['--mode','workload']),
           ('physics_rl','physics_rl170.py',['--episodes','100'])]
    rows=[]
    for name,script,opts in cases:
        if (out/'stop.request').exists():break
        folder=out/name;folder.mkdir();start=time.monotonic();status=None
        write(out/'live.json',{'event':{'state':'RUNNING','case':name}})
        with (folder/'log.txt').open('wb') as f:
            child=subprocess.Popen([sys.executable,'-u',str(root/script),'--output',str(folder),*opts],cwd=root,stdout=f,stderr=subprocess.STDOUT)
            while child.poll() is None:
                if (out/'stop.request').exists() or time.monotonic()-start>a.timeout:
                    status='STOPPED' if (out/'stop.request').exists() else 'TIMEOUT'
                    (folder/'stop.request').touch()
                    try:child.wait(timeout=8)
                    except subprocess.TimeoutExpired:child.kill();child.wait()
                    break
                time.sleep(.15)
        r=read(folder/'result.json',{}) or {}
        row=dict(case=name,state=status or r.get('state','NO_RESULT'),success=status is None and child.returncode==0 and r.get('success') is True,
                 seconds=round(time.monotonic()-start,2),error=r.get('error'),scope=r.get('scope'))
        rows.append(row);print(json.dumps(row),flush=True)
    with (out/'benchmark.csv').open('w',newline='',encoding='utf8') as f:
        if rows:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    ok=len(rows)==len(cases) and all(r['success'] for r in rows)
    write(out/'result.json',dict(state='COMPLETE' if ok else 'INCOMPLETE',success=ok,cases=rows,scope='mixed independent experiments; not comparable throughput'))
    return int(not ok)
if __name__=='__main__':raise SystemExit(main())
