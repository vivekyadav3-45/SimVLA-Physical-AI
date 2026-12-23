"""Publish only reviewed release files on a fresh branch, never overwrite main."""
from pathlib import Path
import sys,subprocess,tempfile,shutil
ROOT=Path(__file__).resolve().parent
URL='https://github.com/vivekyadav3-45/SimVLA-Physical-AI.git'
BRANCH='simvla-native-7-2'
def git(folder,*args):
    return subprocess.check_output(['git','-C',str(folder),*args],text=True).strip()
def prepare(dest):
    files=['Build_Native72.cmd', 'Build_SimVLA_7.cmd', 'GUIDE_CENTER7.md', 'NATIVE72.md', 'README_FACTORY.md', 'README_INDUSTRIAL.md', 'SimVLA72Launcher.py', 'Start_Native72.cmd', 'Start_SimVLA_7.cmd', 'Start_Studio71.cmd', 'Validate_Native72.cmd', 'check_center7.py', 'check_native72.py', 'control7.html', 'launch_center7.py', 'native72_core.py', 'native72_worker.py', 'run_control_center.py', 'run_factory.py', 'run_industrial.py', 'run_native72.py', 'run_studio71.py', 'simvla/factory/__init__.py', 'simvla/factory/core.py', 'simvla/factory/dashboard.py', 'simvla/factory/dataset.py', 'simvla/factory/mes.py', 'simvla/factory/placement.py', 'simvla/factory/runner.py', 'simvla/factory/vision.py', 'simvla/factory/workcell.py', 'simvla/industrial/__init__.py', 'simvla/industrial/core.py', 'simvla/industrial/dashboard.py', 'simvla/industrial/dataset.py', 'simvla/industrial/opcua_bridge.py', 'simvla/industrial/ros2_bridge.py', 'simvla/industrial/runner.py', 'simvla/industrial/workcell.py', 'simvla7_worker.py', 'studio71.html', 'studio71_worker.py', 'tests/test_factory_phase40.py', 'tests/test_factory_placement_fix.py', 'tests/test_factory_settling_fix.py', 'tests/test_industrial_phase30.py', 'validate_native72.py']
    for n in files:
        src=ROOT/n
        target=dest/n
        if src.is_symlink() or not src.resolve().is_relative_to(ROOT) or not target.resolve().is_relative_to(dest) or target.is_symlink():
            raise ValueError('Unexpected path '+n)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,target)
    req=dest/'requirements.txt'
    if req.is_symlink():raise ValueError('Invalid requirements path')
    if 'pillow' not in req.read_text().lower():
        with req.open('a') as f:f.write('\nPillow>=10\n')
    readme=dest/'README.md'
    if readme.is_symlink():raise ValueError('Invalid README path')
    body=readme.read_text(encoding='utf-8')
    if 'NATIVE72.md' not in body:readme.write_text('## SimVLA 7.2 desktop simulation\n\n[Setup, controls and validation](NATIVE72.md) · Python 3.11 · PyBullet · Tkinter\n\n'+body,encoding='utf8')
    git(dest,'add','--',*files,'README.md','requirements.txt')
    subprocess.run([sys.executable,'check_native72.py'],cwd=dest,check=True)
    for name in ['industrial_phase30','factory_phase40','factory_placement_fix','factory_settling_fix']:
        subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_'+name+'.py'],cwd=dest,check=True)
    print(git(dest,'diff','--cached','--stat'))
if __name__=='__main__':
    clone=ROOT.parent/'SimVLA_GitHub'
    for flags in [[],['--push']]:
        if git(clone,'remote','get-url',*flags,'origin').removesuffix('.git')!=URL.removesuffix('.git'):
            sys.exit('Check the origin of SimVLA_GitHub.')
    git(clone,'fetch','origin','main')
    target=Path(tempfile.mkdtemp(prefix='SimVLA72_'))/'release'
    print('Release worktree:',target,flush=True)
    git(clone,'worktree','add','--detach',str(target),'FETCH_HEAD')
    prepare(target)
    if '--push' in sys.argv:
        if git(target,'ls-remote','--heads','origin',BRANCH):sys.exit('Release branch already exists. No push.')
        git(target,'commit','-m','Add native SimVLA desktop, factory simulation and validation suite')
        git(target,'push','origin','HEAD:refs/heads/'+BRANCH)
        if git(target,'ls-remote','--heads','origin',BRANCH).split()[0]!=git(target,'rev-parse','HEAD'):sys.exit('Remote verification failed.')
        print('Published https://github.com/vivekyadav3-45/SimVLA-Physical-AI/tree/'+BRANCH)
    else:print('Preview only. Use --push to publish the release branch.')
