"""Between Robin's program and ROS 2, in ROS 2's own Python. It decides nothing: the
sums are in src/robin/interface/way.py, on the other end of the socket.

    pixi run python bridge.py SOCKET [mapping]

A line of JSON for each thing. To here: clock, odom, lidar, scan, cut (the same, but cut
short at whatever else is in his way), here (where he is on the map, about), fix
(exactly how his own reckoning lies on the map), goal, and cancel, which forgets the
goal. From here: go, which is what navigation asks of his wheels, in m/s and radians a
second; at, where ROS 2 thinks that he is on the map; ready, once all of navigation
runs; tries, how much it has done so far to get on again; way, each way that it finds,
a point every 0.1 m; no way, when it has looked and there's none; doing, "wait" or
"move", as it begins to do that in the hope that it helps; done; deaf, if one of its
programs no longer hears; and while a map is made, map: its size in cells, how wide each
is, its left lower corner, and what's in each, as ROS 2 has them: rows from the bottom,
-1 for unknown and 100 for a wall.
"""

import base64
import json
import math
import socket
import sys
import threading
import time

import rclpy
from action_msgs.msg import GoalStatus
from builtin_interfaces.msg import Time
from geometry_msgs.msg import (
    PoseWithCovarianceStamped,
    TransformStamped,
    TwistStamped,
)
from lifecycle_msgs.srv import GetState
from nav2_msgs.action import NavigateToPose
from nav2_msgs.msg import BehaviorTreeLog
from nav2_msgs.srv import ManageLifecycleNodes
from nav_msgs.msg import OccupancyGrid, Odometry, Path
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import LaserScan
from std_srvs.srv import Trigger
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

MANAGER = "/lifecycle_manager"
RESET, STARTUP = 3, 0  # what it can be asked for
ALL = "amcl planner_server controller_server behavior_server bt_navigator".split()
ASKS = 5.0  # s between asking each whether it hears, and that it may take to answer
DEAF = 3  # times running without an answer
LASTS = 0.5  # s that a fix still counts, until the next
APART = 0.1  # m between two points of a way
# The steps in patient.xml, as they begin, that are more than another look.
DOING = {"Wait": "wait", "BackUp": "move", "DriveOnHeading": "move"}
PATIENCE = 20.0  # s that they may take to start, before they're asked again


def when(at: float) -> Time:
    whole = math.floor(at)
    return Time(sec=whole, nanosec=int((at - whole) * 1e9))


