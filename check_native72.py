import unittest,tempfile,sys,os,time,json
from pathlib import Path
from unittest.mock import patch,MagicMock
import native72_core as ui
class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch=patch.object(ui,'DATA',Path(self.tmp.name))
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.c=ui.Center()
        self.d=dict(mode='conveyor',seed=42,count=4,cells=1,rate=50,speed=.10)
    def test_valid(self):
        self.assertEqual(ui.spec(self.d),self.d)
    def test_limit(self):
        with self.assertRaises(ValueError):ui.spec(dict(self.d,count=9))
    def test_cells(self):
        with self.assertRaises(ValueError):ui.spec(dict(self.d,cells=2,count=1))
    def test_presets(self):
        self.c.action(dict(self.d,action='save',name='test'))
        self.assertEqual(ui.Center().presets['test'],self.d)
    def test_delay(self):
        self.c.action(dict(self.d,action='enqueue',delay=5))
        self.assertFalse(self.c.proc)
        self.c.action(dict(action='clear'))
        self.assertFalse(self.c.queue)
    @patch('subprocess.Popen')
    def test_controls(self,p):
        p.return_value.poll.return_value=None
        self.c.action(dict(self.d,action='start'))
        self.c.action(dict(action='pause'))
        self.assertTrue((self.c.folder/'pause').exists())
        self.c.action(dict(action='resume'))
        self.assertFalse((self.c.folder/'pause').exists())
        self.c.action(dict(action='stop'))
        self.assertTrue((self.c.folder/'stop.request').exists())
        p.return_value.poll.return_value=1
        self.c.tick()
        self.assertTrue(self.c.held)
    def test_invalid_view(self):
        with self.assertRaises(ValueError):self.c.action(dict(action='view',camera='bad'))
    def test_camera(self):
        self.c.action(dict(action='view',camera='Top',pace='Fast',boxes=False))
        self.assertEqual(self.c.snapshot('cell_A')['config']['camera'],'Top')
    def test_routes(self):
        self.assertIn('--gui',ui.args(self.d,ui.DATA))
        self.assertNotIn('--gui',ui.args(dict(self.d,cells=2),ui.DATA))
    def test_csv(self):
        from run_native72 import export_csv
        f=ui.DATA/'out.csv'
        export_csv({'cells':[{'cell':'cell_A','rows':[{'name':'part_001','message':'=anything'}]}]},f)
        self.assertIn("'=anything",f.read_text(encoding='utf-8-sig'))
    def test_history(self):
        from simvla.factory.mes import MES
        from simvla.factory.core import Order,allocate
        with patch.object(ui,'DB',ui.DATA/'test.sqlite'):
            with MES(ui.DB) as m:
                o=Order()
                key=m.start(o,allocate(o))
                m.abort(key,'test')
            self.assertEqual(ui.history()[0]['status'],'ABORTED')
    def test_queue_success(self):
        with patch('subprocess.Popen') as p:
            p.return_value.poll.return_value=None
            self.c.action(dict(self.d,action='start'))
            self.c.action(dict(self.d,action='enqueue'))
            ui.write(self.c.folder/'report.json',{'state':'COMPLETE'})
            p.return_value.poll.return_value=0
            self.c.tick()
            self.assertEqual(p.call_count,2)
            self.assertFalse(self.c.queue)
if __name__=='__main__':unittest.main(verbosity=2)
