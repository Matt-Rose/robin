"""A simulated body: the real program (robin.body), with the head controller's real
decisions, and a made-up network, Mac, microphones and cameras, on a made-up clock.

    w = World(seed=1)
    w.run(500)                  # ms. Long enough to connect
    w.say_name(); w.run(300)
    w.mac.say(Eyes(Eye.RIGHT)); w.run(1000)
    w.wrong                     # what left when it shouldn't have. Must be empty

`World(pico=Robot())` adds the safety controller's real decisions, on a made-up floor.
`World(pico=Robot(), sensing=True)` puts walls round that, and a lidar and gyro on him.

listener_sim.py judges each byte as it leaves by what the simulated lights show at that
moment. mac_sim.py has the network and the Mac, devices_sim.py his devices, and
random_sim.py makes anything happen at any time.
"""

import random
from bisect import bisect_right
from collections import Counter, deque
from dataclasses import dataclass, field

from devices_sim import (
    LidarPort,
    PicoPort,
    Port,
    SimCameras,
    SimJob,
    SimMicrophones,
    SimPost,
    SimPower,
)
from head_sim import Head, cfg
from listener_sim import own_face, seen, stands_for
from mac_sim import Net, SimMac, SimPipe
from room_sim import Pose, PretendGyro, PretendLidar
from safety_sim import Robot
from speaker_sim import SimSpeaker

from robin.body.around import Fitted, Sensors
from robin.body.drive import Program
from robin.body.health import Reading
from robin.body.main import Body
from robin.body.reins import Reins
from robin.body.wire import (
    DEPTH,
    GYRO,
    HEADER,
    LIDAR,
    SOUND,
    STILL,
    VIDEO,
    Channel,
    Sound,
    Stay,
    Step,
)
from robin.head_link import HeadLink, Rgb, Sign

# A Pi that's all right, and warm enough for its fan to turn
WELL = Reading(52.0, False, 1, 3000, False, -55)


