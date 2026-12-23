"""Real local performance comparison; no fabricated benchmark numbers."""
import argparse,csv,json,subprocess,sys,time
from pathlib import Path
from native91_camera import write,read
ROOT=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--full',action='store_true')
    a=p.parse_args()
    folder=ROOT/'reports'/('benchmark100_'+str(time.time_ns()));folder.mkdir(parents=True)
    profiles=[('9.0 headless','run_native90.py','Off'),('9.1 Fast','run_native91.py','Fast'),
              ('10.0 Fast','run_native100.py','Fast'),('10.0 Smooth','run_native100.py','Smooth')]
    seeds=[42,99,123] if a.full else [42]
    rows=[]
    for seed in seeds:
        for i,(label,launcher,quality) in enumerate(profiles):
            for cells in ([1,2] if a.full else [2]):
                session=folder/f'{seed}_{i}_{cells}';session.mkdir()
                write(session/'camera91.json',{'view':'Orbit','quality':quality})
                cmd=[sys.executable,'-u',str(ROOT/launcher),'--worker','--mode','conveyor','--seed',str(seed),
                     '--parts',str(4*cells),'--cells',str(cells),'--defect-rate','.5','--speed','.15','--hold','0',
                     '--session-dir',str(session),'--output',str(session/'result.json'),'--db',str(folder/'benchmark.sqlite3')]
                started=time.monotonic()
                row=dict(profile=label,seed=seed,cells=cells)
                print('Running',row,flush=True)
                try:
                    with (session/'log.txt').open('wb') as log:
                        proc=subprocess.Popen(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                        try:code=proc.wait(timeout=300)
                        except subprocess.TimeoutExpired:
                            (session/'stop.request').touch()
                            try:code=proc.wait(timeout=45)
                            except subprocess.TimeoutExpired:proc.kill();proc.wait();raise RuntimeError('Worker timeout')
                    r=read(session/'report.json',{}) or {};k=r.get('kpi',{})
                    metrics=[read(session/(c+'.perf100.json'),{}) for c in ('cell_A','cell_B')[:cells]]
                    fps=[m['mean_fps'] for m in metrics if m and 'mean_fps' in m]
                    row.update(passed=code==0 and r.get('success') is True and k.get('verified')==k.get('correct')==4*cells and k.get('contact_events')==0,
                               verified=k.get('verified'),correct=k.get('correct'),contacts=k.get('contact_events'),
                               parts_per_minute=k.get('parts_per_minute'),mean_camera_fps=sum(fps)/len(fps) if fps else None,
                               wall_s=round(time.monotonic()-started,3))
                except Exception as e:row.update(passed=False,error=str(e))
                rows.append(row);write(folder/'summary.json',rows)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (folder/'summary.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    print('Results:',folder);return int(not all(r['passed'] for r in rows))
if __name__=='__main__':sys.exit(main())
