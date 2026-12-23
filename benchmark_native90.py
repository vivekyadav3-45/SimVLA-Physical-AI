"""Run real simulations in an isolated database. Baseline and adaptive share test seeds."""
import argparse,csv,json,subprocess,sys,time,shutil
from pathlib import Path
from ops90 import atomic,train,records
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--quick',action='store_true',help='Only the two previously passed acceptance tests.')
    a=p.parse_args()
    root=Path(__file__).resolve().parent
    out=root/'reports'/('benchmark90_'+str(time.time_ns()));out.mkdir(parents=True)
    tests=[('baseline',42,4,1,'conveyor',.5),('baseline',42,8,2,'conveyor',.5)]
    if not a.quick:
        tests += [('training',s,8,2,'conveyor',.5) for s in (11,12,13)]
        tests += [(policy,s,8,2,'conveyor',r) for s,r in ((99,.5),(123,0),(124,1)) for policy in ('baseline','adaptive')]
        tests += [('baseline',42,1,1,'cnc',0),('baseline',42,4,1,'bin',.5)]
    results=[]
    for i,(policy,seed,count,cells,mode,rate) in enumerate(tests):
        # A separate test parent per run; adaptive sees completed training datasets
        # only, avoiding evaluation leakage. Database allocated solely to benchmark.
        parent=out/f'{i:02d}_{policy}_{seed}'
        parent.mkdir()
        if policy=='adaptive':
            for trained in out.glob('*_training_*/run/cell_*.dataset.json'):
                dest=parent/trained.parent.parent.name/trained.name
                dest.parent.mkdir(exist_ok=True);shutil.copy2(trained,dest)
        path=parent/'run'
        cmd=[sys.executable,'-u','run_native90.py','--worker','--mode',mode,'--parts',str(count),'--cells',str(cells),'--seed',str(seed),'--defect-rate',str(rate),'--speed','0.15','--hold','0','--session-dir',str(path),'--output',str(path/'result.json'),'--db',str(out/'benchmark.sqlite3')]
        if policy=='adaptive':cmd.append('--adaptive')
        print('RUN',parent.name,flush=True)
        try:
            proc=subprocess.run(cmd,cwd=root,timeout=300)
            report=json.loads((path/'report.json').read_text(encoding='utf8'))
            k=report['kpi'];ok=proc.returncode==0 and report['success'] and k['verified']==k['correct']==count and k['contact_events']==0
            results.append(dict(policy=policy,seed=seed,mode=mode,parts=count,cells=cells,defect_rate=rate,passed=ok,**k))
        except Exception as exc:
            results.append(dict(policy=policy,seed=seed,mode=mode,parts=count,cells=cells,defect_rate=rate,passed=False,error=str(exc)))
        atomic(out/'summary.json',results)
    keys=list(dict.fromkeys(k for r in results for k in r))
    with (out/'summary.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(results)
    print(f"Passed {sum(r['passed'] for r in results)}/{len(results)}")
    print('Reports:',out)
    return int(not all(r['passed'] for r in results))
if __name__=='__main__':sys.exit(main())
