"""A simulated body: the real program (robin.body), with the head controller's real
decisions, and a made-up network, Mac, microphones and cameras, on a made-up clock.

    w = World(seed=1)
    w.run(500)                  # ms. Long enough to connect
    w.say_name(); w.run(300)
    w.mac.say(Eyes(Eye.RIGHT)); w.run(1000)
    w.wrong                     # what left when it shouldn't have. Must be empty

`World(pico=Robot())` adds the safety controller's real decisions, on a made-up floor.
`World(pico=Robot(), sensing=True)` puts walls round that, and a lidar and gyro on him.

`Listener` sits on the wire. It judges each byte as it leaves by what the simulated
lights show at that moment, and by the time written inside the sound or picture when it
was made. It never asks the program what it believes.
"""

import os
import random
import struct
import subprocess
import sys
from bisect import bisect_right
from collections import Counter, deque
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path

from head_sim import Head, cfg
from room_sim import Pose, PretendGyro, PretendLidar
from safety_sim import Robot

from robin.body.around import Fitted, Sensors
from robin.body.drive import Program
from robin.body.face import amber
from robin.body.gate import Identity, Picture
from robin.body.health import Reading
from robin.body.mac import Assembler
from robin.body.main import Body, Heard
from robin.body.reins import Reins
from robin.body.update import Answer, Found
from robin.body.voice import MOST
from robin.body.wire import (
    ALIVE,
    DEPTH,
    GYRO,
    HEADER,
    LIDAR,
    PIECE,
    RATE,
    SOUND,
    STILL,
    VIDEO,
    VOICE_RATE,
    Alive,
    Blinks,
    Channel,
    Charge,
    Counted,
    Decoder,
    Drive,
    Eye,
    EyeLook,
    Eyes,
    FromMac,
    Hello,
    Hush,
    Kept,
    Look,
    Message,
    Move,
    Movement,
    Package,
    Refused,
    Sleep,
    Sound,
    Speak,
    SpeakEnd,
    Stage,
    Stay,
    Step,
    Still,
    Update,
    Updates,
    Voice,
    Welcome,
    Wheels,
    encode,
)
from robin.head_link import HeadLink, Rgb, Sign
from robin.safety_link import decode

_TRUTH = struct.Struct("<dd")  # inside every made-up sound and picture: when, twice


