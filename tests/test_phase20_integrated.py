"""Offline tests for phases 15–20; does not claim real physics or model accuracy."""
import base64
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from simvla.advanced.obstacles import Box,segment_hits,plan_route
from simvla.advanced.scene import observed_bounds,describe_scene
from simvla.advanced.multimodal import png_rgb,image_plan
from simvla.advanced.learning import train,LearnedOrdering,heldout_accuracy,features
from simvla.advanced.executor import adaptive_execute,unordered_allowed
from simvla.planning.phase8_planner import build_phase8_plan
from simvla.language.parser import InstructionError
from test_visibility_recovery import frame

PLAN=build_phase8_plan("Put the red and green cubes in the blue container.")

class Env:
    def __init__(self):
        self.bodies={"red_cube":1,"green_cube":2,"blue_container":3,"red_container":4}
        self.positions={"red_cube":(.35,.2,.02),"green_cube":(.5,.08,.02),
                        "red_container":(.65,.25,0),"blue_container":(.65,-.25,0)}
        self.arm=SimpleNamespace(base_position=(0,0,0))
    def get_position(self,name):return self.positions[name]
    def step(self,*a):pass

class Controller:
    def __init__(self):
        self.recovery_events=[]
        self.visibility_observations=[]
        self.detector=None
        self.prep=[]
    def configure_plan(self,plan):self.plan=plan
    def _prepare_retry(self,color,code):
        self.prep.append((color,code))
        return SimpleNamespace(success=True,message="withdrawn")

class Adapter:
    calls=[]
    failures={}
    def __init__(self,env,controller):self.env=env
    def execute_pick_and_place(self,color,dst):
        self.calls.append(color)
        code=self.failures.get(color)
        if code:return SimpleNamespace(success=False,message="fault",failure_code=code)
        x,y,_=self.env.get_position(dst+"_container")
        self.env.positions[color+"_cube"]=(x,y,.03)
        return SimpleNamespace(success=True,message="placed",failure_code=None)

def observe(env,detector):
    return {c:env.get_position(c+"_cube") for c in ("red","green")}

class AdaptiveTests(unittest.TestCase):
    def setUp(self):Adapter.calls=[];Adapter.failures={}
    def test_reorders_visible_goal_and_rechecks(self):
        env=Env();ctrl=Controller(); scans=[]
        def temporarily_missing(env,detector):
            data=observe(env,detector)
            if not scans:data.pop("red")
            scans.append(True)
            return data
        report=adaptive_execute(PLAN,env,ctrl,allow_reorder=True,observe=temporarily_missing,adapter_factory=Adapter)
        self.assertTrue(report["success"])
        self.assertEqual(Adapter.calls,["green","red"])
        self.assertEqual(report["replanning_events"][0]["unavailable"],["task_1"])
    def test_missing_forever_is_incomplete_not_substituted(self):
        env=Env();ctrl=Controller()
        report=adaptive_execute(PLAN,env,ctrl,allow_reorder=True,
            observe=lambda e,d:{"green":(.5,.08,.02)},adapter_factory=Adapter)
        self.assertFalse(report["success"])
        self.assertEqual(report["completed_steps"],1)
        self.assertEqual(Adapter.calls,["green"])
    def test_skips_already_satisfied(self):
        env=Env();env.positions["red_cube"]=(.65,-.25,.03)
        report=adaptive_execute(PLAN,env,Controller(),allow_reorder=True,observe=observe,adapter_factory=Adapter)
        self.assertTrue(report["success"])
        self.assertEqual(Adapter.calls,["green"])
    def test_no_replan_after_collision(self):
        Adapter.failures={"red":"motion_failed"}
        ctrl=Controller()
        report=adaptive_execute(PLAN,Env(),ctrl,allow_reorder=True,observe=observe,adapter_factory=Adapter)
        self.assertFalse(report["success"])
        self.assertEqual(Adapter.calls,["red"])
        self.assertFalse(ctrl.prep)
    def test_replan_after_verified_withdrawal(self):
        Adapter.failures={"red":"grasp_missed"}
        ctrl=Controller()
        report=adaptive_execute(PLAN,Env(),ctrl,allow_reorder=True,observe=observe,adapter_factory=Adapter)
        self.assertFalse(report["success"])
        self.assertEqual(Adapter.calls,["red","green"])
        self.assertEqual(ctrl.prep,[("red","grasp_missed")])
    def test_failed_withdrawal_blocks_later_action(self):
        Adapter.failures={"red":"vision_missing"}
        ctrl=Controller()
        ctrl._prepare_retry=lambda *a:SimpleNamespace(success=False,message="blocked")
        report=adaptive_execute(PLAN,Env(),ctrl,allow_reorder=True,observe=observe,adapter_factory=Adapter)
        self.assertFalse(report["success"])
        self.assertEqual(Adapter.calls,["red"])
    def test_ordered_commands_are_not_relaxed(self):
        plan=build_phase8_plan("Move the red cube into the blue container, then move the green cube into the red container.")
        self.assertFalse(unordered_allowed(plan))
        with self.assertRaises(ValueError):
            adaptive_execute(plan,Env(),Controller(),allow_reorder=True,observe=observe,adapter_factory=Adapter)
    def test_records_only_verified_demonstrations(self):
        report=adaptive_execute(PLAN,Env(),Controller(),allow_reorder=True,collect=True,observe=observe,adapter_factory=Adapter)
        self.assertEqual(len(report["demonstrations"]),2)
        self.assertEqual(sum(r["label"] for r in report["demonstrations"][0]),1)
        Adapter.failures={"green":"motion_failed"}
        report=adaptive_execute(PLAN,Env(),Controller(),allow_reorder=True,collect=True,observe=observe,adapter_factory=Adapter)
        self.assertFalse(report["demonstrations"])
    def test_policy_never_changes_goal_set(self):
        model=SimpleNamespace(score=lambda v: v[8]) # preference for green
        report=adaptive_execute(PLAN,Env(),Controller(),allow_reorder=True,policy=model,observe=observe,adapter_factory=Adapter)
        self.assertTrue(report["success"])
        self.assertEqual(Adapter.calls,["green","red"])
    def test_later_displacement_invalidates_success(self):
        class Displace(Adapter):
            def execute_pick_and_place(self,c,d):
                r=super().execute_pick_and_place(c,d)
                if c=="green":self.env.positions["red_cube"]=(.35,.2,.02)
                return r
        report=adaptive_execute(PLAN,Env(),Controller(),allow_reorder=True,observe=observe,adapter_factory=Displace)
        self.assertFalse(report["success"])
        self.assertEqual(report["results"][0]["status"],"final_verification_failed")

