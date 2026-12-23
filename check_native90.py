import unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from ops90 import *
from native90_core import spec,args
from simvla.factory.core import Order,allocate
from simvla.advanced.obstacles import Box,plan_route
class Checks(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(parse('sort 8 parts with 50% defects on 2 arms at 0.12 m/s')['speed'],'0.12')
        self.assertEqual(parse('bin pick 4 parts')['mode'],'bin')
        self.assertEqual(parse('machine 2 parts')['mode'],'cnc')
        for t in ['sort 9 parts','sort 1 part on 2 arms','sort 2 parts at 0.3 m/s']:
            self.assertRaises(ValueError,parse,t)
    def test_cli(self):
        d=spec(dict(parse('sort 8 parts on 2 arms'),seed=42,adaptive='Adaptive'))
        self.assertIn('--adaptive',args(d,Path('test')))
        self.assertNotIn('--gui',args(d,Path('test')))
        d['adaptive']=False;self.assertNotIn('--adaptive',args(d,Path('test')))
    def test_training(self):
        row=dict(mode='conveyor',kind='nut',decision='accept',slot=0,verified=True,cycle_seconds=2,cell='cell_A')
        with TemporaryDirectory() as d:
            atomic(Path(d)/'run'/'cell_A.dataset.json',[row]*4)
            p=train(records(d))
        self.assertEqual(p['counts']['conveyor|nut|accept|0'],[4,4])
        self.assertEqual(p['cycle_medians']['cell_A'],2)
    def test_selection(self):
        p={'counts':{'conveyor|nut|accept|0':[0,4],'conveyor|nut|accept|1':[4,4]}}
        obs={'kind':'nut','quality':'accept'}
        slot=[(0,0),(.064,0)]
        def sel(boxes,adaptive):return select_slot(slot,(0,0),boxes,0,'conveyor',obs,p,adaptive)[0]
        self.assertEqual(sel([],False),0)
        self.assertEqual(sel([],True),1)
        self.assertEqual(sel([((.06,-.01),(.07,.01))],True),0)
        self.assertRaises(RuntimeError,sel,[((-.1,-.1),(.1,.1))],True)
    def test_balance(self):
        a=allocate(Order(count=8,cells=2))
        p={'cycle_medians':{'cell_A':1,'cell_B':5}}
        self.assertEqual(allocate_balanced(a,p,False),a)
        b=allocate_balanced(a,p,True)
        self.assertEqual([len(v) for v in b.values()],[5,3])
        self.assertEqual(sorted(q.name for v in a.values() for q in v),sorted(q.name for v in b.values() for q in v))
    def test_grasp(self):
        obs={'kind':'connector','xyz':[.43,0,.03],'yaw_rad':.5,'views':['primary','front']}
        c=grasp_candidates(obs)
        self.assertAlmostEqual(c[0]['xyz'][2],.032)
        self.assertAlmostEqual(c[1]['xyz'][2],.03)
        self.assertEqual(c[0]['yaw_rad'],.5)
        self.assertRaises(ValueError,grasp_candidates,dict(obs,views=['primary']))
    def test_collision_route(self):
        box=Box('wall',(.4,-.05,.0),(.5,.05,.1))
        route=plan_route((.3,0,.05),(.6,0,.05),[box])
        self.assertGreater(len(route),1)
        self.assertIsNone(plan_route((.3,0,.05),(.45,0,.05),[box]))
    def test_worker_integration(self):
        # Execute process-local worker hooks with a fake physics controller.
        from unittest.mock import patch
        import sys
        from simvla import factory
        from simvla.factory import runner,vision
        from native90_worker import run_cell
        class ManipulationError(RuntimeError):pass
        class Base:pass
        obs=dict(kind='nut',quality='accept',xyz=[.43,0,.02],yaw_rad=0.,views=['primary','front'],height_m=.04)
        class Arm:
            def open_gripper(self):pass
            def wait_for_gripper(self):return True
            def ee_pose(self):return ([.43,0,.04],[0,0,0,1])
        class Controller:
            def __init__(self,env):
                self.env=env;self.arm=Arm();self.held_body=None;self._active_constraint=None;self.n=0
            def _scene_collision(self,body):return None
            def _move(self,*args):return None
            def _pick(self,name,obs):
                self.n+=1
                if self.n==1:raise ManipulationError('Grasp contact not confirmed.')
                return 1,[0,0,0,1]
            def transfer(self,name,obs,dest,slot):return self._pick(name,obs)
        env=SimpleNamespace(bodies={'p_cube':1},feeding=False,step=lambda n:None,client=None)
        work=SimpleNamespace(FactoryCell=Base,FactoryController=Controller,SLOTS=[(0,0)],TRAYS={'accept':(.69,.25)})
        def original_cell(*args):
            c=work.FactoryController(env)
            c.transfer('p_cube',obs,'accept',0)
            return {'rows':[dict(name='p_cube',predicted_kind='nut',kind='nut',decision='accept',verified=True,actual_bin='accept',expected_bin='accept')]}
        with TemporaryDirectory() as d:
            folder=Path(d)
            with patch.object(factory,'workcell',work,create=True),patch.object(runner,'_original_cell',original_cell,create=True),patch.object(vision,'inspect_many',lambda *a,**k:({'p_cube':obs},{})),patch.dict(sys.modules,{'simvla.manipulation.controller':SimpleNamespace(ManipulationError=ManipulationError)}):
                result=run_cell('cell_A',[SimpleNamespace(name='p_cube')],Order(count=1),None,folder,{},False,0,folder/'stop')
            action=result['rows'][0]['intelligence90']
            self.assertEqual(len(action['attempts']),2)
            self.assertEqual(action['attempts'][-1]['status'],'contact confirmed')
            self.assertTrue(read_json(folder/'cell_A.dataset.json')[0]['verified'])
            self.assertIs(work.FactoryController,Controller)
    def test_worker_syntax(self):
        compile(Path(__file__).with_name('native90_worker.py').read_text(encoding='utf8'),'worker','exec')
if __name__=='__main__':unittest.main(verbosity=2)
