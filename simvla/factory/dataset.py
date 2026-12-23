"""Optional synthetic eight-class YOLO dataset generation and local training."""
import argparse
import json
from pathlib import Path
from collections import Counter
from simvla.industrial.core import KINDS, Part, atomic_json
from .core import LABELS

def generate(root,scenes):
    import cv2
    import numpy as np
    from simvla.config import SimConfig
    from .workcell import FactoryCell
    from .vision import VIEWS,mask_for
    root=root.resolve()
    if root.exists() and any(root.iterdir()):raise ValueError("Choose a new empty dataset directory.")
    counts={name:Counter() for name in ("train","val")}
    for i in range(scenes):
        label=LABELS[i%len(LABELS)]
        # Balanced per class, disjoint seeds; each scene's views stay in one split.
        group=i//len(LABELS)
        name="val" if group%5==4 or group==scenes//len(LABELS)-1 else "train"
        for d in ("images","labels"):(root/d/name).mkdir(parents=True,exist_ok=True)
        kind,quality=label.rsplit("_",1)
        env=FactoryCell(SimConfig(gui=False,camera_width=640,camera_height=480),10000+i,"conveyor",.10)
        try:
            env.connect()
            part=Part("sample_cube",kind,quality=="oversize")
            env.spawn_at(part,.43+env.rng.uniform(-.045,.045),env.rng.uniform(-.14,.12))
            for view in VIEWS:
                f=env.capture(view=view);mask=mask_for(f,env.bodies[part.name])
                y,x=np.where(mask)
                if len(x)<50:continue
                left,right,top,bottom=x.min(),x.max()+1,y.min(),y.max()+1
                stem=f"{i:05d}_{view}"
                if not cv2.imwrite(str(root/"images"/name/(stem+".png")),f.rgb[:,:,::-1].copy()):
                    raise RuntimeError("Image write failed.")
                box=((left+right)/2/f.width,(top+bottom)/2/f.height,(right-left)/f.width,(bottom-top)/f.height)
                (root/"labels"/name/(stem+".txt")).write_text(str(LABELS.index(label))+" "+" ".join(f"{v:.7f}" for v in box)+"\n",encoding="utf-8")
                counts[name][label]+=1
        finally:env.disconnect()
    if any(set(counts[s])!=set(LABELS) for s in counts):
        raise RuntimeError("A class is missing from train or validation; regenerate with more scenes.")
    # JSON is valid YAML, quoted path handles Windows spaces.
    yaml=root/"data.yaml"
    yaml.write_text(json.dumps({"path":str(root),"train":"images/train","val":"images/val",
                                "names":list(LABELS)},indent=2),encoding="utf-8")
    atomic_json(root/"dataset_report.json",{"synthetic_only":True,"scene_count":scenes,"images_by_class":counts,"split":"disjoint scene seeds"})
    print(f"Dataset: {yaml}\n{counts}")

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--generate",type=Path);p.add_argument("--scenes",type=int,default=40)
    p.add_argument("--data",type=Path);p.add_argument("--train",type=Path,help="Existing local YOLO .pt file or model architecture YAML.")
    p.add_argument("--validate",type=Path);p.add_argument("--epochs",type=int,default=20)
    p.add_argument("--device",default="cpu");p.add_argument("--output",type=Path,default=Path("reports/factory_yolo_metrics.json"))
    a=p.parse_args()
    if a.generate:
        if not 16<=a.scenes<=2000 or a.scenes%8:p.error("scenes must be a multiple of eight, 16–2000.")
        generate(a.generate,a.scenes)
    elif a.train or a.validate:
        from ultralytics import YOLO
        if not a.data or not a.data.is_file():p.error("Provide the generated --data data.yaml.")
        if a.train and a.validate:p.error("Choose train OR validate.")
        source=a.train or a.validate
        if not source.is_file():p.error("Provide a local model file; no automatic weights download.")
        model=YOLO(str(source))
        if a.train:
            if not 1<=a.epochs<=500:p.error("epochs must be 1–500.")
            run=model.train(data=str(a.data.resolve()),epochs=a.epochs,imgsz=640,device=a.device,
                            project="models/factory_yolo",name="train",workers=0)
            best=Path(run.save_dir)/"weights"/"best.pt"
            print(f"Training completed. Validate explicitly with --validate \"{best}\".")
        else:
            m=model.val(data=str(a.data.resolve()),split="val",device=a.device,workers=0)
            atomic_json(a.output,{"synthetic_only":True,"map50":float(m.box.map50),"map50_95":float(m.box.map),
                                  "precision":float(m.box.mp),"recall":float(m.box.mr),"weights":str(source)})
            print(a.output.read_text())
    else:p.error("Choose --generate, --train or --validate.")
if __name__=="__main__":cli()
