"""Shared-zone task allocation; independent of PyBullet for unit tests."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Task:
    name:str
    source:tuple
    destination:tuple
    allowed:tuple=('A','B')

class Zone:
    def __init__(self):self.owner=None
    def acquire(self,robot):
        if self.owner is not None:raise RuntimeError('Shared zone already reserved')
        self.owner=robot
    def release(self,robot):
        if self.owner!=robot:raise RuntimeError('Invalid zone release')
        self.owner=None

def choose(tasks,robots,counts,seconds):
    """Pick an eligible robot/job; dynamically update after completed jobs."""
    candidates=[]
    for i,task in enumerate(tasks):
        for robot in robots:
            if robot not in task.allowed:continue
            previous=seconds.get(robot,[])
            typical=sum(previous)/len(previous) if previous else 1.
            # Prefer unused robots initially, then estimated cumulative service.
            score=(counts.get(robot,0)*typical,counts.get(robot,0),i,robot)
            candidates.append((score,task,robot))
    if not candidates:raise RuntimeError('No eligible robot for pending task')
    _,task,robot=min(candidates,key=lambda x:x[0])
    return task,robot

def joint_samples(start,goal,max_delta=.06):
    if len(start)!=len(goal) or not start or max_delta<=0 or not all(math.isfinite(x) for x in [*start,*goal]):
        raise ValueError('Invalid joint path')
    n=max(1,math.ceil(max(abs(a-b) for a,b in zip(start,goal))/max_delta))
    return [[a+(b-a)*i/n for a,b in zip(start,goal)] for i in range(n+1)]