class ObstacleTests(unittest.TestCase):
    def setUp(self):self.b=Box("barrier",(.575,-.035,0),(.625,.035,.17))
    def test_direct_clear(self):
        self.assertEqual(plan_route((.3,.3,.2),(.4,.3,.2),[self.b]),[(.4,.3,.2)])
    def test_detects_blocking_segment(self):
        self.assertTrue(segment_hits((.5,0,.1),(.7,0,.1),self.b))
    def test_detour_geometry(self):
        start=(.5,.08,.18);target=(.65,-.25,.095)
        route=plan_route(start,target,[self.b])
        self.assertGreater(len(route),1)
        self.assertEqual(route[-1],target)
        for point in route:
            self.assertFalse(segment_hits(start,point,self.b.expanded(.045)))
            start=point
    def test_blocked_target_fails(self):
        self.assertIsNone(plan_route((.4,0,.1),(.6,0,.1),[self.b]))
    def test_ceiling_fails(self):
        self.assertIsNone(plan_route((.5,0,.1),(.7,0,.1),[self.b],max_height=.19))

class SceneTests(unittest.TestCase):
    def test_camera_surface_bounds(self):
        bounds=observed_bounds(frame(),7)
        self.assertIsNotNone(bounds)
        self.assertGreater(bounds["visible_pixels"],0)
        self.assertAlmostEqual(bounds["surface_max_xyz_m"][2],.04,places=5)
    def test_missing_mask(self):
        self.assertIsNone(observed_bounds(frame(visible=False),7))
    def test_scene_uses_camera_geometry(self):
        env=SimpleNamespace(bodies={"red_cube":7,"blue_container":8},
                            capture=lambda:frame(),get_position=lambda name: self.fail("No pose oracle"))
        with patch("simvla.advanced.scene.cube_observations",return_value={"red":(.1,.2,.02)}):
            data=describe_scene(env,None)
        self.assertEqual(data["entities"][0]["category"],"cube")
        self.assertEqual(data["entities"][0]["camera_center_xyz_m"],(.1,.2,.02))
        self.assertFalse(data["entities"][1]["visible"])

class VLMTests(unittest.TestCase):
    def setUp(self):
        self.frame=SimpleNamespace(rgb=np.zeros((5,6,3),dtype=np.uint8))
        self.inventory={"cube_centers_xyz_m":{"red":(.1,.2,.02),"green":(.3,.4,.02)},
                        "entities":[{"category":"container","color":"blue","visible":True}]}
        self.captured=[]
    def opener(self,obj,target):
        def call(req,timeout):
            self.captured.append(json.loads(req.data))
            return io.BytesIO(json.dumps({"message":{"content":json.dumps({"steps":[{"object":obj,"target":target}],"error":None})}}).encode())
        return call
    def test_sends_actual_image_and_approved_schema(self):
        plan=image_plan("Move the red cube into the blue container.",self.frame,self.inventory,"vision-model",opener=self.opener("red","blue"))
        self.assertEqual(plan.steps[0].object_color,"red")
        data=base64.b64decode(self.captured[0]["messages"][1]["images"][0])
        self.assertEqual(data,png_rgb(self.frame.rgb))
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
    def test_rejects_wrong_goal(self):
        with self.assertRaises(InstructionError):
            image_plan("Move the red cube into the blue container.",self.frame,self.inventory,"vision-model",opener=self.opener("green","blue"))
    def test_rejects_unobserved_goal(self):
        with self.assertRaises(InstructionError):
            image_plan("Move the yellow cube into the blue container.",self.frame,self.inventory,"vision-model",opener=self.opener("yellow","blue"))
    def test_rejects_invalid_model(self):
        with self.assertRaises(InstructionError):
            image_plan("Move the red cube into the blue container.",self.frame,self.inventory,"",opener=self.opener("red","blue"))

class LearningTests(unittest.TestCase):
    def group(self):
        a=[0.]*12;b=[1.]*12
        return [{"step_id":"a","features":a,"label":1},{"step_id":"b","features":b,"label":0}]
    def test_training_and_heldout(self):
        model=train([self.group()],k=1)
        policy=LearnedOrdering(model)
        self.assertGreater(policy.score([0.]*12),policy.score([1.]*12))
        self.assertEqual(heldout_accuracy(model,[self.group()])["accuracy"],1.)
    def test_no_demos_fails(self):
        with self.assertRaises(ValueError):train([])
    def test_single_candidate_is_not_training(self):
        with self.assertRaises(ValueError):train([[self.group()[0]]])
    def test_corrupt_model_rejected(self):
        with self.assertRaises(ValueError):LearnedOrdering({"feature_version":9})
    def test_feature_length(self):
        self.assertEqual(len(features(PLAN.steps[0],observe(Env(),None),(.65,-.25),(0,0),2)),12)

if __name__=="__main__":
    unittest.main()
