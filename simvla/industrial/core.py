"""Dependency-free work orders, simulated PLC, quality decisions and KPIs."""
from __future__ import annotations
import json
import math
import os
import random
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

KINDS = ("bolt", "nut", "gear", "connector")
MISSION_NAMES = ("sort", "kit")
SORT_INSTRUCTION = "Inspect all parts and sort accepted and rejected components."
KIT_INSTRUCTION = "Prepare an assembly kit containing two bolts, two nuts, one gear and one connector."

def parse_instruction(text):
    # Intentionally limited, deterministic allow-listed grammar.
    import re
    normalized=re.sub(r"[^a-z0-9 ]","",text.lower()).strip()
    normalized=" ".join(normalized.split())
    mapping={
        "inspect all parts and sort accepted and rejected components":"sort",
        "sort all parts":"sort",
        "prepare an assembly kit containing two bolts two nuts one gear and one connector":"kit",
        "prepare an assembly kit":"kit",
    }
    if normalized not in mapping:
        raise ValueError("Unsupported instruction. Use one of the two documented production orders.")
    return mapping[normalized]

# Distinct colored training surrogates, not production material recognition.
COLORS = {"bolt": (0.18, .58, .90, 1), "nut": (.92, .68, .12, 1),
          "gear": (.22, .78, .36, 1), "connector": (.68, .25, .80, 1)}
NOMINAL_HEIGHT = .04
DEFECT_HEIGHT = .064
HEIGHT_THRESHOLD = .052
KIT = {"bolt": 2, "nut": 2, "gear": 1, "connector": 1}

def part_mesh(kind, height):
    """Closed low-poly render mesh. Physical collision uses a cylinder proxy."""
    if kind not in ("bolt","nut","gear") or not math.isfinite(height) or height<=0:
        raise ValueError("Invalid mesh type or height")
    n=24 if kind=="gear" else 6 if kind=="nut" else 12
    if kind=="gear":
        rings=[(-height/2,.024),(height/2,.024)]
    elif kind=="nut":
        rings=[(-height/2,.019),(height/2,.019)]
    else:
        rings=[(-height/2,.011),(height*.13,.011),(height*.13,.014),(height/2,.014)]
    vertices=[]
    for z,r in rings:
        for j in range(n):
            a=2*math.pi*j/n
            rr=r*(.78 if kind=="gear" and j%4 in (0,3) else 1.)
            vertices.append([rr*math.cos(a),rr*math.sin(a),z])
    indices=[]
    for r in range(len(rings)-1):
        for j in range(n):
            a=r*n+j; b=r*n+(j+1)%n; c=a+n; d=b+n
            indices.extend((a,b,d,a,d,c))
    bottom=len(vertices);vertices.append([0,0,rings[0][0]])
    top=len(vertices);vertices.append([0,0,rings[-1][0]])
    last=(len(rings)-1)*n
    for j in range(n):
        k=(j+1)%n
        indices.extend((bottom,k,j,top,last+j,last+k))
    return vertices,indices

@dataclass(frozen=True)
class Part:
    name: str
    kind: str
    defect: bool

def work_order(seed: int, count: int, mission: str = "sort", defect_rate: float = .25):
    if not 1 <= count <= 8 or not 0 <= defect_rate <= 1 or mission not in MISSION_NAMES:
        raise ValueError("Use 1–8 parts, a known mission and defect probability 0–1.")
    r = random.Random(seed)
    if mission == "kit":
        if count != 6:
            raise ValueError("The demo kit requires exactly six parts.")
        kinds = [k for k, n in KIT.items() for _ in range(n)]
        r.shuffle(kinds)
    else:
        kinds = [KINDS[i % len(KINDS)] for i in range(count)]
        r.shuffle(kinds)
    return [Part(f"part_{i+1:03d}_cube", kind, r.random() < defect_rate)
            for i, kind in enumerate(kinds)]

class PLC:
    """In-process state machine, not a hardware PLC or a safety controller."""
    allowed = {
        "IDLE": {"FEEDING", "STOPPED", "COMPLETE"},
        "FEEDING": {"INSPECTING", "FAULT", "STOPPED"},
        "INSPECTING": {"PICKING", "FAULT", "STOPPED"},
        "PICKING": {"VERIFYING", "FAULT", "STOPPED"},
        "VERIFYING": {"IDLE", "FAULT", "STOPPED"},
        "FAULT": set(), "STOPPED": set(), "COMPLETE": set(),
    }
    def __init__(self):
        self.state = "IDLE"
        self.history = ["IDLE"]
    def change(self, state):
        if state not in self.allowed[self.state]:
            raise RuntimeError(f"Invalid PLC state transition: {self.state} -> {state}")
        self.state = state
        self.history.append(state)

