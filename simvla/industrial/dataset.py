"""Generate labeled synthetic RGB images for YOLO and optionally train locally."""
import argparse
import json
from pathlib import Path
import random
from .core import KINDS, Part, atomic_json

def export(output,train_count,val_count,seed):
    import cv2
    import numpy as np
    from simvla.config import SimConfig
    from .workcell import Workcell
    output=Path(output).resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("Dataset directory is not empty. Use a new --output to avoid mixing splits.")
    failures=[];split_counts={}
    for split,n,offset in (("train",train_count,0),("val",val_count,100000)):
        image_dir=output/"images"/split;label_dir=output/"labels"/split
        image_dir.mkdir(parents=True,exist_ok=True);label_dir.mkdir(parents=True,exist_ok=True)
        saved=0
        for i in range(n):
            scene_seed=seed+offset+i
            kind=KINDS[i%len(KINDS)]
            defect=random.Random(scene_seed).random()<.5
            part=Part("dataset_part_cube",kind,defect)
            try:
                with Workcell(SimConfig(gui=False,camera_width=640,camera_height=480),scene_seed) as env:
                    env.spawn(part);env.index(part.name)
                    obs,frame,mask=env.inspect(part.name)
                    ys,xs=np.where(mask)
                    x1,x2,y1,y2=int(xs.min()),int(xs.max()+1),int(ys.min()),int(ys.max()+1)
                    name=f"s{scene_seed}"
                    if not cv2.imwrite(str(image_dir/(name+".png")),frame.rgb[:,:,::-1]):
                        raise OSError("Image write failed")
                    label=f"{KINDS.index(kind)} {(x1+x2)/(2*frame.width):.6f} {(y1+y2)/(2*frame.height):.6f} {(x2-x1)/frame.width:.6f} {(y2-y1)/frame.height:.6f}\n"
                    (label_dir/(name+".txt")).write_text(label,encoding="utf-8")
                    saved+=1
            except Exception as exc:
                failures.append({"split":split,"seed":scene_seed,"error":str(exc)})
                # Do not leave an unlabelled file in the dataset.
                (image_dir/(f"s{scene_seed}.png")).unlink(missing_ok=True)
                (label_dir/(f"s{scene_seed}.txt")).unlink(missing_ok=True)
        split_counts[split]=saved
    # JSON string quoting is valid YAML and handles Windows paths/spaces.
    metadata="path: "+json.dumps(output.as_posix())+"\ntrain: images/train\nval: images/val\nnames:\n"
    metadata+="".join(f"  {i}: {name}\n" for i,name in enumerate(KINDS))
    (output/"data.yaml").write_text(metadata,encoding="utf-8")
    atomic_json(output/"generation_report.json",{"split_counts":split_counts,"failures":failures,"synthetic_only":True})
    for split in ("train","val"):
        classes={f.read_text().split()[0] for f in (output/"labels"/split).glob("*.txt")}
        if classes!={str(i) for i in range(len(KINDS))}:
            raise RuntimeError(f"{split} split is missing classes. Check generation_report.json.")
    print("Dataset generated:",split_counts,"failed:",len(failures),"at",output)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    gen=sub.add_parser("generate");gen.add_argument("--output",type=Path,default=Path("datasets/industrial"))
    gen.add_argument("--train",type=int,default=40);gen.add_argument("--val",type=int,default=16)
    gen.add_argument("--seed",type=int,default=1000)
    train=sub.add_parser("train");train.add_argument("--data",type=Path,required=True)
    train.add_argument("--model",type=Path,required=True,help="Existing local YOLO .pt weights or architecture .yaml")
    train.add_argument("--epochs",type=int,default=20);train.add_argument("--device",default="cpu")
    args=parser.parse_args()
    if args.cmd=="generate":
        if not 4<=args.train<=1000 or not 4<=args.val<=1000: parser.error("4–1000 samples in each split")
        export(args.output,args.train,args.val,args.seed)
    else:
        if not args.data.is_file() or not args.model.is_file(): parser.error("Use existing local dataset and model paths")
        from ultralytics import YOLO
        model=YOLO(str(args.model))
        model.train(data=str(args.data.resolve()),epochs=args.epochs,imgsz=640,device=args.device,
                    project="runs/industrial_yolo",name="train",exist_ok=False)
        print("Inspect runs/industrial_yolo for actual metrics and best.pt.")
if __name__=="__main__":main()
