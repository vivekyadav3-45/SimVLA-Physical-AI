import os,subprocess,sys
from pathlib import Path
base=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
if not (base/'run_native72.py').exists():base=base.parent
sys.exit(subprocess.call([str(base/'.venv/Scripts/python.exe'),str(base/'run_native72.py')],cwd=base,env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1')))