@dataclass
class World:
    seed: int = 0
    ms: int = 0
    wrong: list[str] = field(default_factory=list[str])
    left: Counter[int] = field(default_factory=Counter[int])  # whole messages, by kind
    names: list[float] = field(default_factory=list[float])  # when each really ended
    closed: list[float] = field(default_factory=list[float])  # nothing newer may leave
    outings: list[float] = field(default_factory=list[float])  # when he moved, or was
    # asked to
    pico: Robot | None = None
    sensing: bool = False  # has he a lidar and a gyro?

    def __post_init__(self) -> None:
        self.random = random.Random(self.seed)
        self._firsts = random.Random(~self.seed)
        self.head = Head(seed=self.seed % 1000 + 1)
        self._now = self.head.clock()
        self._lights: list[Rgb] = []
        self.net = Net()
        self.pipes: list[SimPipe] = []
        self.mac = SimMac(self)
        self.microphones = SimMicrophones(self)
        self.cameras = SimCameras(self)
        self.speaker = SimSpeaker(self.clock)
        self.job = SimJob(self)
        self.power = SimPower(self)
        self.lines: dict[Step, bytes] = {}  # his recordings
        self.recent: deque[Sound] = deque(maxlen=150)
        self.unplugged = self.pico_unplugged = False
        self.pi = WELL  # what its own kernel says
        self.from_pico = bytearray()
        self.news: deque[bytes] = deque()  # to the main program
        self.orders: deque[bytes] = deque()  # to the one that drives
        self.driver_stuck = False
        self.stuck = False  # the loop hangs, but the deadman still runs
        self.visible = Sign(0)
        self._dark_at: int | None = None  # both eyes were lit until then
        self._doubts: list[str] = []
        self._told = Sign(0)  # what the head was last asked to show
        self.lidar = PretendLidar(self.pose, seed=self.seed)
        if self.pico and self.sensing:
            self.pico.room = self.lidar.room  # so he can bump into it too
        self.gyro = PretendGyro(self.pose, self._speed, self.seed)
        self.fitted = Fitted()
        self.lidar_unplugged = False  # from the Pi's end
        self.start_driver()
        self.since = dict.fromkeys(Sign, float("inf"))
        self.start()

    def clock(self) -> float:
        return self._now

    def start(self) -> None:
        """Start the program, afresh. Whatever it had is gone, as after a crash."""
        for pipe in self.pipes:
            pipe.cut()
        self.pipes = []
        gone, self.cameras = self.cameras.gone, SimCameras(self)
        self.cameras.gone = gone
        self.speaker.stop()
        self.body = Body(
            "robin-1",
            "0",
            lambda: HeadLink(Port(self), self.clock, first=self._first()),
            self.microphones,
            self.cameras,
            self.speaker,
            self._dial,
            self.job,
            self._reins if self.pico else None,
            self.clock,
            seed=self.seed,
            power=self.power,
            lines=self.lines,
            health=lambda: self.pi,
        )

    def start_driver(self) -> None:
        post = SimPost(self.orders, self.news)
        sensors = None
        if self.sensing:
            sensors = Sensors(
                self.clock,
                self.fitted,
                lambda: LidarPort(self),
                lambda: self.gyro,
                self.gyro,
            )
        self.driver = Program(lambda: PicoPort(self), post, self.clock, sensors)

    def pose(self) -> Pose:
        return (self.pico.x, self.pico.y, self.pico.heading) if self.pico else (0, 0, 0)

    def _speed(self) -> float:
        return self.pico.carried if self.pico else 0

    def _reins(self) -> Reins:
        return Reins(SimPost(self.news, self.orders), self.clock)

    def _first(self) -> int:
        """Where a new program starts counting commands: anywhere, but repeatably."""
        return self._firsts.randrange(1 << 16)

    def _dial(self, channel: Channel) -> SimPipe:
        pipe = SimPipe(self, channel)
        self.pipes = [p for p in self.pipes if not p.closed] + [pipe]
        return pipe

    def check_the_gate(self, data: bytes) -> None:
        if data[0] in (LIDAR, GYRO, DEPTH):
            if not self.body.attention.looking:
                self.wrong.append(f"{self.ms} ms: what's around him, while he's asleep")
            signs = Sign.EYES | Sign.EARS if data[0] == GYRO else Sign.EYES
            if not signs & self.body.gate.holding:
                self.wrong.append(f"{self.ms} ms: the deadman wasn't told of {signs!r}")
        if data[0] not in (SOUND, VIDEO, STILL):
            return
        a = self.body.attention
        if a.state.value != 2 and (data[0] == SOUND or not a.out):
            self.wrong.append(f"{self.ms} ms: sent while {a.state}, out: {a.out}")
        kind, _, flags, _, _ = HEADER.unpack_from(data)
        if stands_for(kind, flags) not in self.body.gate.holding:
            self.wrong.append(f"{self.ms} ms: sent before the deadman was told")

    def step(self) -> None:
        """1 ms."""
        self.ms += 1
        self.head.step(1)
        self._now = self.head.clock()
        if (lights := self.head.lights) != self._lights:
            self._lights = lights
            self._see(seen(lights))
        elif self._dark_at is not None:
            self._see(seen(lights))
        for pipe in self.pipes:
            self.mac.step(pipe, pipe.step())
        if self.sensing:
            self.lidar.step()
            self.gyro.step()
        if self.ms % 10 == 0:
            if self.pico:
                self._step_pico(self.pico)
            if self.mac.staying and self.ms % 1000 == 0:
                self.mac.say(Stay(20))
            if not self.stuck:
                self.body.tick()
                self.cameras.check()
            if self.ms % 100 == 0:
                self.job.step()
        elif self.ms % 2 == 0 and not self.stuck:
            self.body.between()
        if self.pico and self.ms % 19 == 0 and not self.driver_stuck:
            self.driver.tick()
        if self.ms % 20 == 0:
            self.body.gate.guard()

    def _step_pico(self, r: Robot) -> None:
        if r.enable or r.ack:
            r.feed(r.pi.command(int(r.left), int(r.right), r.enable, r.ack))
        r.step(10)
        if r.speed > 2:
            self.outings.append(self.clock())
        data = r.read()
        r.pi.feed(data)
        self.from_pico += data
        del self.from_pico[:-4096]  # as Linux does, when nobody reads it

    def _see(self, signs: Sign) -> None:
        """Eyes that go dark may be blinking, closing or failing, and only time tells. A
        blink is dark for 200 ms at most. What's wrong if it wasn't one is kept until
        then."""
        if Sign.EYES in signs:
            self._dark_at = None
            self._doubts.clear()
        elif Sign.EYES in self.visible:
            if self._dark_at is None:
                self._dark_at = self.ms
            longest = cfg("blink") + cfg("draw_every")
            blinking = not own_face(self._lights)
            if blinking and self.ms - self._dark_at <= longest:
                signs |= Sign.EYES
            else:
                self._dark_at = None
                self.wrong += self._doubts
                self._doubts.clear()
        self.visible = signs
        for sign in self.since:
            on = sign in signs
            self.since[sign] = min(self.since[sign], self._now) if on else float("inf")

    def was_out(self, taken: float) -> bool:
        """Had he moved, or been asked to, in the 20 s before that?"""
        i = bisect_right(self.outings, taken + 1e-9)
        return i > 0 and taken - self.outings[i - 1] <= 20.1

    def told_the_head(self, signs: Sign) -> None:
        """If he closes his eyes in the middle of a blink, they were open until now."""
        if Sign.EYES in self._told and Sign.EYES not in signs:
            self._doubts.clear()
        self._told = signs

    def need(self, sign: Sign, otherwise: str) -> None:
        """Something is happening that people must be able to see."""
        if sign not in self.visible:
            self.wrong.append(otherwise)
        elif sign is Sign.EYES and self._dark_at is not None:
            self._doubts.append(otherwise)

    def run(self, ms: int) -> None:
        for _ in range(ms):
            self.step()

    def say_name(self, sure_after: float = 0.3) -> None:
        self.microphones.name(sure_after)

    def wake(self) -> None:
        """Connect, say his name, and wait until he's awake."""
        self.run(500)
        self.say_name()
        self.run(700)
        assert self.body.attention.state.value == 2, self.body.attention

    def got[T](self, kind: type[T]) -> list[T]:
        return [m for m in self.mac.heard if isinstance(m, kind)]
