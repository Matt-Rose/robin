"""The simulated robot stopping on the floor, with a simulated BNO085 on his back.

The safety controller is the real one and so is the Pi's Link. What the sensor feels
comes from how he really moves, which isn't what his wheels say when they slide."""

import math
import random
import struct
from dataclasses import dataclass, field

import numpy as np
from safety_sim import Robot

from bench.floor import Film
from robin.braking_run import Plan, record_still, record_stop
from robin.safety_link import Link

G = 9806.65


@dataclass
class Sensor:
    """A nod of `nod` degrees for each 1,000 mm/s^2, a bias, noise, and any mounting."""

    seed: int = 1
    nod: float = 0.7
    slope: float = 0.0  # degrees nose up, of the floor or of how it's fixed on
    bias: float = 15  # thousandths of g
    noise: float = 8
    ahead: tuple[str, int] = ("x", 1)
    tilt: tuple[str, int] = ("roll", -1)  # which its maker's own example suggests
    tells_tilt: float = 1.0  # 0: its angle never moves
    lost: float = 0.0  # the share that never arrive
    waiting: bytearray = field(default_factory=bytearray)
    index: int = 250
    pitch: float = 0.0

    def __post_init__(self) -> None:
        self.random = random.Random(self.seed)

    def make(self, gained: float, heading: float) -> None:
        """One reading. gained: mm/s^2, on average since the last."""
        self.pitch += (self.nod * gained / 1000 - self.pitch) * 0.3
        up = self.slope + self.pitch
        ahead = (gained + G * math.sin(math.radians(up))) / G * 1000 + self.bias
        values: dict[str, float] = {n: 0.0 for n in ("x", "y", "z", "pitch", "roll")}
        values["z"] = 1000 * math.cos(math.radians(up))
        values[self.ahead[0]] = self.ahead[1] * ahead
        for axis in "xyz":
            values[axis] += self.random.gauss(0, self.noise)
        told = self.slope + self.tells_tilt * self.pitch
        values[self.tilt[0]] = self.tilt[1] * told * 100
        yaw = math.degrees(heading) + 179.9 + self.random.gauss(0, 0.02)
        yaw = (yaw + 180) % 360 - 180  # about to wrap round
        self.index = (self.index + 1) & 0xFF
        body = bytes([self.index]) + struct.pack(
            "<6h",
            *(
                round(v)
                for v in (
                    yaw * 100,
                    *(values[n] for n in ("pitch", "roll", "x", "y", "z")),
                )
            ),
        )
        body += bytes(3)
        if self.random.random() >= self.lost:
            self.waiting += b"\xaa\xaa" + body + bytes([sum(body) & 0xFF])

    def read(self, size: int, /) -> bytes:
        data = bytes(self.waiting[:size])
        del self.waiting[:size]
        return data


class World:
    """The simulated robot as the Pi finds it: a port, a sensor, a clock."""

    def __init__(self, robot: Robot, sensor: Sensor) -> None:
        self.robot, self.sensor = robot, sensor
        self.link = Link(self, clock=self.clock, sleep=self.sleep)
        self.track: list[tuple[float, float]] = []  # s, mm: where he really was
        self._carried = 0.0

    def read(self, size: int, /) -> bytes:
        return self.robot.read()

    def write(self, data: bytes, /) -> None:
        self.robot.feed(data)

    def clock(self) -> float:
        return self.robot.t / 1000

    def sleep(self, seconds: float) -> None:
        for _ in range(round(seconds * 1000)):
            self.robot.step(1)
            self.track.append((self.clock(), self.robot.travel))
            if int(self.robot.t) % 10 == 3:
                now = self.robot.carried
                self.sensor.make((now - self._carried) * 100, self.robot.heading)
                self._carried = now

    def stop(self, plan: Plan) -> str:
        return record_stop(self.link, self.sensor, plan, self.clock, self.sleep)

    def still(self, nose_up: bool) -> str:
        level = self.sensor.slope
        self.sensor.slope += 5 if nose_up else 0
        text = record_still(self.sensor, nose_up, self.clock, self.sleep)
        self.sensor.slope = level
        return text

    def film(self, fps: float = 240, every: int = 2, off: float = 0.5) -> Film:
        """Read off by eye, to within half a mm, from the last stop."""
        track = np.array(self.track, dtype=np.float64)
        times, places = track[:, 0], track[:, 1]
        moving = np.flatnonzero(np.abs(np.diff(places)) > 0.02)
        ends = times[moving[-1]]
        shake = random.Random(self.sensor.seed)
        frames: dict[int, float] = {}
        for n in range(0, round(0.6 * fps), every):
            at = float(np.interp(ends - 0.45 + n / fps, times, places))
            frames[n] = round((900 - at + shake.uniform(-off, off)) * 2) / 2
        return Film(fps, frames)
