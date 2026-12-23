import tempfile,unittest
from pathlib import Path
import numpy as np
from factory221 import station_plan,drop_xy,classify,run
class Checks(unittest.TestCase):
    def test_counts(self):
        for n in (2,4,6):
            for c in (1,2,3):
                plan=station_plan(n,c);self.assertEqual(len(plan),n*c);self.assertEqual(len(set(x['robot'] for x in plan)),n)
    def test_invalid(self):
        for n,c in [(1,1),(8,1),(2,0),(4,4)]:
            with self.assertRaises(ValueError):station_plan(n,c)
    def test_station_geometry(self):
        ys=[p['y'] for p in station_plan(6,1)];self.assertTrue(all(abs(b-a)>=1.41 for a,b in zip(ys,ys[1:])))
        for d in ('accept','reject'):
            pts=[drop_xy(0,d,s) for s in range(3)];self.assertTrue(all(abs(b[0]-a[0])>=.079 for a,b in zip(pts,pts[1:])))
            self.assertTrue(all(abs(y)>.20 and x<.80 for x,y in pts))
    def test_inspection(self):
        mask=np.ones((10,10),bool)
        for c,d in [([200,20,20],'reject'),([20,200,20],'accept')]:self.assertEqual(classify(np.tile(c,(10,10,1)),mask),d)
        with self.assertRaises(ValueError):classify(np.full((10,10,3),100),mask)
        with self.assertRaises(ValueError):classify(np.full((10,10,3),100),np.zeros((10,10),bool))
    def test_stop(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td)/'stop.request').touch();r=run(td);self.assertEqual(r['state'],'STOPPED');self.assertFalse(r['success']);self.assertEqual(r['verified_parts'],0)
    def test_existing_report(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'result.json';p.write_text('keep')
            with self.assertRaises(ValueError):run(td)
            self.assertEqual(p.read_text(),'keep')
    def test_gui_import(self):
        import run_native221
        self.assertEqual(next(iter(run_native221.MODES.values())),'production')
    def test_repair_present(self):
        p=Path(__file__).parent/'simvla/factory/workcell.py';self.assertIn('SIMVLA81_RELEASE_RECOVERY',p.read_text(encoding='utf8'))
if __name__=='__main__':unittest.main(verbosity=2)
