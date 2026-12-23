"""Simulation-only dispatch, synchronized joint interpolation, and strict commands."""
import math, re
from dataclasses import dataclass
from coord100 import joint_samples

MODES=('parallel','obstacle','handover','conveyor','dispatch','vision')

def parse(text):
    command=' '.join(text.lower().split())
    grammar={'run parallel inspection':'parallel','run obstacle challenge':'obstacle',
             'handover object from a to b':'handover','service shared conveyor':'conveyor',
             'run adaptive dispatch':'dispatch','inspect and transfer object':'vision'}
    if command not in grammar:raise ValueError('Choose a supported command. Free-form instructions are not executed.')
    return grammar[command]

def synchronized(starts,goals,max_delta=.06):
    if set(starts)!=set(goals) or not starts:raise ValueError('Mismatched arms')
    paths={k:joint_samples(list(starts[k]),list(goals[k]),max_delta) for k in starts}
    n=max(len(p)-1 for p in paths.values())
    return [{k:[float(a)+(float(b)-float(a))*i/n for a,b in zip(starts[k],goals[k])]
             for k in starts} for i in range(n+1)]

def plan_candidates(starts,goals,check,intermediate=None):
    """Check candidate paths; direct synchronized, then via optional waypoint,
    then serialized A/B or B/A. Never execute a rejected candidate."""
    direct=synchronized(starts,goals)
    routes=[('synchronized',direct)]
    if intermediate is not None:
        routes.append(('raised detour',synchronized(starts,intermediate)+synchronized(intermediate,goals)[1:]))
    keys=list(starts)
    if len(keys)==2:
        for order in [keys,keys[::-1]]:
            mid={k:list(goals[k] if k==order[0] else starts[k]) for k in keys}
            routes.append(('serialized '+''.join(order),synchronized(starts,mid)+synchronized(mid,goals)[1:]))
    for name,path in routes:
        if all(check(q) for q in path):return name,path
    return None,None

def dispatch(eligible,counts,history,policy=None):
    if not eligible:raise ValueError('No eligible robot')
    if len(eligible)==1:return eligible[0]
    from rl110 import state
    s=state(counts,history)
    if policy and s in policy:
        a=max(eligible,key=lambda k:float(policy[s].get(k,-1e9)))
        return a
    return min(eligible,key=lambda k:(counts.get(k,0)*(sum(history.get(k,[]))/len(history[k]) if history.get(k) else 1.),counts.get(k,0),k))
