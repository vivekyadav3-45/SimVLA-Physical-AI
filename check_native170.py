import unittest,tempfile,math,json
from pathlib import Path
from intelligence170 import schedule,synthetic_vision,train_vision,trace_export,audit,workload
from coord110 import synchronized
class Checks(unittest.TestCase):
    def test_schedule(self):
        r=schedule([2,3,4,5],3);self.assertEqual(len(r['jobs']),4)
        self.assertEqual(sum(r['loads'].values()),14);self.assertLessEqual(r['utilization'],1)
    def test_unavailable(self):
        r=schedule([3,2,1],3,(1,));self.assertFalse(any(j['station']==1 for j in r['jobs']))
        self.assertRaises(ValueError,schedule,[1],1,(0,))
    def test_invalid(self):
        self.assertRaises(ValueError,schedule,[float('nan')],4)
        self.assertRaises(ValueError,schedule,[0],4)
    def test_deterministic(self):
        import numpy as np
        a,b=synthetic_vision(8,20);x,y=synthetic_vision(8,20)
        self.assertEqual(a.shape,(20,16,16));self.assertTrue(np.array_equal(a,x));self.assertTrue(np.array_equal(b,y))
    def test_training_artifacts(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);r=train_vision(p,epochs=10)
            self.assertTrue(p.joinpath('vision_model.npz').is_file())
            self.assertEqual(sum(sum(x) for x in r['confusion_matrix']),300)
            self.assertTrue(0<=r['accuracy']<=1)
    def test_training_stop(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'stop.request').touch()
            self.assertRaises(InterruptedError,train_vision,p)
    def test_trace(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source=p/'trace.json'
            samples=[dict(step=i,sim_s=i/240,robots={'A':dict(position=[0]*7,velocity=[0]*7,xyz=[0,0,0])}) for i in (1,2)]
            source.write_text(json.dumps(dict(schema=1,simulation_only=True,samples=samples)))
            self.assertEqual(trace_export(source,p)['records'],2)
            self.assertTrue((p/'joint_trace.csv').exists())
            samples.append(samples[0]);source.write_text(json.dumps(dict(schema=1,simulation_only=True,samples=samples)))
            self.assertRaises(ValueError,trace_export,source,p)
    def test_audit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'run').mkdir();(p/'run'/'result.json').write_text('{"state":"FAILED","success":false,"jobs":[]}')
            r=audit(p,p);self.assertEqual(r['report_count'],1);self.assertEqual(r['success_count'],0)
    def test_workload(self):
        r=workload();self.assertEqual(r['trials'],100);self.assertTrue(all(math.isfinite(v) for v in r['mean_makespan'].values()))
    def test_four_arm_path(self):
        s={k:[0.]*7 for k in 'ABCD'};g={k:[.1]*7 for k in s}
        p=synchronized(s,g);self.assertEqual(p[0],s);self.assertEqual(p[-1],g)
    def test_import(self):
        import factory170,physics_rl170,benchmark170,run_native170
        self.assertEqual(len(run_native170.MODES),11)
    def test_invalid_scenario(self):
        from factory170 import run
        with tempfile.TemporaryDirectory() as d:
            self.assertRaises(ValueError,run,d,robots=5)
    def test_stop(self):
        from factory170 import run
        with tempfile.TemporaryDirectory() as d:
            # In a host missing PyBullet this reports FAILED or STOPPED, never a fake success.
            p=Path(d);(p/'stop.request').touch();r=run(p,robots=2)
            self.assertFalse(r['success']);self.assertTrue((p/'result.json').exists())
if __name__=='__main__':unittest.main(verbosity=2)
