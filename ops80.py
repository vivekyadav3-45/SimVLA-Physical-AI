"""Simulation-only operations for native SimVLA."""
import re,time,math

def parse(text):
    m=re.fullmatch(r'(?:sort|process|run) ([1-8]) (?:parts?|objects?)(?: with (100|[0-9]{1,2})% defects?)?(?: (?:on|using) ([12]) (?:arms?|cells?))?', ' '.join(text.lower().split()))
    if not m: raise ValueError('Try: sort 4 parts with 50% defects on 1 arm')
    n,d,c=m.groups()
    if int(c or 1)>int(n): raise ValueError('Use at least one part per cell.')
    return dict(mode='conveyor',count=n,rate=d or '0',cells=c or '1',speed='0.15',delay='0')

def choose(slots,tray,boxes,preferred):
    for i in dict.fromkeys([preferred,*range(len(slots))]):
        xy=[a+b for a,b in zip(tray,slots[i])]
        if all(any(x<lo[k]-.031 or x>hi[k]+.031 for k,x in enumerate(xy)) for lo,hi in boxes):
            return i
    raise RuntimeError('No clear tray slot. Transfer stopped before pickup.')

def estimate(samples,gate):
    if len(samples)<3:return None
    s=samples[-5:]
    slopes=[(b['xyz'][1]-a['xyz'][1])/(b['t']-a['t']) for j,a in enumerate(s) for b in s[j+1:] if b['t']>a['t']]
    if not slopes:return None
    import statistics
    v=statistics.median(slopes)
    return [round(v,4),round(max(0,gate-s[-1]['xyz'][1])/v,3) if v>.005 else None]

def analytics(x,elapsed):
    lines=['CELL       VERIFIED     STATE']
    done=0
    for c in x['cells']:
        done+=c.get('verified',0)
        lines.append(f"{c.get('cell','—'):12} {c.get('verified',0)}/{c.get('requested','?')}         {c.get('state','Connecting')}")
    if x['active'] and elapsed>0:
        lines.append(f'Live throughput   {60*done/elapsed:.2f} parts/min   |   {elapsed:.1f} s including pauses')
    for name,pair in x.get('track',{}).items():
        if pair:lines.append(f'{name}   optical velocity {pair[0]} m/s   gate ETA {pair[1] if pair[1]!=None else "—"} s at last sample')
    lines+=['','MOTOR EFFORT   /   simulated RMS torque and next-cycle forecast (N m)']
    for c in (x.get('report') or {}).get('cells',[]):
        if c.get('error'):lines.append(str(c['error']))
        for row in c.get('rows',[]):
            m=row.get('maintenance') or {}
            def fmt(k):return '—' if m.get(k)==None else f'{m[k]:.2f}'
            lines.append(f"{row['name']:20} {fmt('current_rms_torque_nm')}   →   {fmt('forecast_next')}    {m.get('status','No sample')}")
    return '\n'.join(lines)
