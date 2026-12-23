"""9.1 launcher uses the original Center and training/report history."""
from pathlib import Path
import native90_core as base
from native91_camera import write

ROOT=Path(__file__).resolve().parent
original_args=base.args

def args(job,folder):
    cmd=original_args(job,folder)
    cmd[2]=str(ROOT/'run_native91.py')
    return cmd

class Center(base.Center):
    def __init__(self):
        super().__init__()
        self.camera={'view':'Orbit','quality':'Fast'}
        self.native_window=True
    def tick(self):
        # The original Center owns all queue and state transitions.
        # Write camera settings BEFORE process launch to prevent a startup race.
        def launch_args(job,folder):
            write(folder/'camera91.json',self.camera)
            cmd=args(job,folder)
            if not self.native_window and '--gui' in cmd:
                cmd.remove('--gui')
            return cmd
        old=base.args
        base.args=launch_args
        try:
            super().tick()
        finally:
            base.args=old
    def set_camera(self,view,quality):
        from native91_camera import VIEWS, QUALITY
        if view not in VIEWS or quality not in QUALITY:
            raise ValueError('Invalid camera settings')
        self.camera=dict(view=view,quality=quality)
        if self.folder and self.proc:
            write(self.folder/'camera91.json',self.camera)
