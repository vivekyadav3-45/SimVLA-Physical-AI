import unittest, math, tempfile
from pathlib import Path
from coord110 import parse,synchronized,plan_candidates,dispatch
from rl110 import train,evaluate,DispatchEnv,state
class Tests(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(parse(' HANDOVER object from A to B '),'handover')
        self.assertRaises(ValueError,parse,'run arbitrary command')
    def test_sync(self):
        start={'A':[0.,0.],'B':[0.,0.]};goal={'A':[1.,0.],'B':[0.,.4]}
        p=synchronized(start,goal)
        self.assertEqual(p[0],start);self.assertEqual(p[-1],goal)
        self.assertGreater(p[1]['A'][0],0);self.assertGreater(p[1]['B'][1],0)
        self.assertLessEqual(max(abs(x-y) for a,b in zip(p,p[1:]) for k in a for x,y in zip(a[k],b[k])),.060001)
    def test_path_invalid(self):
        self.assertRaises(ValueError,synchronized,{'A':[0.]},{'B':[1.]})
        self.assertRaises(ValueError,synchronized,{'A':[0.]},{'A':[float('nan')]})
    def test_serialized_fallback(self):
        s={'A':[0.],'B':[0.]};g={'A':[1.],'B':[1.]}
        check=lambda q:not(.1<q['A'][0]<.9 and .1<q['B'][0]<.9)
        name,p=plan_candidates(s,g,check)
        self.assertTrue(name.startswith('serialized'));self.assertTrue(all(check(q) for q in p))
    def test_detour(self):
        s={'A':[0.,0.],'B':[0.]};g={'A':[1.,0.],'B':[1.]};mid={'A':[.5,1.],'B':[.5]}
        check=lambda q:not(.3<q['A'][0]<.7 and q['A'][1]<.3)
        name,p=plan_candidates(s,g,check,mid)
        self.assertEqual(name,'raised detour');self.assertTrue(all(check(q) for q in p))
    def test_rejection(self):
        self.assertEqual(plan_candidates({'A':[0.]},{'A':[1.]},lambda q:False),(None,None))
    def test_dispatch_eligibility(self):
        self.assertEqual(dispatch(['B'],{}, {},{'0|equal':{'A':99,'B':0}}),'B')
        self.assertEqual(dispatch(['A','B'],{'A':2,'B':0},{'A':[2.]}),'B')
        self.assertRaises(ValueError,dispatch,[],{}, {})
    def test_policy(self):
        self.assertEqual(dispatch(['A','B'],{}, {},{'0|equal':{'A':-1,'B':1}}),'B')
    def test_training(self):
        q=train(7,200);self.assertEqual(q,train(7,200));self.assertGreater(len(q),3)
        scores=evaluate(q,n=20);self.assertTrue(all(math.isfinite(v) and v>0 for v in scores.values()))
    def test_training_stop(self):
        with tempfile.TemporaryDirectory() as d:
            stop=Path(d)/'stop.request';stop.touch()
            self.assertRaises(RuntimeError,train,42,5,stop)
    def test_gui_import(self):
        import run_native110,collab110,benchmark_native110
        self.assertTrue(hasattr(run_native110.Desk,'launch_collab'))
        self.assertEqual(len(collab110.BASES),2)
    def test_dispatch_env(self):
        e=DispatchEnv(42,2);e.step('A');_,_,done=e.step('B')
        self.assertTrue(done);self.assertEqual(e.counts,{'A':1,'B':1})
        self.assertRaises(ValueError,e.step,'A')
if __name__=='__main__':unittest.main(verbosity=2)