def expert_destination(height: float) -> str:
    if not math.isfinite(height) or not .018 <= height <= .09:
        raise ValueError("Unreliable part height; stop for inspection.")
    if abs(height - HEIGHT_THRESHOLD) < .003:
        raise ValueError("Height inside uncertainty band; stop for inspection.")
    return "reject" if height >= HEIGHT_THRESHOLD else "accept"

def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="."+path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=2, allow_nan=False)
            f.write("\n")
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def summarize(rows, requested, seconds, contacts=0):
    inspected = [r for r in rows if r.get("decision") in ("accept","reject")]
    placed = [r for r in rows if r.get("verified") is True]
    correct = [r for r in placed if r.get("actual_bin") == r.get("expected_bin")]
    tp = sum(r["decision"]=="reject" and r["defect"] for r in inspected)
    fn = sum(r["decision"]=="accept" and r["defect"] for r in inspected)
    fp = sum(r["decision"]=="reject" and not r["defect"] for r in inspected)
    return {
        "requested": requested, "inspected":len(inspected), "verified_placements":len(placed),
        "correctly_sorted":len(correct), "task_success_rate":len(correct)/requested if requested else None,
        "placement_rate":len(placed)/requested if requested else None,
        "classification_accuracy":sum(r.get("predicted_kind")==r["kind"] for r in inspected)/len(inspected) if inspected else None,
        "defect_recall":tp/(tp+fn) if tp+fn else None,
        "defect_precision":tp/(tp+fp) if tp+fp else None,
        "defective_requested":sum(bool(r.get("defect")) for r in rows),
        "defective_inspected":tp+fn,
        "inspection_coverage":len(inspected)/requested if requested else None,
        "unintended_contact_events":contacts,
        "elapsed_wall_seconds":round(seconds,3),
        "mean_verified_cycle_seconds":round(sum(r["cycle_seconds"] for r in placed)/len(placed),3) if placed else None,
        "correct_parts_per_minute_wall":round(60*len(correct)/seconds,2) if seconds>0 else None,
    }

def train_policy(reports):
    """High-level imitation of expert accept/reject decisions, not arm control."""
    items = []
    for report in reports:
        if report.get("policy_mode") != "expert":
            continue
        for row in report["results"]:
            if (row.get("verified") and row.get("actual_bin")==row.get("expected_bin")
                and row.get("height_m") is not None):
                items.append((int(report["seed"]), float(row["height_m"]), row["decision"]))
    seeds = sorted({x[0] for x in items})
    if len(seeds) < 3:
        raise ValueError("Need verified expert demonstrations from at least three distinct seeds.")
    cut=max(1, len(seeds)*2//3)
    train_seeds=set(seeds[:cut])
    train=[(h,d) for s,h,d in items if s in train_seeds]
    val=[(h,d) for s,h,d in items if s not in train_seeds]
    if {d for _,d in train} != {"accept","reject"} or not val:
        raise ValueError("Training needs both destinations and nonempty held-out demonstrations.")
    policy={"schema":1,"samples":train,"training_seeds":sorted(train_seeds)}
    metrics={"held_out_seeds":seeds[cut:],"training_examples":len(train),"validation_examples":len(val),
             "validation_accuracy":sum(predict_policy(policy,h)==d for h,d in val)/len(val)}
    return policy,metrics

def predict_policy(policy, height):
    expert_destination(height)  # still enforce the uncertainty/reliability guard
    samples = policy.get("samples", [])
    if policy.get("schema") != 1 or not samples:
        raise ValueError("Invalid or empty learned policy.")
    parsed=[]
    for h,d in samples:
        if not math.isfinite(float(h)) or d not in ("accept","reject"):
            raise ValueError("Invalid policy sample.")
        parsed.append((float(h),d))
    return min(parsed,key=lambda row: abs(row[0]-height))[1]

def make_row(part):
    return {**asdict(part), "expected_bin":"reject" if part.defect else "accept",
            "predicted_kind":None,"height_m":None,"decision":None,
            "verified":False,"actual_bin":None,"cycle_seconds":None,"message":"not attempted"}
