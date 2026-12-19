"""Conservative static-box end-effector route planning in simulation."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Box:
    name: str
    low: tuple
    high: tuple

    def expanded(self, margin):
        return Box(self.name, tuple(v-margin for v in self.low), tuple(v+margin for v in self.high))


def point3(value):
    p = tuple(float(v) for v in value)
    if len(p) != 3 or not all(math.isfinite(v) for v in p):
        raise ValueError("Expected finite XYZ coordinates.")
    return p


def segment_hits(start, end, box):
    """Closed segment / axis-aligned solid intersection (slab method)."""
    start, end = point3(start), point3(end)
    lo, hi = 0., 1.
    for a, b, low, high in zip(start, end, box.low, box.high):
        d = b-a
        if abs(d) < 1e-10:
            if a < low or a > high:
                return False
            continue
        t1, t2 = sorted(((low-a)/d, (high-a)/d))
        lo, hi = max(lo, t1), min(hi, t2)
        if lo > hi:
            return False
    return True


def plan_route(start, target, boxes, *, margin=.045, max_height=.42):
    """Return target(s), or None if no conservative vertical-clearance route exists.

    Only tool-centre geometry is predicted. Link motion is still checked by
    the feedback controller; this is not full-arm collision-free planning.
    """
    start, target = point3(start), point3(target)
    expanded = [b.expanded(margin) for b in boxes]
    def clear(a,b):
        return not any(segment_hits(a,b, box) for box in expanded)
    if clear(start,target):
        return [target]
    if any(segment_hits(start,start,b) or segment_hits(target,target,b) for b in expanded):
        return None
    z = max(start[2], target[2], *(b.high[2]+.035 for b in expanded))
    if z > max_height:
        return None
    route = [(start[0],start[1],z), (target[0],target[1],z), target]
    previous = start
    waypoints = []
    for end in route:
        if not clear(previous,end):
            return None
        count = max(1, math.ceil(math.dist(previous,end)/.09))
        for i in range(1,count+1):
            if math.dist(previous,end) > 1e-8:
                waypoints.append(tuple(a+(b-a)*i/count for a,b in zip(previous,end)))
        previous = end
    return waypoints or [target]


def obstacle_boxes(env):
    boxes = []
    for name, body in env.bodies.items():
        if name.startswith("obstacle_"):
            low, high = env.client.getAABB(body)
            boxes.append(Box(name, point3(low), point3(high)))
    return boxes
