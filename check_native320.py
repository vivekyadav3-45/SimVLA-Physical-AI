import json,tempfile,unittest
from pathlib import Path
import numpy as np
from training320 import *
from factory320 import run,station_plan
class Tests(unittest.TestCase):
    def test_parser(self):
        self.assertEqual(parse('Sort 8 parts using 4 robots with cart.')['cycles'],2)
        self.assertEqual(parse('inspect and sort 6 cubes on 2 arms')['parts'],6)
        for bad in ['sort 3 parts on 2 arms','sort 0 parts on 2 arms','sort 18 parts on 3 arms','sort 8 parts on 2 arms','pick red cube','inspect 4 parts on 2 arms','sort 4 parts on 2 arms then move']:
            with self.subTest(bad=bad),self.assertRaises(ValueError):parse(bad)
    def test_features(self):
        x=observation(np.tile([200,10,10],(10,10,1)),np.ones((10,10),bool))
        self.assertEqual(len(x),6);self.assertGreater(x[0],.7)
        with self.assertRaises(ValueError):observation(np.zeros((10,10,3)),np.zeros((10,10),bool))
    def test_router(self):
        a=[.1,.8,.1,.02,.02,.02];b=[.8,.1,.1,.02,.02,.02]
        m={'weights':fit([a,b]*8,[0,1]*8)}
        self.assertEqual(predict(m,a)[0],'accept');self.assertEqual(predict(m,b)[0],'reject')
        self.assertGreater(predict(m,b)[1],.65)
        self.assertEqual(metrics(m,[(a,0),(b,1)])['accuracy'],1.)
        with self.assertRaises(ValueError):predict(m,[float('nan')]*6)
    def test_split_train_clone(self):
        # Synthetic fixture: testing pipeline only; NEVER called a measured physics run.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for i in range(6):
                f=root/str(i);f.mkdir()
                obs=[dict(part='a',expert='accept',features=[.1,.8,.1,.02,.02,.02]),dict(part='b',expert='reject',features=[.8,.1,.1,.02,.02,.02])]
                save(f/'result.json',dict(training_schema='simvla320-v1',seed=i,policy_mode='expert',success=True,observations=obs,jobs=[dict(part=o['part'],correct=True,verified=True) for o in obs]))
                with (f/'joint_trace.jsonl').open('w') as w:
                    for j in range(30):
                        w.write(json.dumps(dict(stage='pick',q=[j*.001]*7,target=[.04+j*.001]*7,object_xyz=[.43,0,.02],destination=[.49,.25]))+'\n')
            model=train(root,root/'model.json');self.assertEqual(model['heldout']['accuracy'],1)
            self.assertFalse(set(model['train_seeds'])&set(model['test_seeds']))
            clone=joint_clone(root,root/'clone.json');self.assertLess(clone['mae_rad'],clone['zero_delta_baseline_mae_rad'])
    def test_language(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';n=language_data(p)
            rows=[json.loads(l) for l in p.read_text().splitlines()];self.assertEqual(len(rows),n)
            for r in rows:self.assertEqual(parse(r['instruction']),r['output'])
    def test_scheduler(self):
        a=scheduler(25,42);b=scheduler(25,42);self.assertEqual(a,b);self.assertEqual(np.asarray(a['q']).shape,(9,9,2))
    def test_stop(self):
        with tempfile.TemporaryDirectory() as td:
            stop=Path(td)/'stop.request';stop.touch();r=run(td,seed=12)
            self.assertEqual(r['state'],'STOPPED');self.assertEqual(r['verified_parts'],0);self.assertFalse(r['success'])
    def test_preserve_existing(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'result.json';p.write_text('keep')
            with self.assertRaises(ValueError):run(td)
            self.assertEqual(p.read_text(),'keep')
    def test_factory_layout(self):
        for n in (2,4,6):
            self.assertEqual(len(station_plan(n,3)),3*n)
    def test_gui_import(self):
        import run_native320,reach320,llm320
        self.assertTrue(hasattr(run_native320,'Studio'))
if __name__=='__main__':unittest.main(verbosity=2)
