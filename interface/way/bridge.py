"""Between Robin's program and ROS 2, in ROS 2's own Python. It decides nothing: the
sums are in src/robin/interface/way.py, on the other end of the socket.

    pixi run python bridge.py SOCKET

A line of JSON each way for each thing. To here: clock, odom, scan. From here: go, which
is what navigation asks of his wheels, in m/s and radians a second.
"""

import json
import math
import socket
import sys
import threading

import rclpy
from builtin_interfaces.msg import Time
from geometry_msgs.msg import TransformStamped, TwistStamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import LaserScan
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster


def when(at: float) -> Time:
    whole = math.floor(at)
    return Time(sec=whole, nanosec=int((at - whole) * 1e9))


class Bridge(Node):
    def __init__(self, line: socket.socket) -> None:
        # The clock is the Pi's, or the pretend one's, and never this computer's.
        pi = Parameter("use_sim_time", Parameter.Type.BOOL, True)
        super().__init__("robin", parameter_overrides=[pi])
        self._line = line
        self._clock_out = self.create_publisher(Clock, "/clock", 10)
        self._odom = self.create_publisher(Odometry, "/odom", 20)
        self._scan = self.create_publisher(LaserScan, "/scan", qos_profile_sensor_data)
        self._moves, self._fixed = TransformBroadcaster(self), None
        self.create_subscription(TwistStamped, "/cmd_vel", self._go, 10)

    def _go(self, m: TwistStamped) -> None:
        go = {"go": [m.twist.linear.x, m.twist.angular.z]}
        self._line.sendall(json.dumps(go).encode() + b"\n")

    def hear(self, m: dict) -> None:
        match m:
            case {"clock": at}:
                self._clock_out.publish(Clock(clock=when(at)))
            case {"odom": [at, x, y, heading, speed, turn]}:
                t = TransformStamped()
                t.header.stamp, t.header.frame_id = when(at), "odom"
                t.child_frame_id = "base_link"
                t.transform.translation.x, t.transform.translation.y = x, y
                t.transform.rotation.z = math.sin(heading / 2)
                t.transform.rotation.w = math.cos(heading / 2)
                self._moves.sendTransform(t)
                o = Odometry(header=t.header, child_frame_id="base_link")
                o.pose.pose.position.x, o.pose.pose.position.y = x, y
                o.pose.pose.orientation = t.transform.rotation
                o.twist.twist.linear.x, o.twist.twist.angular.z = speed, turn
                self._odom.publish(o)
            case {"lidar": [x, y, z]}:
                t = TransformStamped()
                t.header.frame_id, t.child_frame_id = "base_link", "lidar"
                r = t.transform
                r.translation.x, r.translation.y, r.translation.z = x, y, z
                r.rotation.w = 1.0
                self._fixed = StaticTransformBroadcaster(self)
                self._fixed.sendTransform(t)
            case {"scan": [at, far]}:
                step = math.tau / len(far)
                s = LaserScan(angle_min=-math.pi, angle_increment=step)
                s.angle_max = math.pi - step
                s.header.stamp, s.header.frame_id = when(at), "lidar"
                s.range_min, s.range_max, s.scan_time = 0.05, 12.0, 0.1
                s.ranges = [math.nan if r is None else float(r) for r in far]
                self._scan.publish(s)
            case _:
                raise ValueError(f"what's {[*m]}?")


def main(path: str) -> None:
    line = socket.socket(socket.AF_UNIX)
    line.connect(path)
    rclpy.init()
    bridge = Bridge(line)
    threading.Thread(target=rclpy.spin, args=(bridge,), daemon=True).start()
    with line.makefile("r") as lines:
        for one in lines:
            bridge.hear(json.loads(one))


if __name__ == "__main__":
    main(sys.argv[1])
