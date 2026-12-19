"""Supervised k-nearest-neighbour imitation of high-level pick/place ordering.

Training comes from camera-observed, independently verified simulator demos.
No learned joint torques; only chooses among user-approved pending goals.
"""
import json
import math
from pathlib import Path
from simvla.language.parser import COLORS, CONTAINER_COLORS

FEATURE_VERSION = 1
FEATURE_DIM = 12


def features(step, centers, destination_xy, robot_xy, pending_count):
    x,y,z = centers[step.object_color]
    dx,dy = destination_xy
    rx,ry = robot_xy
    values = [x,y,z, math.dist((x,y),(rx,ry)),math.dist((x,y),(dx,dy)),
              float(pending_count)/4]
    values += [float(step.object_color==c) for c in COLORS]
    values += [float(step.destination_color==c) for c in CONTAINER_COLORS]
    return values


def valid_features(values):
    return isinstance(values,list) and len(values)==FEATURE_DIM and all(
        type(v) in (int,float) and math.isfinite(v) and abs(v)<=10 for v in values)


def candidate_group(pairs, selected_id):
    return [{"step_id":step.step_id,"features":vector,"label":int(step.step_id==selected_id)}
            for step,vector in pairs]


def validate_groups(groups):
    if not isinstance(groups,list) or not groups:
        raise ValueError("No verified demonstration decisions available.")
    for group in groups:
        if not isinstance(group,list) or not 1<=len(group)<=4:
            raise ValueError("Invalid demonstration group.")
        if any(not isinstance(row,dict) or not valid_features(row.get("features"))
               or type(row.get("label")) is not int or row["label"] not in (0,1)
               or not isinstance(row.get("step_id"),str) for row in group):
            raise ValueError("Invalid imitation learning example.")
        if sum(row["label"] for row in group)!=1 or len({r["step_id"] for r in group})!=len(group):
            raise ValueError("Each demonstrated decision needs exactly one expert choice.")


def train(groups,k=5):
    validate_groups(groups)
    if type(k) is not int or not 1<=k<=25:
        raise ValueError("k must be 1–25.")
    # Single-candidate decisions are trivial, omit from actual training.
    samples=[{"features":r["features"],"label":r["label"]} for g in groups if len(g)>1 for r in g]
    if not samples or len({r["label"] for r in samples})<2:
        raise ValueError("Collect successful multi-cube demonstrations first.")
    return {"feature_version":FEATURE_VERSION,"algorithm":"knn_binary_expert_choice",
            "k":min(k,len(samples)),"samples":samples}


class LearnedOrdering:
    def __init__(self,model):
        if not isinstance(model,dict) or model.get("feature_version")!=FEATURE_VERSION or model.get("algorithm")!="knn_binary_expert_choice":
            raise ValueError("Model version/algorithm not supported.")
        self.samples=model.get("samples")
        self.k=model.get("k")
        if not isinstance(self.samples,list) or not self.samples or len(self.samples)>100000 or type(self.k) is not int or not 1<=self.k<=min(25,len(self.samples)):
            raise ValueError("Invalid trained model.")
        if any(not isinstance(r,dict) or not valid_features(r.get("features")) or type(r.get("label")) is not int or r["label"] not in (0,1) for r in self.samples):
            raise ValueError("Invalid trained model sample.")
    def score(self,vector):
        if not valid_features(vector):
            raise ValueError("Invalid observation features.")
        neighbors=sorted(((math.dist(vector,r["features"]),i,r["label"])
                          for i,r in enumerate(self.samples)))[:self.k]
        weights=[1/(d+.01) for d,_,_ in neighbors]
        return sum(w*item[2] for w,item in zip(weights,neighbors))/sum(weights)
    @classmethod
    def load(cls,path):
        p=Path(path)
        if p.stat().st_size>25_000_000:
            raise ValueError("Model file is too large.")
        return cls(json.loads(p.read_text(encoding="utf-8")))


def heldout_accuracy(model,groups):
    if not groups:
        return {"decisions":0,"correct":0,"accuracy":None}
    validate_groups(groups)
    policy=LearnedOrdering(model)
    nontrivial=[g for g in groups if len(g)>1]
    correct=sum(max(g,key=lambda r:policy.score(r["features"]))["label"] for g in nontrivial)
    return {"decisions":len(nontrivial),"correct":correct,
            "accuracy":correct/len(nontrivial) if nontrivial else None}
