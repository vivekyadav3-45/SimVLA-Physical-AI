import unittest, threading, time, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from coord100 import Task,Zone,choose,joint_samples
from native100_camera import Camera,Latest,VIEWS,read,write
from native100_core import args,Center
from native90_core import spec

class Checks(unittest.TestCase):
    def test_zone(self):
        z=Zone();z.acquire('A')
        self.assertRaises(RuntimeError,z.acquire,'B')
        self.assertRaises(RuntimeError,z.release,'B')
        z.release('A');z.acquire('B');self.assertEqual(z.owner,'B')
    def test_schedule_updates(self):
        tasks=[Task('a',(0,0,0),()),Task('b',(0,0,0),())]
        t,r=choose(tasks,['A','B'],{},{});self.assertEqual((t.name,r),('a','A'))
        t,r=choose(tasks[1:],['A','B'],{'A':1},{'A':[2.]});self.assertEqual(r,'B')
        t,r=choose(tasks,['A','B'],{'A':2,'B':2},{'A':[.5],'B':[2.]});self.assertEqual(r,'A')
        t,r=choose([Task('fixed',(0,0,0),(),('B',))],['A','B'],{},{});self.assertEqual(r,'B')
    def test_joint_samples(self):
        r=joint_samples([0,1],[1,-1]);self.assertEqual(r[0],[0,1]);self.assertEqual(r[-1],[1,-1])
        self.assertLessEqual(max(abs(a-b) for x,y in zip(r,r[1:]) for a,b in zip(x,y)),.060001)
        self.assertRaises(ValueError,joint_samples,[0],[float('nan')])
    def test_latest_queue(self):
        entered=threading.Event();release=threading.Event();seen=[]
        def consume(item):
            if item==1:entered.set();release.wait()
            seen.append(item)
        q=Latest(consume,self.fail)
        try:
            q.submit(1);self.assertTrue(entered.wait(10))
            q.submit(2);q.submit(3);self.assertEqual(q.dropped,1)
        finally:release.set();q.finish()
        self.assertEqual(seen,[1,3])
    def test_camera_final_all_views(self):
        with TemporaryDirectory() as d:
            folder=Path(d);write(folder/'camera91.json',{'view':'Top','quality':'Fast'})
            cam=Camera(folder,'cell_A')
            env=SimpleNamespace(steps=48,config=SimpleNamespace(time_step=1/240))
            def take(env,v,w,h,state):
                return dict(view=v,width=2,height=1,state=state),bytes([1,2,3,4,5,6])
            try:
                # Control monotonic time independently of disk/CPU scheduling.
                # On Windows, a slow stats write can legitimately exceed 90 ms.
                clock=[time.monotonic()]
                with patch('native100_camera.time.monotonic',side_effect=lambda:clock[0]), patch.object(cam,'take',side_effect=take) as mock:
                    cam.capture(env)
                    time.sleep(.12)  # a slow host must not change the fake clock
                    cam.capture(env)
                    self.assertEqual(mock.call_count,1)
                    clock[0]+=1.
                    cam.capture(env)
                    self.assertEqual(mock.call_count,2)
                    cam.capture(env,'COMPLETE',True)
                    self.assertEqual(mock.call_count,6)
                    cam.capture(env,'COMPLETE',True);self.assertEqual(mock.call_count,6)
                for v in VIEWS:
                    self.assertEqual(read(folder/f'cell_A.{v}.render91.json')['state'],'COMPLETE')
            finally:cam.close()
    def test_off(self):
        with TemporaryDirectory() as d:
            write(Path(d)/'camera91.json',{'view':'Top','quality':'Off'})
            cam=Camera(d,'cell_A')
            try:
                with patch.object(cam,'take') as take:
                    cam.capture(None);cam.capture(None,'COMPLETE',True);take.assert_not_called()
            finally:cam.close()
    def test_worker_args(self):
        job=spec(dict(mode='conveyor',count=8,seed=42,rate=50,cells=2,speed=.15,adaptive='Adaptive'))
        cmd=args(job,Path('session'));self.assertIn('--adaptive',cmd);self.assertNotIn('--gui',cmd)
        self.assertEqual(Path(cmd[2]).name,'run_native100.py')
    def test_center(self):
        import native90_core as base
        with TemporaryDirectory() as d:
            with patch.object(base,'DATA',Path(d)),patch.object(base.subprocess,'Popen') as launch:
                c=Center();c.native_window=False;c.set_camera('Side','Detail')
                c.action(dict(action='start',mode='conveyor',seed=42,count=4,rate=50,cells=1,speed=.15))
                self.assertNotIn('--gui',launch.call_args.args[0]);self.assertEqual(read(c.folder/'camera91.json')['quality'],'Detail')
    def test_worker_layer(self):
        import native100_worker as worker
        from simvla import factory
        class Base:
            def __init__(self):self.arm=True;self.bodies={'robot':1}
            def step(self,n):self.n=n
            def twin(self,ns,state,extra):return {'state':state}
        work=SimpleNamespace(FactoryCell=Base)
        def engine(*a):
            obj=work.FactoryCell();obj.step(5);self.assertEqual(obj.n,5)
            return obj.twin([],'COMPLETE')
        with TemporaryDirectory() as d:
            with patch.object(factory,'workcell',work,create=True),patch.object(worker,'original_cell',engine),patch.object(worker,'Camera') as camera:
                self.assertEqual(worker.run_cell('cell_A',[],None,None,d,{},False,0,Path(d)/'stop'),{'state':'COMPLETE'})
                self.assertEqual(camera.return_value.capture.call_count,2)
                camera.return_value.close.assert_called_once();self.assertIs(work.FactoryCell,Base)
    def test_gui_import(self):
        import run_native100,shared100
        self.assertTrue(hasattr(run_native100.Desk,'launch_lab'))
        self.assertEqual(len(shared100.BASES),2)

if __name__=='__main__':unittest.main(verbosity=2)
