"""Measured independent experiments with per-case subprocess timeout."""
import argparse,subprocess,sys,time,json,csv
from pathlib import Path
from native91_camera import read,write
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--timeout',type=int,default=180);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);root=Path(__file__).resolve().parent
    cases=[('route','navigation220.py',['--preview','--replan']),('mobile','navigation220.py',['--replan']),('rgb_inspection','vision220.py',[]),('imitation','learning220.py',['--epochs','30'])]
    rows=[]
    for case,script,args in cases:
        if (a.output/'stop.request').exists():break
        path=a.output/case;path.mkdir();start=time.monotonic();reason=None
        write(a.output/'live.json',dict(event={'state':'BENCHMARK','case':case}))
        with (path/'log.txt').open('wb') as log:
            proc=subprocess.Popen([sys.executable,'-u',str(root/script),'--output',str(path),*args],cwd=root,stdout=log,stderr=subprocess.STDOUT)
            while proc.poll() is None:
                if (a.output/'stop.request').exists() or time.monotonic()-start>a.timeout:
                    reason='STOPPED' if (a.output/'stop.request').exists() else 'TIMEOUT'
                    (path/'stop.request').touch()
                    try:proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
                    break
                time.sleep(.1)
        r=read(path/'result.json',{}) or {}
        row=dict(case=case,state=reason or r.get('state','NO_RESULT'),success=reason is None and proc.returncode==0 and r.get('success') is True,wall_s=round(time.monotonic()-start,3),error=r.get('error'))
        rows.append(row);print(json.dumps(row),flush=True)
    with (a.output/'benchmark.csv').open('w',encoding='utf8',newline='') as f:
        if rows:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    ok=len(rows)==len(cases) and all(r['success'] for r in rows)
    write(a.output/'result.json',dict(state='COMPLETE' if ok else 'INCOMPLETE',success=ok,cases=rows,scope='independent experiments; not comparable throughput'))
    return int(not ok)
if __name__=='__main__':raise SystemExit(main())
