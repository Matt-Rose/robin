"""His made-up devices: microphones, cameras, the ports to his two boards and his lidar,
what installs updates, and what switches the Pi off. speaker_sim.py has the speaker, and
room_sim.py what the lidar and the gyro find."""

from collections import deque
from dataclasses import replace
from typing import TYPE_CHECKING

from listener_sim import made, sweeping

from robin.body.devices import Heard
from robin.body.gate import Picture
from robin.body.update import Answer, Found
from robin.body.wire import (
    PIECE,
    RATE,
    Eye,
    Package,
    Sound,
    Stage,
)
from robin.head_link import Sign
from robin.safety_link import decode

if TYPE_CHECKING:
    from body_sim import World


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


class SimPower:
    """What shuts the Pi down."""

    def __init__(self, world: World) -> None:
        self._w = world
        self.asked: list[int] = []  # ms

    def off(self) -> None:
        if not self._w.job.is_locked:
            self._w.wrong.append(f"{self._w.ms} ms: switched off during an update")
        self.asked.append(self._w.ms)
