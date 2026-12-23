"""Experimental conveyor release recovery, simulation only."""
from pathlib import Path
import os
import tempfile
import time

root = Path(__file__).resolve().parent
p = root / 'simvla/factory/workcell.py'
if not p.is_file() or p.is_symlink() or not (root/'run_factory.py').is_file():
    raise SystemExit('Save this script beside run_factory.py.')
raw = p.read_bytes()
s = raw.decode('utf-8').replace('\r\n', '\n')
marker = '# SIMVLA81_RELEASE_RECOVERY'
if marker in s:
    raise SystemExit('Update already installed.')
old = '''        if self._finger_contact(body):
            raise ManipulationError(f"Gripper remains in contact at release: {name}, {env.placement_diagnostics(name)}")
        collision=self._scene_collision(body)'''
new = '''        # SIMVLA81_RELEASE_RECOVERY
        # In conveyor mode, a stable held part may still touch an open finger.
        # Allow natural release, then verify separation after vertical retreat.
        if self._finger_contact(body) and env.mode != "conveyor":
            raise ManipulationError(f"Gripper remains in contact at release: {name}, {env.placement_diagnostics(name)}")
        if not ready_to_release():
            raise ManipulationError("Part unstable before release.")
        collision=self._scene_collision(body)'''
old2 = '''        self._move(ee,orn,body)
        if not env.wait_placement(name,check):'''
new2 = '''        self._move(ee,orn,body)
        if env.mode == "conveyor":
            if self._finger_contact(body):
                raise ManipulationError(f"Gripper remains in contact after retreat: {name}")
            collision=self._scene_collision(None)
            if collision is not None:
                raise ManipulationError(f"Collision after release: {collision}")
        if not env.wait_placement(name,check):'''
if s.count(old)!=1 or s.count(old2)!=1:
    raise SystemExit('Unexpected workcell version. No files changed. Send workcell.py for inspection.')
s=s.replace(old,new).replace(old2,new2)
compile(s,str(p),'exec')
backup=root/'simvla_update_backups'/('release81_'+str(time.time_ns()))/'workcell.py'
backup.parent.mkdir(parents=True)
backup.write_bytes(raw)
with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
    tmp=Path(f.name)
    f.write(s.encode('utf-8'))
try:
    if p.read_bytes()!=raw:
        raise SystemExit('Source changed during update. Cancelled.')
    os.replace(tmp,p)
finally:
    tmp.unlink(missing_ok=True)
print('Experimental SimVLA 8.1 conveyor release update installed.')
print('Backup:',backup)
print('Syntax check passed. Physics validation required.')
