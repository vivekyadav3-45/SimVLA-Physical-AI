"""Factory orders, camera fusion, tracking, maintenance and acceptance logic."""
from __future__ import annotations
from dataclasses import dataclass
import math
import random
import statistics as stats
from simvla.industrial.core import KINDS, Part, expert_destination

MODES=("conveyor","bin","cnc")
LABELS=tuple(f"{k}_{q}" for k in KINDS for q in ("ok","oversize"))
CELL_NAMES=("cell_A","cell_B")
@dataclass(frozen=True)
class Order:
    seed:int=42
    count:int=4
    defect_rate:float=.25
    mode:str="conveyor"
    cells:int=1
    speed:float=.10
    def validate(self):
        if type(self.seed) is not int or type(self.count) is not int or not 1<=self.count<=8:
            raise ValueError("Use an integer seed and 1–8 components.")
        if self.mode not in MODES or type(self.cells) is not int or not 1<=self.cells<=2 or self.cells>self.count:
            raise ValueError("Invalid mode or cell count (1–2, no more than parts).")
        if not math.isfinite(self.defect_rate) or not 0<=self.defect_rate<=1:
            raise ValueError("Defect probability must be 0–1.")
        if not math.isfinite(self.speed) or not .05<=self.speed<=.15:
            raise ValueError("Simulated belt velocity must be .05–.15 m/s.")
        return self

def allocate(order):
    order.validate()
    r=random.Random(order.seed)
    kinds=[KINDS[i%len(KINDS)] for i in range(order.count)]
    r.shuffle(kinds)
    parts=[Part(f"part_{i+1:03d}_cube",k,r.random()<order.defect_rate) for i,k in enumerate(kinds)]
    return {name:parts[i::order.cells] for i,name in enumerate(CELL_NAMES[:order.cells])}

def fuse(observations, max_distance=.025, max_height_spread=.012):
    """Require two agreeing camera views, reject disagreement/ambiguous quality."""
    good=[o for o in observations if o is not None]
    if len({o["view"] for o in good})<2:
        raise ValueError("Need two distinct visible camera views.")
    for o in good:
        if o["kind"] not in KINDS or len(o["xyz"])!=3 or not all(math.isfinite(float(x)) for x in o["xyz"]):
            raise ValueError("Invalid observation.")
        expert_destination(float(o["height_m"]))
    if len({o["kind"] for o in good})!=1 or len({expert_destination(o["height_m"]) for o in good})!=1:
        raise ValueError("Camera class or depth inspection disagreement.")
    if any(math.dist(a["xyz"],b["xyz"])>max_distance for a in good for b in good):
        raise ValueError("Camera localization disagreement.")
    if max(o["height_m"] for o in good)-min(o["height_m"] for o in good)>max_height_spread:
        raise ValueError("Camera height disagreement.")
    xyz=[float(stats.median(o["xyz"][i] for o in good)) for i in range(3)]
    height=float(stats.median(o["height_m"] for o in good))
    if any(o.get("quality") and o["quality"]!=expert_destination(height) for o in good):
        raise ValueError("YOLO quality prediction disagrees with depth inspection.")
    # Axial orientation is periodic over pi, not 2*pi.
    s=sum(math.sin(2*o.get("yaw_rad",0)) for o in good)
    c=sum(math.cos(2*o.get("yaw_rad",0)) for o in good)
    return {"kind":good[0]["kind"],"xyz":xyz,"height_m":height,
            "yaw_rad":.5*math.atan2(s,c),"views":[o["view"] for o in good],
            "quality":expert_destination(height),
            "visible_pixels":sum(o.get("visible_pixels",0) for o in good),
            "observations":good}