def made(taken: float, size: int) -> bytes:
    """Sound or a picture that says, all through, when it was made."""
    return _TRUTH.pack(taken, taken) * (size // _TRUTH.size)


def own_face(lights: list[Rgb]) -> bool:
    """The board's: one amber light in the middle of the mouth. It can't hear the Pi, so
    dark eyes aren't blinking."""
    dark = (0, 0, 0)
    return lights[16:] == [dark] * 3 + [(60, 25, 0)] + [dark] * 4


def seen(lights: list[Rgb]) -> Sign:
    """What a person can tell from the lights, by the head's README, "Signs"."""
    signs = Sign(0)
    right, left, mouth = lights[0:8], lights[8:16], lights[16:24]
    if all(b > 0 and r == g == 0 for r, g, b in (mouth[0], mouth[7])):
        signs |= Sign.EARS
    if any(map(any, right)) and any(map(any, left)):
        signs |= Sign.EYES
    for ring, sign in ((right, Sign.STILL_RIGHT), (left, Sign.STILL_LEFT)):
        if all(r == g == b > 0 for r, g, b in ring):
            signs |= sign
    return signs


def stands_for(kind: int, flags: int) -> Sign:
    """The light that a message of this kind needs."""
    if kind == SOUND:
        return Sign.EARS
    if kind == VIDEO:
        return Sign.EYES
    return Sign.STILL_LEFT if flags & 2 else Sign.STILL_RIGHT


# ---- the network ----


@dataclass
class Net:
    up: int = 5000  # bytes a ms, for each connection. 40 Mbit/s
    delay: int = 3  # ms, each way
    stalled: bool = False  # nothing moves, and nobody is told
    away: bool = False  # nothing connects either


class SimPipe:
    """A connection with the same promises as TlsPipe."""

    def __init__(self, world: World, channel: Channel) -> None:
        self._w = world
        self.channel = channel
        self.closed = ""
        self.sent = self._left = 0
        self._opens = world.ms + 3 * world.net.delay
        self._up: deque[tuple[int, bytes]] = deque()  # when it arrives, what
        self._down: deque[tuple[int, bytes]] = deque()
        self._waiting = bytearray()
        self._acks: deque[tuple[int, int]] = deque()
        self._gone = 0
        self._judge = Listener(world)
        self.decoder = Decoder()  # the Mac's
        self.unread = b""
        self.said = 0.0  # when the Mac last said something here

    @property
    def ready(self) -> bool:
        w = self._w
        return not self.closed and w.ms >= self._opens and not w.net.away

    @property
    def gone(self) -> int:
        return self._gone

    def send(self, data: bytes) -> None:
        if not self.closed:
            self._w.check_the_gate(data)
            self._waiting += data
            self.sent += len(data)

    @property
    def trip(self) -> float:
        return 2 * self._w.net.delay / 1000

    def receive(self) -> bytes:
        found = b""
        if self._w.net.stalled:
            return found
        while self._down and self._down[0][0] <= self._w.ms:
            found += self._down.popleft()[1]
        return found

    def cut(self) -> None:
        self.closed = self.closed or "cut"
        self._waiting.clear()

    def reply(self, data: bytes) -> None:
        self._down.append((self._w.ms + self._w.net.delay, data))

    def step(self) -> bytes:
        """1 ms. What arrives at the Mac."""
        net, ms = self._w.net, self._w.ms
        if net.stalled:
            return b""
        if part := bytes(self._waiting[: net.up]):
            del self._waiting[: net.up]
            self._left += len(part)
            self._judge.hear(part)
            self._up.append((ms + net.delay, part))
            self._acks.append((ms + 2 * net.delay, self._left))
        while self._acks and self._acks[0][0] <= ms:
            self._gone = self._acks.popleft()[1]
        found = b""
        while self._up and self._up[0][0] <= ms:
            found += self._up.popleft()[1]
        return found


BEFORE_SOUND = 2  # bytes of direction, ahead of the sound itself


class Listener:
    """Someone listening on the wire, who can also see the lights."""

    def __init__(self, world: World) -> None:
        self._w = world
        self._buffer = bytearray()
        self._last = -1.0  # when the last piece of sound was taken

    def hear(self, part: bytes) -> None:
        self._buffer += part
        kinds: set[int] = set()
        while len(self._buffer) >= HEADER.size:
            kind, _, flags, length, _ = HEADER.unpack_from(self._buffer)
            whole = len(self._buffer) >= HEADER.size + length
            if kind in (LIDAR, GYRO, DEPTH):
                by_ears = kind == GYRO and Sign.EARS in self._w.visible
                sign = Sign.EARS if by_ears else Sign.EYES
                self._w.need(sign, f"{self._w.ms} ms: the room left without {sign!r}")
            if kind in (SOUND, VIDEO, STILL):
                self._judge(kind, flags, whole, length)
                kinds.add(kind)
            if not whole:
                break
            del self._buffer[: HEADER.size + length]

    def _judge(self, kind: int, flags: int, whole: bool, length: int) -> None:
        w = self._w
        w.left[kind] += whole
        if kind == SOUND and whole:
            at = _TRUTH.unpack_from(self._buffer, HEADER.size + BEFORE_SOUND)[0]
            if at <= self._last:
                w.wrong.append(f"{w.ms} ms: sound from {at} s, again or out of order")
            self._last = at
        sign = stands_for(kind, flags)
        w.need(sign, f"{w.ms} ms: {sign!r} left without its light")
        if not whole:
            return
        start = HEADER.size + (BEFORE_SOUND if kind == SOUND else 4)
        taken = _TRUTH.unpack_from(self._buffer, start)[0]
        if kind != SOUND and w.was_out(taken):
            return
        if not any(name <= taken + 1e-9 for name in w.names):
            w.wrong.append(f"{w.ms} ms: {sign!r} from {taken} s, before his name")
        last = max((n for n in w.names if n <= taken + 1e-9), default=0)
        if any(last < closed < taken for closed in w.closed):
            w.wrong.append(f"{w.ms} ms: {sign!r} from {taken} s, after he'd closed")
        if kind != SOUND and taken < w.since[sign]:
            w.wrong.append(f"{w.ms} ms: {sign!r} taken at {taken} s, before its light")


# ---- the Mac ----


class SimMac:
    """Answers as mac.py does, on the made-up clock."""

    def __init__(self, world: World) -> None:
        self._w = world
        self.heard: list[Message | Picture] = []
        self.refuse = ""
        self.away = False
        self.staying = True  # say `stay` whenever it's due
        self._stay_at = 0.0
        self.updates = Updates((), False, "")  # what it answers
        self.kept: Kept | None = None  # of his battery
        self._pictures = Assembler()
        self.seen = 0.0  # `at` of the newest Wheels
        self.going: tuple[float, float] | None = None  # speed and turn, to ask for
        self.asked = -1.0  # `seen` of its newest request to move

    def drive(self) -> None:
        if self.going:
            self.say(Drive(self.seen, *self.going))
            if any(self.going):
                self.asked = self.seen

    def say(self, m: FromMac) -> None:
        if isinstance(m, Drive) and (m.speed or m.turn):
            self._w.outings.append(self._w.clock())
        for pipe in self._w.pipes:
            if pipe.channel is Channel.TALK and not pipe.closed:
                pipe.reply(encode(m))

    def step(self, pipe: SimPipe, data: bytes) -> None:
        pipe.unread += data
        if self.away:  # its program hangs. Its system still takes what comes
            return
        now = self._w.clock()
        data, pipe.unread = pipe.unread, b""
        for m in pipe.decoder.feed(data):
            if isinstance(m, Hello):
                pipe.reply(encode(Refused(self.refuse) if self.refuse else Welcome()))
                pipe.said = now
            elif isinstance(m, Alive):
                pass
            elif isinstance(m, Update):
                self.heard.append(m)
                noted = m.id if m.stage is Stage.STARTING else ""
                pipe.reply(encode(replace(self.updates, noted=noted)))
            elif isinstance(m, Charge):
                self.heard.append(m)
                if m.asking:
                    pipe.reply(encode(Counted(self.kept)))
                else:
                    self.kept = m.kept
            elif isinstance(m, Wheels):
                self.heard.append(m)
                self.seen = m.at
                self.drive()
            elif isinstance(m, Sound) or not hasattr(m, "picture"):
                self.heard.append(m)
            elif p := self._pictures.add(m):  # pyright: ignore[reportArgumentType]
                self.heard.append(p)
        if pipe.said and now - pipe.said >= ALIVE:
            pipe.said = now
            pipe.reply(encode(Alive()))


# ---- the program that installs ----


class SimJob:
    """Has something to install when `offer` is called, and begins 0.1 s after it may,
    as the real one does. From then on, people must see the updating light."""

    def __init__(self, world: World) -> None:
        self._w = world
        self.found: Found | None = Found()
        self.is_locked = True
        self.answers: list[Answer] = []
        self.began: list[int] = []  # ms

    def offer(self, id: str = "a", *names: str) -> None:
        packages = tuple(Package(n, "1", "2") for n in names or ("libc6",))
        self.found = Found(Stage.READY, id, packages, card="card-1")

    def read(self) -> Found | None:
        return self.found

    def write(self, a: Answer, /) -> None:
        self.answers.append(a)

    def locked(self) -> bool:
        return self.is_locked

    def step(self) -> None:
        f = self.found
        if f is None or not self.answers:
            return
        a = self.answers[-1]
        fresh = self._w.clock() - a.at < 2
        if f.stage is Stage.READY and a.go == f.id and fresh:
            self.found = replace(f, stage=Stage.APPLYING)
            self.is_locked = False
            self.began.append(self._w.ms)
            if not sweeping(self._w.head.lights):
                self._w.wrong.append(f"{self._w.ms} ms: began without the light")
            self._w.closed.append(self._w.clock())  # he doesn't listen from here on

    def finish(self) -> None:
        """As after the restart: the card is locked, and it says which went in."""
        assert self.found
        self.found = Found(Stage.WAITING, last=self.found.id, card="card-1")
        self.is_locked = True


def sweeping(lights: list[Rgb]) -> bool:
    """The updating light: one bright amber light on the mouth. The head's own face has
    one too, half as bright. The head lets a still's white eye finish its second under
    an update, so the eyes don't count."""
    lit = [x for x in lights[16:24] if any(x)]
    return len(lit) == 1 and amber(lit[0]) and lit[0][0] > 90


class SimPower:
    """What shuts the Pi down."""

    def __init__(self, world: World) -> None:
        self._w = world
        self.asked: list[int] = []  # ms

    def off(self) -> None:
        if not self._w.job.is_locked:
            self._w.wrong.append(f"{self._w.ms} ms: switched off during an update")
        self.asked.append(self._w.ms)


# ---- the devices ----


class SimMicrophones:
    def __init__(self, world: World) -> None:
        self._w = world
        self.here = True
        self.speech = True
        self.chip = True
        self.flat = False  # its ribbon is off
        self._name: float | None = None
        self._next = 0.0

    def name(self, sure_after: float) -> None:
        """His name ends now. The wake word program is sure of it a little later."""
        self._w.names.append(self._w.clock())
        self._name = self._w.clock() + sure_after

    def read(self, awake: bool, /) -> Heard | None:
        now = self._w.clock()
        if not self.here:
            self._name, self._next = None, now
            return None
        pieces: list[Sound] = []
        self._next = max(self._next, now - 3)  # what the device itself would keep
        while self._next + PIECE <= now:
            size = round(RATE * PIECE) * 2
            where = round(self._next * 10) % 90 if self.speech else None
            data = made(self._next, size)
            p = Sound(data, self._next, speech=self.speech, direction=where)
            pieces.append(p)
            self._next += PIECE
        self._w.recent.extend(pieces)
        if self._name is None or now < self._name:
            return Heard(pieces, self.speech, chip=self.chip, flat=self.flat)
        name, self._name = self._w.names[-1], None
        # The real one keeps the last few seconds, and gives what came after his name.
        # This one gives some of what came before it too, to see that it's refused.
        kept = [p for p in self._w.recent if p.taken > name - 0.5]
        return Heard(kept, self.speech, name, 20.0, 0.9, self.chip)


class SimCameras:
    """One frame every 100 ms, which takes 30 ms to arrive. A still takes 400. As real
    ones may, it starts by handing over an old picture that it still had."""

    def __init__(self, world: World) -> None:
        self._w = world
        self.gone: set[Eye] = set()
        self.size = 60_000
        self.slow = 0.4  # s for a still
        self._taking: tuple[float, Sign] | None = None  # until when, with which light
        self.watching: Eye | None = None
        self.old: list[float] = []  # when the old ones were taken
        self._next = 0.0
        self.coming: list[tuple[float, Picture]] = []

    def watch(self, eye: Eye | None) -> None:
        if eye != self.watching:
            now = self._w.clock()
            self.watching, self._next = eye, now
            if eye:
                old = now - 0.15
                self.old.append(old)
                self.coming.append((now, Picture(made(old, self.size), old, eye)))

    def still(self, eye: Eye) -> None:
        sign = Sign.STILL_LEFT if eye is Eye.LEFT else Sign.STILL_RIGHT
        now = self._w.clock()
        taken = now + self.slow - 0.1
        self._taking = taken, sign
        jpeg = made(taken, 10 * self.size)
        self.coming.append((now + self.slow, Picture(jpeg, taken, eye, True)))

    def give_up(self) -> None:
        """The camera closes. A picture that it had already taken may still turn up."""
        now = self._w.clock()
        self._taking = None
        self.coming = [c for c in self.coming if not c[1].still or c[1].taken <= now]

    def check(self) -> None:
        """Is a camera running without its light?"""
        if self._taking and self._w.clock() > self._taking[0]:
            self._taking = None
        if self.watching:
            self._running(Sign.EYES)
        if self._taking:
            self._running(self._taking[1])

    def _running(self, sign: Sign) -> None:
        self._w.need(sign, f"{self._w.ms} ms: a camera ran without {sign!r}")

    def missing(self) -> set[Eye]:
        return self.gone

    def read(self) -> list[Picture]:
        now = self._w.clock()
        if self.watching and now >= self._next and self.watching not in self.gone:
            self._next = now + 0.1
            p = Picture(made(now, self.size), now, self.watching)
            self.coming.append((now + 0.03, p))
        ready = [p for at, p in self.coming if at <= now]
        self.coming = [(at, p) for at, p in self.coming if at > now]
        return [p for p in ready if p.eye not in self.gone]


class SimSpeaker:
    """Plays what it's given at the right pace. People hear it `late` seconds later."""

    def __init__(self, clock: Callable[[], float], late: float = 0.04) -> None:
        self._clock = clock
        self._late = late
        self.here = True
        self.heard = b""  # all that it was ever given, less what was stopped
        self._runs: list[tuple[float, int]] = []  # when each unbroken part begins

    def play(self, data: bytes, /) -> None:
        now = self._clock()
        start = now + self._late
        if self._runs and self._end() > start:
            at, n = self._runs.pop()
            self._runs.append((at, n + len(data) // 2))
        else:
            self._runs.append((start, len(data) // 2))
        self.heard += data

    def _end(self) -> float:
        at, n = self._runs[-1]
        return at + n / VOICE_RATE

    def _count(self) -> int:
        since = [(self._clock() - at, n) for at, n in self._runs]
        return sum(min(max(round(s * VOICE_RATE), 0), n) for s, n in since)

    def played(self) -> int | None:
        return self._count() if self.here else None

    def stop(self) -> None:
        unheard = sum(n for _, n in self._runs) - self._count()
        self.heard = self.heard[: len(self.heard) - 2 * unheard]
        self._runs.clear()


class Port:
    """The head's serial port, which can be unplugged."""

    def __init__(self, world: World) -> None:
        self._w = world
        while world.head.read(4096):
            pass  # as pyserial does: what came before it was opened is lost

    def read(self, size: int = 1, /) -> bytes:
        if self._w.unplugged:
            raise OSError("unplugged")
        return self._w.head.read(size)

    def write(self, data: bytes, /) -> int:
        if self._w.unplugged:
            raise OSError("unplugged")
        if packet := decode(data[:-1]):
            self._w.told_the_head(Sign(packet[5]))
        return self._w.head.write(data)


class PicoPort:
    """The safety controller's, on USB."""

    def __init__(self, world: World) -> None:
        self._w = world
        world.from_pico.clear()

    def read(self, size: int = 1, /) -> bytes:
        if self._w.pico_unplugged:
            raise OSError("unplugged")
        found = bytes(self._w.from_pico[:size])
        del self._w.from_pico[:size]
        return found

    def write(self, data: bytes, /) -> None:
        w = self._w
        assert w.pico
        if w.pico_unplugged:
            raise OSError("unplugged")
        order = decode(data[:-1])
        if order is None or order[4] & 2:
            w.wrong.append(f"{w.ms} ms: told the safety controller {order}")
        if not (w.pico.enable or w.pico.ack):  # or else the test itself drives him
            w.pico.feed(data)


class LidarPort:
    def __init__(self, world: World) -> None:
        self._w = world

    def read(self, size: int = 1, /) -> bytes:
        if self._w.lidar_unplugged:
            raise OSError("unplugged")
        return self._w.lidar.read(size)

    def write(self, data: bytes, /) -> None:
        if self._w.lidar_unplugged:
            raise OSError("unplugged")
        self._w.lidar.write(data)


class SimPost:
    """The sockets between his two programs. As on Linux, few packets wait."""

    def __init__(self, mine: deque[bytes], theirs: deque[bytes]) -> None:
        self._mine, self._theirs = mine, theirs
        mine.clear()

    def send(self, packet: bytes, /) -> None:
        if len(self._theirs) < 11:
            self._theirs.append(packet)

    def read(self) -> list[bytes]:
        found = list(self._mine)
        self._mine.clear()
        return found


# ---- all of it ----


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


# ---- anything, at any time ----


def any_look(r: random.Random) -> Look:
    """Mostly sensible, and sometimes far beyond what a look may be."""

    def number(low: float, high: float) -> float:
        if r.random() < 0.05:
            return r.choice([-1e300, -1, 0, 7, 1e300])
        return r.choice([low, high, r.uniform(low, high), r.uniform(low, high)])

    def colour() -> tuple[int, int, int]:
        top = r.choice([0, 4, 60, 255, 255, 1000])
        if r.random() < 0.02:
            top = 10**400
        return r.randint(0, top), r.randint(0, top), r.randint(0, top)

    def eye() -> EyeLook:
        lids = number(0, 1), number(0, 1)
        return EyeLook(
            colour(), number(0, 1), *lids, number(-1, 1), number(-1, 1), number(0, 1)
        )

    blinks = Blinks(
        r.choice([0, 0.1, 1, 3]),
        number(0, 1),
        r.choice([0.04, 0.2, 1]),
        r.choice([None, None, *Eye]),
    )
    mouth = (colour(), colour(), colour(), colour(), colour(), colour())
    return Look(
        eye(),
        eye(),
        r.choice(list(Movement)),
        number(0, 2),
        r.choice([0, 0.3, 1]),
        blinks,
        r.choice([None, mouth]),
        (number(-30, 30), number(-30, 30)),
    )


def any_move(r: random.Random) -> Move:
    angle = r.uniform(-40, 40), r.uniform(-25, 25), r.uniform(-130, 130)
    speed = r.uniform(5, 90)
    if r.random() < 0.05:
        speed = r.choice([-1e307, -1, 0, 1e307])
        angle = angle[0], r.choice([-1e307, 1e307]), angle[2]
    return Move(angle, (speed, speed, speed))


def any_voice(r: random.Random) -> list[FromMac]:
    """Something to say, or part of it, or what makes no sense."""
    piece = Voice(r.randbytes(2 * r.choice([1, 480, 960, 960, 5000])))
    whole = [piece] * r.randrange(0, 60)
    if r.random() < 0.05:
        whole = [Voice(bytes(60_000))] * round(MOST * VOICE_RATE / 30_000 + 1)
    answers = r.choice([None, r.uniform(0, 9), -1e300])
    speak = Speak(r.randrange(100), answers, r.random() < 0.3)
    parts: list[FromMac] = [speak, *whole, SpeakEnd()]
    return parts if r.random() < 0.7 else r.choice([parts[1:], parts[:-1], [Hush()]])


def random_run(seed: int, ms: int = 6000) -> tuple[list[str], Counter[int]]:
    """Messages, faults and names at random moments. What was wrong, and what left."""
    w = World(seed)
    r = w.random
    w.net = Net(r.choice([100, 500, 5000]), r.choice([1, 3, 10, 40]))
    ends: list[tuple[int, str]] = []  # when each fault is over

    def fault(name: str, longest: int) -> None:
        ends.append((w.ms + r.randrange(20, longest), name))
        begin(name)

    def begin(name: str) -> None:
        change(name, True)

    def change(name: str, on: bool) -> None:
        if name in ("cut_to_board", "cut_to_pi", "board_dead"):
            w.head.set(name, on)
        elif name in ("lose", "garble"):
            w.head.set(name, on * r.choice([0.02, 0.2, 0.6]))
        elif name in ("unplugged", "stuck"):
            setattr(w, name, on)
        elif name == "microphones":
            w.microphones.here = not on
        elif name == "camera":
            w.cameras.gone = {r.choice(list(Eye))} if on else set()
        elif name == "mac":
            w.mac.away = on
        else:
            setattr(w.net, name, on)

    def happen() -> None:
        match r.randrange(28):
            case 0 | 1 | 2 | 3:
                w.say_name(r.uniform(0.05, 0.6))
            case 4 | 5 | 6:
                w.mac.say(Eyes(r.choice([Eye.RIGHT, Eye.LEFT, None])))
            case 7 | 8 | 9:
                w.mac.say(Still(r.choice(list(Eye))))
            case 10:
                w.mac.say(Sleep())
            case 11:
                w.start()
            case 12:
                fault(r.choice(["stalled", "away", "mac"]), 2500)
            case 13 | 14 | 15:
                fault(r.choice(["cut_to_board", "cut_to_pi", "unplugged"]), 1500)
            case 16:
                fault(r.choice(["lose", "garble"]), 1500)
            case 17:
                fault("stuck", 1500)
            case 18:
                fault(r.choice(["microphones", "camera"]), 1000)
            case 19 | 20:
                w.mac.say(any_look(r))
            case 21 | 22:
                w.mac.say(any_move(r))
            case 23 | 24:
                for m in any_voice(r):
                    w.mac.say(m)
            case 25:
                w.mac.updates = Updates((), True, "")
                w.job.offer("b", r.choice(["libc6", "robin"]))
            case 26:
                if w.job.began:
                    w.job.finish()
            case _:
                w.net.up = r.choice([5, 100, 500, 5000])

    w.run(r.randrange(200, 600))
    w.say_name(r.uniform(0.05, 0.6))
    looking = w.ms + 700  # by now he's awake, if nothing has gone wrong yet
    following = w.ms + r.choice([r.randrange(1, 800), r.randrange(800, 2000)])
    while w.ms < ms:
        if w.ms == looking:
            w.mac.say(Eyes(r.choice(list(Eye))))
            if r.random() < 0.5:
                w.mac.say(Still(r.choice(list(Eye))))
        if w.ms == following:
            happen()
            # Often two at almost the same moment: that's where the mistakes are.
            following = w.ms + r.choice([1, r.randrange(1, 60), r.randrange(1, 800)])
        for end, name in ends:
            if end == w.ms:
                change(name, False)
        w.step()
    return [f"seed {seed}: {x}" for x in w.wrong], w.left


def random_runs(seeds: Iterable[int]) -> tuple[list[str], Counter[int]]:
    """Many of them, on every processor, or as many as ROBIN_WORKERS says."""
    wrong: list[str] = []
    left: Counter[int] = Counter()
    workers = int(os.environ.get("ROBIN_WORKERS", 0)) or None
    with ProcessPoolExecutor(workers) as pool:
        for bad, sent in pool.map(random_run, seeds, chunksize=5):
            wrong += bad
            left += sent
    return wrong, left


# ---- certificates ----


def certificate(
    folder: Path, name: str, days: tuple[int, int] = (2020, 2050)
) -> Identity:
    """A new one, made with the environment's own openssl. The days are years."""
    me = Identity(folder / f"{name}.pem", folder / f"{name}.key")
    command = f"{sys.prefix}/bin/openssl req -x509 -newkey ec -noenc -subj /CN={name}"
    command += " -pkeyopt ec_paramgen_curve:prime256v1"
    command += f" -not_before {days[0]}0101000000Z -not_after {days[1]}0101000000Z"
    files = ["-out", str(me.certificate), "-keyout", str(me.key)]  # may have spaces
    subprocess.run([*command.split(), *files], check=True, capture_output=True)
    return me
