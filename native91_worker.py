"""Wrap 9.0 workers with a camera-only subclass. No physics source edits."""
from native90_worker import run_cell as original_cell
import native90_worker
from native91_camera import Camera, FINAL

def run_cell(*args):
    from simvla.factory import workcell
    cell,parts,order,weights,folder,history,gui,hold,stop=args
    base=workcell.FactoryCell
    camera=Camera(folder,cell)
    class CameraCell(base):
        def step(self,n=1):
            super().step(n)
            if getattr(self,'arm',None) is not None and 'robot' in self.bodies:
                camera.capture(self)
        def twin(self,part_names,state,extra=None):
            result=super().twin(part_names,state,extra)
            if state in FINAL:
                camera.capture(self,state,force=True)
            return result
    workcell.FactoryCell=CameraCell
    try:
        return original_cell(*args)
    finally:
        workcell.FactoryCell=base

def main():
    native90_worker.run_cell=run_cell
    try:
        return native90_worker.main()
    finally:
        native90_worker.run_cell=original_cell
