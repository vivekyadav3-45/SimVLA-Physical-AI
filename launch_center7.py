"""Optional relocatable Windows launcher, requires the project beside it."""
from pathlib import Path
import sys, subprocess, os
root=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
if not (root/'run_control_center.py').exists():root=root.parent
subprocess.run([str(root/'.venv/Scripts/python.exe'),str(root/'run_control_center.py'),*sys.argv[1:]],cwd=root,check=True,env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'))
