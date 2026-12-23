"""Optional ROS 2 telemetry / MoveIt plan-only bridge. Never executes a plan.

Run within an installed ROS 2 environment with MoveIt message packages.
The PyBullet controller remains independent.
"""
import argparse
import json
import time
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--telemetry",type=Path,default=Path("reports/industrial_telemetry.json"))
    p.add_argument("--plan-only",nargs=7,type=float,metavar="RAD",help="Seven Panda joint positions; plan request only")
    p.add_argument("--group",default="panda_arm")
    p.add_argument("--service",default="/plan_kinematic_path")
    a=p.parse_args()
    import rclpy
    from rclpy.node import Node
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String
    rclpy.init()
    node=Node("simvla_industrial_telemetry")
    try:
        pub=node.create_publisher(JointState,"/simvla/sim_joint_states",10)
        status=node.create_publisher(String,"/simvla/industrial_telemetry",10)
        def read():
            d=json.loads(a.telemetry.read_text(encoding="utf-8"))
            if len(d["joint_names"])!=7 or len(d["joint_positions_rad"])!=7:
                raise ValueError("Unexpected joint telemetry format")
            return d
        def tick():
            try:
                d=read()
                m=JointState()
                m.header.stamp=node.get_clock().now().to_msg()
                m.name=d["joint_names"];m.position=d["joint_positions_rad"]
                pub.publish(m)
                msg=String();msg.data=json.dumps({**d,"stale":time.time()-d["timestamp_unix"]>30})
                status.publish(msg)
            except (OSError,ValueError,KeyError,TypeError):pass
        if a.plan_only is not None:
            from moveit_msgs.srv import GetMotionPlan
            from moveit_msgs.msg import Constraints, JointConstraint
            import math
            if not all(math.isfinite(x) for x in a.plan_only):raise ValueError("Nonfinite joint goal")
            d=read()
            if time.time()-d["timestamp_unix"]>30:
                raise RuntimeError("Stale telemetry; start simulator first.")
            client=node.create_client(GetMotionPlan,a.service)
            if not client.wait_for_service(timeout_sec=5):raise RuntimeError("MoveIt planning service not available")
            req=GetMotionPlan.Request();motion=req.motion_plan_request
            motion.group_name=a.group;motion.allowed_planning_time=5.;motion.num_planning_attempts=2
            motion.start_state.joint_state.name=d["joint_names"]
            motion.start_state.joint_state.position=d["joint_positions_rad"]
            goal=Constraints()
            for name,rad in zip(d["joint_names"],a.plan_only):
                c=JointConstraint();c.joint_name=name;c.position=rad;c.tolerance_above=.01;c.tolerance_below=.01;c.weight=1.
                goal.joint_constraints.append(c)
            motion.goal_constraints=[goal]
            future=client.call_async(req);rclpy.spin_until_future_complete(node,future,timeout_sec=10)
            if not future.done() or future.result() is None:raise RuntimeError("MoveIt planning timed out")
            response=future.result().motion_plan_response
            print("MoveIt plan-only result:",response.error_code.val,
                  "trajectory points:",len(response.trajectory.joint_trajectory.points))
            if response.error_code.val!=1:raise RuntimeError("MoveIt planning failed")
        else:
            node.create_timer(.5,tick);print("Publishing simulation telemetry; no controls exposed.")
            rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        node.destroy_node();rclpy.shutdown()
if __name__=="__main__":main()
