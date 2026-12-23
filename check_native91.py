"""Offline regressions plus optional real PyBullet camera smoke test."""
import argparse
import base64
import json
import struct
import sys
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from native91_camera import Camera, VIEWS, read, write, png_rgb
from native91_core import args, Center
from native90_core import spec

class Check(unittest.TestCase):
    def test_png(self):
        rgb=bytes([255,0,0,0,255,0])
        data=png_rgb(2,1,rgb)
        self.assertEqual(data[:8],b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('!II',data[16:24]),(2,1))
        self.assertEqual(zlib.decompress(data[41:-16]),b'\0'+rgb)
    def test_file(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'frame.json'
            write(path,{'sequence':1})
            write(path,{'sequence':2})
            self.assertEqual(read(path),{'sequence':2})
            self.assertEqual(list(Path(d).iterdir()),[path])
    def test_render_schedule_and_terminal_views(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            write(root/'camera91.json',{'view':'Top','quality':'Fast'})
            camera=Camera(root,'cell_A')
            with patch.object(camera,'render') as render:
                camera.capture(None)
                camera.capture(None)
                self.assertEqual(render.call_count,1)
                self.assertEqual(render.call_args.args[1],'Top')
                camera.capture(None,'COMPLETE',force=True)
                self.assertEqual(render.call_count,5)
                self.assertEqual({call.args[1] for call in render.call_args_list[1:]},set(VIEWS))
                camera.capture(None,'COMPLETE',force=True)
                self.assertEqual(render.call_count,5)
    def test_off_and_camera_error(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            write(root/'camera91.json',{'view':'Top','quality':'Off'})
            camera=Camera(root,'cell_B')
            with patch.object(camera,'render',side_effect=RuntimeError('camera unavailable')) as render:
                camera.capture(None,'COMPLETE',force=True)
                render.assert_not_called()
                write(root/'camera91.json',{'view':'Top','quality':'Fast'})
                camera.capture(None,'COMPLETE',force=True)
                self.assertIn('camera unavailable',(root/'cell_B.camera_warning').read_text())
    def test_args(self):
        job=spec({'mode':'conveyor','count':8,'seed':42,'rate':50,'cells':2,'speed':.15,'adaptive':'Adaptive'})
        cmd=args(job,Path('session'))
        self.assertEqual(Path(cmd[2]).name,'run_native91.py')
        self.assertIn('--adaptive',cmd)
        self.assertNotIn('--gui',cmd)
        job['cells']=1
        self.assertIn('--gui',args(job,Path('session')))
    def test_center_start(self):
        import native90_core as base
        from unittest.mock import MagicMock
        with TemporaryDirectory() as d:
            root=Path(d)
            with patch.object(base,'DATA',root),patch.object(base.subprocess,'Popen') as launch:
                c=Center()
                c.native_window=False
                c.set_camera('Side','Smooth')
                c.action(dict(action='start',mode='conveyor',seed=42,count=4,rate=50,cells=1,speed=.15))
                cmd=launch.call_args.args[0]
                self.assertNotIn('--gui',cmd)
                self.assertEqual(read(c.folder/'camera91.json'),{'view':'Side','quality':'Smooth'})
                self.assertEqual(Path(cmd[2]).name,'run_native91.py')
                self.assertIs(base.args, __import__('native91_core').original_args)
                c.set_camera('Front','Fast')
                self.assertEqual(read(c.folder/'camera91.json'),{'view':'Front','quality':'Fast'})
    def test_worker_hook(self):
        from simvla import factory
        from native91_worker import run_cell
        import native91_worker
        class Base:
            def __init__(self):
                self.arm=True;self.bodies={'robot':1}
            def step(self,n):self.steps=n
            def twin(self,names,state,extra):return {'state':state}
        work=SimpleNamespace(FactoryCell=Base)
        def real(*args):
            env=work.FactoryCell()
            env.step(7)
            self.assertEqual(env.steps,7)
            self.assertEqual(env.twin([],'COMPLETE'),{'state':'COMPLETE'})
            return 'result'
        with TemporaryDirectory() as d:
            with patch.object(factory,'workcell',work,create=True),patch.object(native91_worker,'original_cell',real),patch.object(native91_worker,'Camera') as camera:
                self.assertEqual(run_cell('cell_A',[],None,None,d,{},False,0,Path(d)/'stop'),'result')
                self.assertEqual(camera.return_value.capture.call_count,2)
                self.assertIs(work.FactoryCell,Base)
    def test_camera_pixels(self):
        import numpy as np
        c=SimpleNamespace(computeViewMatrixFromYawPitchRoll=lambda *a:[],
                          computeProjectionMatrixFOV=lambda *a:[],
                          getCameraImage=lambda w,h,**kw:(w,h,np.zeros((h,w,4),dtype=np.uint8),None,None))
        env=SimpleNamespace(client=c,steps=48,config=SimpleNamespace(time_step=1/240))
        with TemporaryDirectory() as d:
            with patch.dict(sys.modules,{'pybullet':SimpleNamespace(ER_TINY_RENDERER=1,ER_NO_SEGMENTATION_MASK=2)}):
                Camera(d,'cell_A').render(env,'Orbit',5,4,'COMPLETE')
            frame=read(Path(d)/'cell_A.Orbit.render91.json')
            self.assertEqual(frame['sim_time_s'],.2)
            self.assertEqual(frame['state'],'COMPLETE')
            self.assertTrue(base64.b64decode(frame['png']).startswith(b'\x89PNG'))
    def test_import_gui(self):
        import run_native91
        self.assertTrue(issubclass(run_native91.Desk,run_native91.old.Desk))

def smoke():
    import pybullet as p, pybullet_data
    from pybullet_utils.bullet_client import BulletClient
    c=BulletClient(connection_mode=p.DIRECT)
    try:
        c.setAdditionalSearchPath(pybullet_data.getDataPath())
        c.loadURDF('plane.urdf',[0,0,-.7])
        c.loadURDF('franka_panda/panda.urdf',useFixedBase=True)
        with TemporaryDirectory() as d:
            env=SimpleNamespace(client=c,steps=1,config=SimpleNamespace(time_step=1/240))
            camera=Camera(d,'cell_A')
            for view in VIEWS:
                camera.render(env,view,400,300,'COMPLETE')
                result=read(Path(d)/('cell_A.'+view+'.render91.json'))
                assert len(result['png'])>1000
        print('Real DIRECT Panda camera checks passed for all four views.')
    finally:
        c.disconnect()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--physics',action='store_true')
    a=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Check))
    if not result.wasSuccessful():sys.exit(1)
    if a.physics:smoke()