def track_velocity(samples):
    """Least-squares slope in belt travel axis, time in simulation seconds."""
    if len(samples)<3: return None
    t=[float(s["t"]) for s in samples];y=[float(s["xyz"][1]) for s in samples]
    if not all(math.isfinite(x) for x in t+y) or any(b<=a for a,b in zip(t,t[1:])):
        raise ValueError("Invalid timestamps or position.")
    tm=stats.mean(t);ym=stats.mean(y)
    den=sum((x-tm)**2 for x in t)
    if den<1e-12: return None
    return sum((x-tm)*(v-ym) for x,v in zip(t,y))/den

def select_bin_target(observations):
    """Greedy reach/clearance heuristic among all observed parts; no hidden pose."""
    if not observations: raise ValueError("No visible bin part.")
    def score(item):
        name,o=item;xy=o["xyz"][:2]
        neighbor=min((math.dist(xy,b["xyz"][:2]) for n,b in observations.items() if n!=name),default=.2)
        return (neighbor>=.075,neighbor,-math.hypot(*xy),name)
    name,o=max(observations.items(),key=score)
    if not score((name,o))[0]: raise ValueError("No part with sufficient observed clearance.")
    return name

def maintenance(history,current):
    """Measured simulated motor-torque proxy; robust baseline + trend warning."""
    v=float(current)
    if not math.isfinite(v) or v<0: raise ValueError("Invalid motor effort")
    data=[float(x) for x in history if x is not None and math.isfinite(float(x)) and float(x)>=0]
    if len(data)<5:
        return {"status":"INSUFFICIENT_DATA","samples":len(data),"current_rms_torque_nm":v,
                "forecast_next":None,"warning":False}
    data=data[-30:]
    med=stats.median(data);mad=stats.median(abs(x-med) for x in data)
    threshold=med+max(3*1.4826*mad,.15*max(med,.1))
    series=(data+[v])[-8:]
    trend=(series[-1]-series[0])/max(1,len(series)-1)
    prediction=max(0.,v+trend)
    return {"status":"ANOMALY" if v>threshold else "TREND_WARNING" if prediction>threshold else "WITHIN_BASELINE",
            "samples":len(data),"current_rms_torque_nm":v,"baseline_median":med,
            "alert_threshold":threshold,"trend_per_cycle":trend,"forecast_next":prediction,
            "warning":max(v,prediction)>threshold}

def aggregate(order,results):
    requested=order.count
    rows=[r for cell in results for r in cell.get("rows",[])]
    names=[r.get("name") for r in rows]
    if len(set(names))!=len(names):raise ValueError("Duplicate part traceability IDs.")
    correct=[r for r in rows if r.get("verified") and r.get("actual_bin")==r.get("expected_bin") and r.get("kind")==r.get("predicted_kind")
             and (order.mode!="cnc" or (r.get("expected_bin")=="reject" or r.get("cnc_cycle_verified")))]
    inspected=[r for r in rows if r.get("decision") in ("accept","reject")]
    tp=sum(r.get("defect") and r["decision"]=="reject" for r in inspected)
    fn=sum(r.get("defect") and r["decision"]=="accept" for r in inspected)
    fp=sum(not r.get("defect") and r["decision"]=="reject" for r in inspected)
    return {"requested":requested,"reported_parts":len(rows),"inspected":len(inspected),
            "verified":sum(bool(r.get("verified")) for r in rows),"correct":len(correct),
            "task_success_rate":len(correct)/requested,"inspection_coverage":len(inspected)/requested,
            "accept":sum(r.get("verified") and r.get("actual_bin")=="accept" for r in rows),
            "reject":sum(r.get("verified") and r.get("actual_bin")=="reject" for r in rows),
            "defect_recall":tp/(tp+fn) if tp+fn else None,
            "defect_precision":tp/(tp+fp) if tp+fp else None,
            "cnc_cycles_verified":sum(bool(r.get("cnc_cycle_verified")) for r in rows),
            "contact_events":sum(c.get("contacts",0) for c in results),
            "failed_cells":sum(not c.get("success") for c in results),
            "success":len(correct)==requested and len(rows)==requested and len(results)==order.cells and all(c.get("success") and c.get("contacts",0)==0 for c in results)}
