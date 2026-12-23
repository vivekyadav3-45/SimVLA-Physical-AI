import subprocess,sys,json,time
from pathlib import Path
base=Path(__file__).resolve().parent
def run(*params):
    subprocess.run([sys.executable,*params],cwd=base,check=True)
run('check_native72.py')
run('run_native72.py','--check-window')
out=base/'reports'/('validation72_'+str(time.time_ns()))
out.mkdir(parents=True)
fail=[]
for seed,n,cells,mode in [(42,1,1,'conveyor'),(42,4,1,'conveyor'),(12,4,2,'conveyor'),(99,8,1,'conveyor'),(42,1,1,'cnc')]:
    path=out/f'{mode}_{seed}_{n}_{cells}'
    print('Testing',path.name,flush=True)
    try:
        run('run_native72.py','--worker','--mode',mode,'--seed',str(seed),'--parts',str(n),'--cells',str(cells),'--defect-rate','0.5' if n>1 else '0','--speed','0.15','--hold','0','--session-dir',str(path),'--output',str(path/'result.json'),'--db',str(out/'test.sqlite3'))
        data=json.loads((path/'result.json').read_text())
        k=data['kpi']
        if not data['success'] or k['correct']!=n or k['verified']!=n or k['contact_events']:raise ValueError('Verification failed')
        if seed==42 and n==4 and (k['accept'],k['reject'])!=(1,3):raise ValueError('Wrong tray totals')
    except Exception as exc:print(exc);fail.append(path.name)
print('Reports:',out)
print('Failed:',fail)
sys.exit(bool(fail))
