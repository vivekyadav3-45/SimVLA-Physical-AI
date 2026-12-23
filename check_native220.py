import unittest,tempfile,json
from pathlib import Path
from navigation220 import astar,START,GOAL,DEFAULT,plan,command,validate,run
from vision220 import detections,track,compare,iou,annotate,yolo
from learning220 import cases,rows,run as learn
from telemetry220 import joint_messages,urdf
class Checks(unittest.TestCase):
    def test_route(self):
        path=astar(START,GOAL,DEFAULT);self.assertEqual((path[0],path[-1]),(START,GOAL))
        self.assertFalse(set(path)&DEFAULT)
        self.assertTrue(all(abs(a[0]-b[0])+abs(a[1]-b[1])==1 for a,b in zip(path,path[1:])))
    def test_blocked(self):
        self.assertIsNone(astar(START,GOAL,{(0,1),(1,0),(2,1),(1,2)}))
        self.assertRaises(ValueError,validate,[START]);self.assertRaises(ValueError,validate,[[100,0]])
    def test_replan(self):
        first,obstacle,new=plan(START,GOAL,DEFAULT,True)
        self.assertIsNotNone(obstacle);self.assertIn(obstacle,first);self.assertNotIn(obstacle,new)
    def test_command(self):
        self.assertEqual(command('Deliver cargo from dock to assembly'),('dock','assembly'))
        self.assertRaises(ValueError,command,'execute arbitrary command')
        self.assertRaises(ValueError,command,'deliver cargo from dock to dock')
    def test_preview(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);r=run(p,preview=True,replan=True)
            self.assertTrue(r['success']);self.assertEqual(r['replans'],1);self.assertTrue((p/'plan.json').exists())
    def test_stop(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'stop.request').touch();self.assertFalse(run(p)['success'])
    def test_rgb(self):
        import numpy as np
        im=np.zeros((50,80,3),dtype=np.uint8);im[5:15,3:13]=[220,10,10];im[20:35,40:55]=[10,220,10];im[10:20,65:75]=[10,10,220]
        r=detections(im);self.assertEqual({v['label'] for v in r},{'red','green','blue'})
        self.assertEqual(next(v for v in r if v['label']=='red')['decision'],'reject')
        self.assertEqual(compare(r,r)['tp'],3);self.assertEqual(annotate(im,r).shape,im.shape)
    def test_tracking(self):
        p=[dict(label='green',centroid=[10,10],track_id=7)]
        r,n=track(p,[dict(label='green',centroid=[15,11]),dict(label='red',centroid=[30,30])],8)
        self.assertEqual([v['track_id'] for v in r],[7,8]);self.assertEqual(n,9)
    def test_iou(self):
        self.assertEqual(iou([0,0,10,10],[0,0,10,10]),1);self.assertEqual(iou([0,0,1,1],[2,2,3,3]),0)
    def test_yolo_reject_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.assertFalse(yolo(p,p/'missing.pt',p/'none.png')['success'])
    def test_demonstrations(self):
        x,y=rows(cases(3,4));self.assertTrue(x);self.assertEqual(len(x),len(y));self.assertEqual(len(x[0]),6)
    def test_imitation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);r=learn(p,epochs=2);self.assertEqual(r['test_maps'],100)
            self.assertTrue(0<=r['action_accuracy']<=1);self.assertTrue((p/'imitation_model.npz').exists())
    def test_telemetry(self):
        data=dict(schema=1,simulation_only=True,samples=[dict(step=1,sim_s=.25,robots={'A':dict(position=[0.]*7,velocity=[0.]*7)})])
        row=next(joint_messages(data));self.assertEqual(row['header']['stamp']['nanosec'],250000000)
        self.assertEqual(len(row['name']),7);self.assertIn('simvla/research/',row['topic'])
    def test_urdf(self):
        import xml.etree.ElementTree as ET
        self.assertEqual(ET.fromstring(urdf()).tag,'robot')
    def test_gui_import(self):
        import run_native220,benchmark220
        self.assertEqual(len(run_native220.MODES),8)
if __name__=='__main__':unittest.main(verbosity=2)
