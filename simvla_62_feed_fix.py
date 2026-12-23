"""SimVLA 6.2 simulation: serialize conveyor admission only."""
from pathlib import Path
import os
import tempfile
import shutil
import time

root = Path(__file__).resolve().parent
path = root / 'simvla/factory/runner.py'
if not (root/'run_factory.py').is_file() or not path.is_file() or path.is_symlink():
    raise SystemExit('Place this file beside run_factory.py. No changes made.')
old = path.read_bytes()
before = b'while pending and len(queue)<2:'
after = b'while pending and len(queue) < (1 if order.mode == "conveyor" else 2):'
if after in old:
    raise SystemExit('Sequential conveyor feed already installed.')
if old.count(before)!=1 or b'"version":"6.2"' not in old or b'queue.remove(active)' not in old:
    raise SystemExit('Unexpected runner version. No changes made.')
new = old.replace(before, after)
compile(new,str(path),'exec')
backup = root/'simvla_update_backups'/('feed_'+str(time.time_ns()))/'runner.py'
backup.parent.mkdir(parents=True)
shutil.copy2(path,backup)
with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
    tmp = Path(f.name)
    f.write(new)
try:
    if backup.read_bytes()!=old or path.read_bytes()!=old:
        raise SystemExit('Runner changed during backup. Update cancelled.')
    os.replace(tmp,path)
finally:
    tmp.unlink(missing_ok=True)
print('Sequential conveyor feed installed. Backup:',backup)