class Bridge(Node):
    def __init__(self, line: socket.socket, mapping: bool) -> None:
        # The clock is the Pi's, or the pretend one's, and never this computer's.
        pi = Parameter("use_sim_time", Parameter.Type.BOOL, True)
        super().__init__("robin", parameter_overrides=[pi])
        self._line, self._one = line, threading.Lock()
        self._clock_out = self.create_publisher(Clock, "/clock", 10)
        self._odom = self.create_publisher(Odometry, "/odom", 20)
        self._scan = self.create_publisher(LaserScan, "/scan", qos_profile_sensor_data)
        self._cut = self.create_publisher(LaserScan, "/cut", qos_profile_sensor_data)
        self._moves, self._fixed = TransformBroadcaster(self), None
        self.create_subscription(TwistStamped, "/cmd_vel", self._go, 10)
        self._here = self.create_publisher(PoseWithCovarianceStamped, "/initialpose", 1)
        self.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", self._at, 5)
        if mapping:
            self.create_subscription(PoseWithCovarianceStamped, "/pose", self._at, 5)
            self.create_subscription(OccupancyGrid, "/map", self._map, 1)
        else:
            self.create_subscription(Path, "/plan", self._way, 5)
            self.create_subscription(
                BehaviorTreeLog, "/behavior_tree_log", self._step, 20
            )
        self._to = ActionClient(self, NavigateToPose, "/navigate_to_pose")
        self._goal, self._going, self._tries = 0, None, 0
        self._active = self.create_client(Trigger, f"{MANAGER}/is_active")
        self._manage = self.create_client(
            ManageLifecycleNodes, f"{MANAGER}/manage_nodes"
        )

        self._hears = (
            {}
            if mapping
            else {n: self.create_client(GetState, f"/{n}/get_state") for n in ALL}
        )

    def watch(self) -> None:
        """A program can go deaf: it runs, and it speaks, but no message reaches it any
        more. With Fast DDS they did, so this is in case it ever happens again."""
        missed = dict.fromkeys(self._hears, 0)
        while rclpy.ok():
            time.sleep(ASKS)
            ask = GetState.Request()
            asked = {n: c.call_async(ask) for n, c in self._hears.items()}
            end = time.monotonic() + ASKS
            for n, f in asked.items():
                if self._answer(f, max(0.0, end - time.monotonic())):
                    missed[n] = 0
                    continue
                self._hears[n].remove_pending_request(f)
                missed[n] += 1
                if missed[n] == DEAF:
                    self._say(deaf=n)

    def wait(self) -> None:
        """Until all of navigation runs. On a busy Mac one of them may answer the
        manager too late, and it doesn't try again by itself."""
        since = time.monotonic()
        while rclpy.ok():
            time.sleep(0.5)
            if not self._active.service_is_ready():
                continue
            f = self._active.call_async(Trigger.Request())
            if self._answer(f, 5) and f.result().success:
                self._say(ready=True)
                self.watch()
                return
            if time.monotonic() - since > PATIENCE:
                for command in RESET, STARTUP:
                    ask = ManageLifecycleNodes.Request(command=command)
                    self._answer(self._manage.call_async(ask), PATIENCE)
                since = time.monotonic()

    @staticmethod
    def _answer(f, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while not f.done() and time.monotonic() < end:
            time.sleep(0.05)
        return f.done()

    def _go(self, m: TwistStamped) -> None:
        self._say(go=[m.twist.linear.x, m.twist.angular.z])

    def _say(self, **what: object) -> None:
        with self._one:
            self._line.sendall(json.dumps(what).encode() + b"\n")

    def _at(self, m: PoseWithCovarianceStamped) -> None:
        p = m.pose.pose
        heading = 2 * math.atan2(p.orientation.z, p.orientation.w)
        at = m.header.stamp.sec + m.header.stamp.nanosec / 1e9
        self._say(at=[at, p.position.x, p.position.y, heading])

    def _map(self, m: OccupancyGrid) -> None:
        i = m.info
        cells = base64.b64encode(m.data.tobytes()).decode()  # a signed byte for each
        o = i.origin.position
        self._say(map=[i.width, i.height, i.resolution, o.x, o.y, cells])

    def _way(self, m: Path) -> None:
        points: list[list[float]] = []
        for one in m.poses:
            p = one.pose.position
            if not points or math.dist(points[-1], (p.x, p.y)) >= APART:
                points.append([p.x, p.y])
        if points:
            self._say(way=points)

    def _step(self, m: BehaviorTreeLog) -> None:
        for e in m.event_log:
            if e.node_name == "ComputePathToPose" and e.current_status == "FAILURE":
                self._say(**{"no way": True})
            elif e.node_name in DOING and e.previous_status == "IDLE":
                self._say(doing=DOING[e.node_name])

    def _set_out(self, x: float, y: float) -> None:
        self._goal += 1
        number = self._goal
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = "map"
        goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
        goal.pose.pose.orientation.w = 1.0

        def tried(m) -> None:
            n = m.feedback.number_of_recoveries
            if number == self._goal and n != self._tries:
                self._tries = n
                self._say(tries=n)

        def ended(f) -> None:
            if number == self._goal:
                there = f.result().status == GoalStatus.STATUS_SUCCEEDED
                self._say(done="there" if there else "gave up")

        def answered(f) -> None:
            if f.result().accepted:
                if number != self._goal:
                    f.result().cancel_goal_async()  # meanwhile it was forgotten
                    return
                self._going = f.result()
                f.result().get_result_async().add_done_callback(ended)
            else:
                self._say(done="refused")

        if not self._to.wait_for_server(10.0):
            self._say(done="nobody to ask")
            return
        self._tries = 0
        self._to.send_goal_async(goal, tried).add_done_callback(answered)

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
            case {"fix": [at, x, y, turned]}:
                t = TransformStamped()
                t.header.stamp, t.header.frame_id = when(at + LASTS), "map"
                t.child_frame_id = "odom"
                t.transform.translation.x, t.transform.translation.y = x, y
                t.transform.rotation.z = math.sin(turned / 2)
                t.transform.rotation.w = math.cos(turned / 2)
                self._moves.sendTransform(t)
            case {"lidar": [x, y, z]}:
                t = TransformStamped()
                t.header.frame_id, t.child_frame_id = "base_link", "lidar"
                r = t.transform
                r.translation.x, r.translation.y, r.translation.z = x, y, z
                r.rotation.w = 1.0
                self._fixed = StaticTransformBroadcaster(self)
                self._fixed.sendTransform(t)
            case {"here": [at, x, y, heading, sure]}:
                h = PoseWithCovarianceStamped()
                h.header.stamp, h.header.frame_id = when(at), "map"
                h.pose.pose.position.x, h.pose.pose.position.y = x, y
                h.pose.pose.orientation.z = math.sin(heading / 2)
                h.pose.pose.orientation.w = math.cos(heading / 2)
                h.pose.covariance[0] = h.pose.covariance[7] = sure**2
                h.pose.covariance[35] = min(0.1, (2 * sure) ** 2)
                self._here.publish(h)
            case {"cancel": _}:
                self._goal += 1
                if going := self._going:
                    self._going = None
                    going.cancel_goal_async()
            case {"goal": [x, y]}:
                self._set_out(x, y)
            case {"scan": [at, far]} | {"cut": [at, far]}:
                step = math.tau / len(far)
                s = LaserScan(angle_min=-math.pi, angle_increment=step)
                s.angle_max = math.pi - step
                s.header.stamp, s.header.frame_id = when(at), "lidar"
                s.range_min, s.range_max, s.scan_time = 0.05, 12.0, 0.1
                s.ranges = [math.nan if r is None else float(r) for r in far]
                (self._scan if "scan" in m else self._cut).publish(s)
            case _:
                raise ValueError(f"what's {[*m]}?")


def main(path: str, mapping: bool) -> None:
    line = socket.socket(socket.AF_UNIX)
    line.connect(path)
    rclpy.init()
    bridge = Bridge(line, mapping)
    threading.Thread(target=rclpy.spin, args=(bridge,), daemon=True).start()
    threading.Thread(target=bridge.wait, daemon=True).start()
    with line.makefile("r") as lines:
        for one in lines:
            bridge.hear(json.loads(one))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] == ["mapping"])
