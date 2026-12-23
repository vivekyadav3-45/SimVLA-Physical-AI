import unittest
from ops80 import parse,choose,estimate,analytics
from native80_core import spec,args
from pathlib import Path
class Checks(unittest.TestCase):
    def test_command(self):
        d=spec(dict(parse('sort 4 parts with 50% defects on 2 arms'),seed=42))
        self.assertEqual((d['cells'],d['count'],d['rate']),(2,4,50))
        self.assertNotIn('--gui',args(d,Path('.')))
    def test_bad(self):
        for text in ['sort 10 parts','sort 1 part on 2 arms','sort 4 parts with 101% defects']:
            self.assertRaises(ValueError,parse,text)
    def test_slot(self):
        boxes=[((-.02,-.02),(.02,.02))]
        self.assertEqual(choose([(0,0),(.064,0)],(0,0),boxes,0),1)
        self.assertRaises(RuntimeError,choose,[(0,0)],(0,0),boxes,0)
    def test_track(self):
        self.assertEqual(estimate([dict(t=i,xyz=[0,i*.1]) for i in range(3)],.3),[.1,1.])
    def test_live(self):
        self.assertIn('6.00 parts/min',analytics(dict(cells=[dict(verified=1)],active=True),10))
if __name__=='__main__':unittest.main()
