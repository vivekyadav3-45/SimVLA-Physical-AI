"""Process-local instrumentation for 6.2. No changes to simulator sources."""
import time, os, json, math, base64
from pathlib import Path

def run_cell(*args):
    from simvla.factory import runner, workcell

    import io, numpy as np
    base=workcell.FactoryCell
    cell,parts,order,weights,folder,history,gui,hold,stop=args
    path=Path(folder)
    original=runner.atomic_json
    def journal(file,data):
        original(file,data)
        if Path(file).stem==cell:
            with (path/(cell+'.events')).open('a',encoding='utf8') as f:
                print(json.dumps([time.time(),cell,data['state'],data.get('extra')]),file=f)
    from simvla.factory import vision
    inspect=vision.inspect_many
    measurements={}
    def observe(*a,**kw):
        seen,errors=inspect(*a,**kw)
        if errors and not kw.get('model'):
            print(cell,'Retrying inspection once at full resolution',flush=True)
            a[0].step(12)
            seen,errors=inspect(*a,**kw)
        for name,v in seen.items():
            measurements[name]=[v['kind'],float(v['height_m']),v['quality']]
        original(path/(cell+'.vision'),measurements)
        return seen,errors
    vision.inspect_many=observe
    from ops80 import estimate
    from ops90 import select_slot,grasp_candidates,read_json
    from simvla.advanced.obstacles import obstacle_boxes,plan_route
    from simvla.manipulation.controller import ManipulationError
    plan=read_json(path/'plan90.json',{})
    policy=plan.get('policy',{})
    adaptive=plan.get('adaptive',False)
    actions={}
    def save_action(name):
        original(path/(cell+'.action'),actions[name])

    controller=workcell.FactoryController
    class Planner(controller):
        current=None
        def _pick(self,name,obs):
            self.current=name
            act=actions.setdefault(name,{'part':name,'mode':order.mode,'attempts':[],'moves':[]})
            candidates=grasp_candidates(obs)
            act.update(observation=obs,candidates=candidates)
            act['attempts'].append({'offset_m':.002,'status':'started'})
            save_action(name)
            try:
                result=super()._pick(name,obs)
                act['attempts'][-1]['status']='contact confirmed';save_action(name)
                return result
            except ManipulationError as exc:
                act['attempts'][-1]['status']=str(exc);save_action(name)
                # Only retry an unconfirmed grasp before attachment. Other errors
                # including a collision or release failure retain the engine fault.
                if (order.mode!='conveyor' or str(exc)!='Grasp contact not confirmed.'
                    or self.held_body is not None or self._active_constraint is not None
                    or self.env.feeding or stop.exists() or weights is not None):raise
                body=self.env.bodies[name]
                self.arm.open_gripper()
                if not self.arm.wait_for_gripper():raise
                if self._scene_collision(body) is not None:raise
                ee,orn=self.arm.ee_pose()
                retreat=list(ee);retreat[2]=max(.24,retreat[2]+.14)
                self._move(retreat,orn,body)
                if self._scene_collision(None) is not None:raise
                fresh,errors=observe(self.env,[name],model=None)
                if errors or name not in fresh:raise
                fresh=fresh[name]
                if fresh['quality']!=obs['quality'] or fresh['kind']!=obs['kind']:raise
                if math.dist(fresh['xyz'],obs['xyz'])>.025:raise
                # Base controller adds 2 mm. Lower this retry by 2 mm using
                # the newly observed pose, while preserving the raw observation.
                corrected=dict(fresh,xyz=list(fresh['xyz']))
                corrected['xyz'][2]-=.002
                act['retry_observation']=fresh
                act['attempts'].append({'offset_m':0.,'status':'started'})
                save_action(name)
                print(cell,name,'retrying unconfirmed grasp once',flush=True)
                try:
                    result=super()._pick(name,corrected)
                    act['attempts'][-1]['status']='contact confirmed';save_action(name)
                    return result
                except Exception as retry:
                    act['attempts'][-1]['status']=str(retry);save_action(name)
                    raise
        def _move(self,xyz,orn,allowed):
            if self.current is None:return super()._move(xyz,orn,allowed)
            act=actions[self.current]
            start=list(map(float,self.arm.ee_pose()[0]))
            target=list(map(float,xyz))
            # Use the same static obstacle geometry as the underlying controller.
            route=plan_route(start,target,obstacle_boxes(self.env))
            event={'target':target,'start':start,'route':route,'status':'planned'}
            act['moves'].append(event)
            if route is None:
                event['status']='no route';save_action(self.current)
                raise ManipulationError('No conservative route around obstacle')
            try:
                result=super()._move(xyz,orn,allowed)
                event['status']='completed'
                return result
            except Exception as exc:
                event['status']=str(exc);raise
        def transfer(self,name,obs,dest,slot):
            self.current=name
            boxes=[self.env.client.getAABB(self.env.bodies[q.name]) for q in parts
                   if q.name!=name and q.name in self.env.bodies]
            index,reason=select_slot(workcell.SLOTS,workcell.TRAYS[dest],boxes,slot,order.mode,obs,policy,adaptive)
            act=actions.setdefault(name,{'part':name,'mode':order.mode,'attempts':[],'moves':[]})
            act.update(slot=index,baseline_slot=slot,selection=reason,destination=dest)
            save_action(name)
            print(cell,name,'slot',index,reason,flush=True)
            return super().transfer(name,obs,dest,index)
    workcell.FactoryController=Planner
    class Live(base):
        def reset(self,**kw):
            result=super().reset(**kw)
            if self.config.gui:
                c=self.client
                c.configureDebugVisualizer(workcell.p.COV_ENABLE_GUI,0)
                c.resetDebugVisualizerCamera(1.28,48,-36,[.39,0,.19])
                for x in (.34,.52):
                    c.addUserDebugLine([x,-.24,.012],[x,.02,.012],[1,.68,.14],2)
                c.addUserDebugLine([.34,workcell.PICK_Y,.013],[.52,workcell.PICK_Y,.013],[.1,1,.9],3)
                c.addUserDebugText('CELL  /  '+cell[-1],[0,0,.8],[.05,.22,.36],1.4)
            return result
        def spawn_at(self,part,x,y,z=0.):
            if self.mode=='conveyor' and y==-.11 and self.speed>=.12:
                y=-.093
            return super().spawn_at(part,x,y,z)

        last=0
        period=.16
        def capture(self,*,view="primary"):
            # Smaller RGB-D tracking frames only. Retain full inspection resolution.
            if not self.feeding or self.mode!="conveyor" or getattr(self,'quality_mode',False):
                return super().capture(view=view)
            from dataclasses import replace
            from simvla.factory.vision import observed_position
            cfg=self.config
            try:
                self.config=replace(cfg,camera_width=384,camera_height=288)
                frame=super().capture(view=view)
            finally:
                self.config=cfg
            if any(observed_position(frame,self.bodies[n]) is None for n in self.track_names):
                return super().capture(view=view)
            return frame
        def feed(self,parts,on_track):
            self.track_names=list(parts)
            def track(samples):
                original(path/(cell+'.track'),{k:estimate(v,workcell.PICK_Y) for k,v in samples.items()})
                on_track(samples)
            return super().feed(parts,track)
        def step(self,n=1):
            if getattr(self,'cancel_path',None) is not None:
                while (path/'pause').exists() and not stop.exists():
                    time.sleep(.06)
                if stop.exists(): raise RuntimeError('Operator stop requested.')
            super().step(n)
            if getattr(self,'arm',None) is None or not hasattr(self,'bodies') or 'robot' not in self.bodies:return
            now=time.monotonic()
            if now-self.last<.12:return
            self.last=now
            try:
                raw=self.twin([part.name for part in parts],"Telemetry")
                original(path/(cell+'.frame'),raw)
            except Exception as exc:
                (path/(cell+'.warning')).write_text(str(exc),encoding="utf8")
    workcell.FactoryCell=Live
    runner.atomic_json=journal
    try:
        result=runner._original_cell(*args) if hasattr(runner,'_original_cell') else runner.run_cell(*args)
        dataset=[]
        for row in result['rows']:
            action=actions.get(row['name'],{})
            row['intelligence90']=action
            dataset.append({'part':row['name'],'cell':cell,'mode':order.mode,'seed':order.seed,
                            'kind':row.get('predicted_kind'),'decision':row.get('decision'),
                            'slot':action.get('slot'),'verified':bool(row.get('verified') and row.get('actual_bin')==row.get('expected_bin') and row.get('predicted_kind')==row.get('kind')),
                            'cycle_seconds':row.get('cycle_seconds'),'actual_bin':row.get('actual_bin'),
                            'expected_bin':row.get('expected_bin'),'action':action,'message':row.get('message')})
        original(path/(cell+'.dataset.json'),dataset)
        return result
    finally:
        vision.inspect_many=inspect
        runner.atomic_json=original
        workcell.FactoryCell=base
        workcell.FactoryController=controller

def main():
    import sys
    from simvla.factory import runner
    from ops90 import records,train,allocate_balanced,atomic
    adaptive='--adaptive' in sys.argv
    if adaptive:sys.argv.remove('--adaptive')
    allocate=runner.allocate
    original_order=runner.run_order
    def run_order(order,db_path,session,*args,**kw):
        session=Path(session);session.mkdir(parents=True,exist_ok=True)
        policy=train(records(session.parent))
        allocation=allocate_balanced(allocate(order),policy,adaptive and order.mode=='conveyor')
        atomic(session/'plan90.json',{'adaptive':adaptive,'mode':order.mode,'samples':policy['samples'],
             'allocation':{c:[p.name for p in parts] for c,parts in allocation.items()},'policy':policy})
        runner.allocate=lambda _:allocation
        try:return original_order(order,db_path,session,*args,**kw)
        finally:runner.allocate=allocate
    runner._original_cell=runner.run_cell
    runner.run_cell=run_cell
    runner.run_order=run_order
    return runner.cli()
