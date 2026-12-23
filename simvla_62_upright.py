"""Conveyor-only experiment for SimVLA 6.2. Run beside run_factory.py."""
from pathlib import Path
import os, tempfile, time
root=Path(__file__).resolve().parent
p=root/'simvla/factory/workcell.py'
if not (root/'run_factory.py').exists() or not p.is_file() or p.is_symlink():
    raise SystemExit('Save beside run_factory.py.')
if '1 if order.mode == "conveyor" else 2' not in (p.parent/'runner.py').read_text(encoding='utf8'):
    raise SystemExit('Sequential feed patch required first.')
raw=p.read_bytes()
s=raw.decode('utf8').replace('\r\n','\n')
if 'index_friction' in s:
    raise SystemExit('Already installed.')
def change(a,b):
    global s
    if s.count(a)!=1: raise SystemExit('Unexpected workcell version. No changes made.')
    s=s.replace(a,b)
change('        try:\n            leader=None','''        # Velocity indexing over a static table. Remove opposing sliding
        # friction only during commanded feed, then restore before pickup.
        index_friction={}
        try:
            if self.mode=="conveyor":
                for n in parts:
                    uid=self.bodies[n]
                    index_friction[uid]=c.getDynamicsInfo(uid,-1)[1]
                    c.changeDynamics(uid,-1,lateralFriction=0.)
            leader=None''')
change('            self.feeding=False;self.active_station="BELT_STOPPED"','''            for uid,mu in index_friction.items():
                c.changeDynamics(uid,-1,lateralFriction=mu)
            self.feeding=False;self.active_station="BELT_STOPPED"''')
change('        return leader,tracks','''        if self.mode=="conveyor":
            # Simulation pose interlock only. Quality still comes from vision.
            q=c.getBasePositionAndOrientation(self.bodies[leader])[1]
            up=c.getMatrixFromQuaternion(q)[8]
            if not up>=math.cos(math.radians(8)):
                raise RuntimeError(f"Part tilted before inspection: {leader}, up={up:.4f}")
        return leader,tracks''')
change('        if self._finger_contact(body):\n            raise ManipulationError("Gripper remains in contact at release.")','''        if env.mode=="conveyor" and self._finger_contact(body):
            for _ in range(60):
                env.step(1)
                if not self._finger_contact(body): break
            if not ready_to_release():
                raise ManipulationError("Part unstable during finger clearance check.")
        if self._finger_contact(body):
            raise ManipulationError(f"Gripper remains in contact at release: {name}, {env.placement_diagnostics(name)}")''')
compile(s,str(p),'exec')
backup=root/'simvla_update_backups'/('upright_'+str(time.time_ns()))/'workcell.py'
backup.parent.mkdir(parents=True)
backup.write_bytes(raw)
with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
    tmp=Path(f.name)
    f.write(s.encode())
try:
    if p.read_bytes()!=raw: raise SystemExit('Workcell changed. Cancelled.')
    os.replace(tmp,p)
finally:
    tmp.unlink(missing_ok=True)
print('Upright feed patch installed. Backup:',backup)
