"""The simulated Robin in the invented home, joined to ROS 2 as the Mac would join the
real one: his messages in, and requests to move out."""

import json
import math
import socket
import time
from collections.abc import Callable
from pathlib import Path

from body_sim import World
from interface_home import BEGIN, home
from safety_sim import Robot

from robin.body.shape import LIDAR
from robin.body.wire import Allow, Eye, Eyes, Gyro, Slice, Wheels
from robin.interface.way import Odometry, Scan, Turns

FASTEST = 0.25  # m/s
QUIET = 0.3  # s after which navigation's last word no longer counts


class Way:
    """`bridge` is called with where to listen, and has to start interface/way/."""

    def __init__(self, seed: int, path: Path, bridge: Callable[[Path], None]) -> None:
        self.w = World(seed, pico=Robot(battery_mv=13_200), sensing=True)
        assert self.w.pico
        self.w.lidar.room = self.w.pico.room = home()
        self.odometry = Odometry()
        self.turns = Turns(self.odometry)
        self.wanted = 0.0, 0.0  # by navigation, m/s and radians a second
        self.wanted_at = -math.inf
        self._last: tuple[float, float, float] | None = None
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(str(path))
            s.listen(1)
            s.settimeout(30)
            bridge(path)
            self.line, _ = s.accept()
        self.line.setblocking(False)
        self._unread = b""
        self.sent = 0
        self.last: Scan | None = None
        self.tell(lidar=[x / 1000 for x in LIDAR])

    def tell(self, **what: object) -> None:
        self.line.setblocking(True)
        # inf isn't JSON, but Python's writes and reads it.
        self.line.sendall(json.dumps(what).encode() + b"\n")
        self.line.setblocking(False)

    def set_off(self) -> None:
        self.w.run(1200)
        self.w.mac.say(Allow(True))
        self.w.mac.going = 0, 0.01
        self.w.run(100)
        self.w.mac.say(Eyes(Eye.RIGHT))
        self.w.run(2500)
        self.w.mac.heard.clear()

    @property
    def pose(self) -> tuple[float, float, float]:
        """Where he really is, in m."""
        x, y, heading = self.w.pose()
        return (x + BEGIN[0]) / 1000, (y + BEGIN[1]) / 1000, heading

    def step(self, ms: int = 10) -> None:
        self.w.run(ms)
        heard, self.w.mac.heard = self.w.mac.heard, []
        for m in heard:
            match m:
                case Gyro():
                    self.odometry.gyro(m)
                case Slice():
                    self.turns.add(m)
                case Wheels():
                    self._wheels(m)
                case _:
                    pass
        self.tell(clock=self.w.clock())
        self._hear()

    def _wheels(self, m: Wheels) -> None:
        p, was = self.odometry.wheels(m), self._last
        speed = (m.speed[0] + m.speed[1]) / 2000
        turn = (p.heading - was[2]) / (p.at - was[0]) if was and p.at > was[0] else 0.0
        self._last = p.at, 0.0, p.heading
        self.tell(odom=[p.at, p.x, p.y, p.heading, speed, turn])
        for scan in self.turns.ready():
            self.tell(scan=[scan.at, scan.far])
            self.sent += 1
            self.last = scan

    def _hear(self) -> None:
        try:
            self._unread += self.line.recv(1 << 16)
        except BlockingIOError:
            return
        *whole, self._unread = self._unread.split(b"\n")
        for one in whole:
            self.wanted = tuple(json.loads(one)["go"])
            self.wanted_at = self.w.clock()

    def obey(self) -> None:
        """Pass on what navigation wants, if it's fresh."""
        fresh = self.w.clock() - self.wanted_at < QUIET
        speed, turn = self.wanted if fresh else (0.0, 0.0)
        self.w.mac.going = 1000 * speed, turn

    def by_hand(self, x: float, y: float) -> bool:
        """Drive towards there, in mm, as a person would who sees him. There yet?"""
        px, py, heading = self.pose
        dx, dy = x / 1000 - px, y / 1000 - py
        if math.hypot(dx, dy) < 0.08:
            return True
        off = math.remainder(math.atan2(dy, dx) - heading, math.tau)
        speed = 0.0 if abs(off) > 0.5 else FASTEST * math.cos(off)
        self.w.mac.going = 1000 * speed, max(-0.9, min(0.9, 2 * off))
        return False


class Pace:
    """Keeps a simulation to so many times real time, so that ROS 2 can follow."""

    def __init__(self, times: float, clock: Callable[[], float]) -> None:
        self._times, self._clock = times, clock
        self._began, self._from = time.monotonic(), clock()

    def wait(self) -> None:
        due = self._began + (self._clock() - self._from) / self._times
        time.sleep(max(0.0, due - time.monotonic()))
