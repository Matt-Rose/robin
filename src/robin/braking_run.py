"""One stop on the floor, recorded on the Pi, to measure how quickly he slows.

He stands still, drives straight at a steady speed, and then this stops sending. The
safety controller brakes by itself 200 ms later. bench/floor.py does the sums, on the
Mac. How a person does it: bench/README.md, "Braking on the floor".

Each call makes ONE stop. A person starts every one, with a hand on the stop button.
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, NamedTuple, Protocol as Interface

from robin.safety_link import DIRECTIONAL, Hazard, Link, State, Status

STILL, DRIVE, SILENT = 1.0, 1.5, 2.0  # s
READY = 5.0  # s, at most, until the motors have power
TICK, SEND = 0.005, 0.02  # s


class Reading(NamedTuple):
    """From a BNO085 in serial mode (UART-RVC), a hundred a second. Its maker doesn't
    say which way is positive, or which angle goes with which axis: bench/floor.py
    finds out."""

    number: int  # 0 to 255
    yaw: int  # 0.01 degrees
    pitch: int
    roll: int
    x: int  # thousandths of g, with gravity in them
    y: int
    z: int


class Readings:
    """Finds the readings in what arrives, and drops the damaged ones."""

    SIZE = 19

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[Reading]:
        self._buffer += data
        found: list[Reading] = []
        while len(self._buffer) >= self.SIZE:
            p = bytes(self._buffer[: self.SIZE])
            if p[:2] != b"\xaa\xaa" or sum(p[2:18]) & 0xFF != p[18]:
                del self._buffer[0]
                continue
            words = (
                int.from_bytes(p[i : i + 2], "little", signed=True)
                for i in range(3, 15, 2)
            )
            found.append(Reading(p[2], *words))
            del self._buffer[: self.SIZE]
        return found


class Source(Interface):
    def read(self, size: int, /) -> bytes: ...


@dataclass(frozen=True)
class Plan:
    speed: int  # mm/s, less than 0 in reverse
    floor: str  # a letter. What it stands for is private
    battery: str  # "full" or "low"
    dusty: bool = False
    simulated: bool = False

    def __post_init__(self) -> None:
        # The results are public, and the kinds of floor would describe a home.
        if len(self.floor) != 1 or not "A" <= self.floor <= "Z":
            raise ValueError("name the floor with one capital letter")
        if self.battery not in ("full", "low"):
            raise ValueError("the battery is full or low")
        if self.speed == 0:
            raise ValueError("he has to move")


class NotReady(Exception):
    """He won't drive, and why is for a person to look at."""


class _Recorder:
    def __init__(self, head: dict[str, Any], clock: Callable[[], float]) -> None:
        self._lines = [json.dumps(head)]
        self._clock = clock
        self._readings = Readings()

    def line(self, **what: Any) -> None:
        self._lines.append(json.dumps({"t": round(self._clock(), 5)} | what))

    def sensor(self, source: Source) -> None:
        for reading in self._readings.feed(source.read(4096)):
            self.line(sensor=reading)

    def status(self, s: Status) -> None:
        self.line(
            status={
                "ms": s.uptime_ms,
                "state": s.state.name,
                "causes": int(s.causes),
                "limits": int(s.limits),
                "odometer": s.odometer,
                "battery_mv": s.battery_mv,
            }
        )

    @property
    def text(self) -> str:
        return "\n".join(self._lines) + "\n"


def record_stop(
    link: Link,
    source: Source,
    plan: Plan,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
    looked: bool = False,
) -> str:
    """The recording, as lines of JSON. Nothing is written: the Pi's card can't be.

    looked: the person starting it says that he's back in place with nothing wrong. It's
    needed after he has been lifted or bumped, or the stop button pressed."""
    ready(link, clock, sleep, looked)
    recorder = _Recorder({"stop": asdict(plan)}, clock)
    discard(source)
    stopped = False
    for speed, lasts in ((0, STILL), (plan.speed, DRIVE), (None, SILENT)):
        if stopped and speed is not None:
            continue
        until, send_at = clock() + lasts, clock()
        while (now := clock()) < until:
            before = link.status
            if speed is not None and now >= send_at:
                send_at = now + SEND
                recorder.line(sent=speed)
                link.drive(speed, speed)
            else:
                link.poll()
            if link.status is not None and link.status is not before:
                recorder.status(link.status)
            recorder.sensor(source)
            if speed is not None and link.status and link.status.state != State.RUN:
                stopped = True  # by something else, so go quiet at once
                break
            sleep(TICK)
    return recorder.text


def discard(source: Source) -> None:
    """All that has queued up since the last recording, which may be minutes of it."""
    while source.read(4096):
        pass


def ready(
    link: Link,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
    looked: bool = False,
) -> None:
    """Powers the motors. By itself, the only stop that it clears is the one that the
    last run ended with. If a person has looked, it also clears what they may have done
    in moving or holding him, once that's over. Anything else is a fault."""
    mine = Hazard.LINK_LOST
    if looked:
        mine |= DIRECTIONAL | Hazard.STOP_BUTTON | Hazard.PUSHING
    until = clock() + READY
    while clock() < until:
        link.poll()
        s = link.status
        if s and s.state == State.STOPPED:
            if s.causes & ~mine:
                raise NotReady(f"he stopped for another reason: {s.causes.name}")
            if s.hazards & DIRECTIONAL:  # clear() would let him creep away from it
                raise NotReady(f"it's still there: {s.hazards.name}")
            link.park()  # it has to hear from the Pi again first
            link.clear()
        else:
            link.drive(0, 0)
            if link.status and link.status.state == State.RUN:
                return
        sleep(SEND)
    raise NotReady("his motors never got power")


def record_still(
    source: Source,
    nose_up: bool,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> str:
    """Standing on the level, or with his front wheels on a book. bench/floor.py learns
    from the two which way round the sensor is."""
    recorder = _Recorder({"still": "nose up" if nose_up else "level"}, clock)
    discard(source)
    until = clock() + 2.0
    while clock() < until:
        recorder.sensor(source)
        sleep(TICK)
    return recorder.text
