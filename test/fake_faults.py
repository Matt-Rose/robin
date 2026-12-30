"""What can go wrong with the live fake body, begun and ended by name:

    fake.faults.begin("usb-gone")
    ...
    fake.faults.end("usb-gone")

The names are HARDWARE.md's, "What can fail, and what fails together", and order 68's.
Five are new: four for his two programs, and "battery-empty".

Call them from any thread. The program's own does it, within one round of its loop.
Several may be on at once, and ending one leaves the others as they are.
"""

import math
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

from fake_cameras import LooseEyes
from room import Leg
from shared_faults import KNOBS

if TYPE_CHECKING:
    from fake_body import Fake


class Off(Enum):
    """What isn't a knob of a simulator."""

    NETWORK = auto()  # nothing gets through, and nobody is told
    CALM = auto()  # the network gets through, but late, and now and then not at all
    FLOW = auto()  # it all gets through, but stands still for a second or two at times
    EYES = auto()
    LENSES = auto()  # both covered
    NEWS = auto()  # both cameras send one picture again and again
    SOUND = auto()  # microphones and speaker: the board has gone
    RIBBON = auto()  # the microphones only. The board is there
    SPEAKER = auto()  # its lead
    LEAD = auto()  # the safety controller's, on USB
    ANSWERS = auto()  # the lead is there, and nothing goes through it
    LIDAR = auto()  # its motor
    GYRO = auto()
    MAIN = auto()  # his main program isn't running
    MAIN_LOOP = auto()  # it is, but hangs
    DRIVER = auto()  # the program that drives isn't running
    DRIVER_LOOP = auto()
    FAREWELL = auto()  # the Mac isn't told that he has gone
    POWER = auto()  # both controllers start afresh when it's back
    WAY = auto()  # somebody stands in front of him


@dataclass(frozen=True)
class Fault:
    off: frozenset[Off] = frozenset()
    robot: dict[str, float] = field(default_factory=dict[str, float])  # its knobs
    head: dict[str, float] = field(default_factory=dict[str, float])


def _off(*what: Off) -> Fault:
    return Fault(frozenset(what))


def _shared(name: str) -> Fault:
    robot, head = KNOBS[name]
    return Fault(robot={robot: 1}, head={head: 1} if head else {})


_PI = frozenset({Off.MAIN, Off.DRIVER, Off.FAREWELL})
_NO_5V = {"no_5v": 1.0}
FAULTS: dict[str, Fault] = {
    **{name: _shared(name) for name in KNOBS},
    "switched-off": Fault(_PI | {Off.POWER}, _NO_5V, _NO_5V),
    "cut-off": Fault(_PI | {Off.POWER}, _NO_5V, _NO_5V),
    "usb-gone": _off(Off.EYES, Off.SOUND, Off.LEAD),
    "pi-restarts": Fault(_PI),
    "wifi-poor": _off(Off.CALM),
    "wifi-stalls": _off(Off.FLOW),
    "wifi-gone": _off(Off.NETWORK),
    "usb-lead-out": _off(Off.LEAD),
    "safety-silent": _off(Off.ANSWERS),
    "head-silent": Fault(head={"cut_to_pi": 1}),
    "drop-sensor-gone": Fault(robot={"dead_floor": 0}),
    "depth-sensor-gone": Fault(robot={"dead_depth": 0}),
    "floor-dark": Fault(robot={"blind_floor": 0}),
    "motor-gone": Fault(robot={"cut_rs485_left": 1}),
    "eye-covered": _off(Off.LENSES),
    "eye-frozen": _off(Off.NEWS),
    "microphone-ribbon": _off(Off.RIBBON),
    "speaker-lead": _off(Off.SPEAKER),
    "servo-gone": Fault(head={"turn.deaf": 1, "turn.mute": 1}),
    "lidar-stalls": _off(Off.LIDAR),
    "gyro-gone": _off(Off.GYRO),
    "battery-low": Fault(robot={"battery_mv": 12_300}),
    "battery-empty": Fault(robot={"battery_mv": 11_800}),
    "wheels-slip": Fault(robot={"grip_left": 1, "grip_right": 1}),
    "stop-button": Fault(robot={"button": 1}),
    "charger-in": Fault(robot={"charger": 1, "battery_mv": 14_000, "battery_ma": -700}),
    "picked-up": Fault(robot={"edge_on": 1, "edge_d": -1e6, "edge_drop": 400}),
    "someone-in-the-way": _off(Off.WAY),
    "main-program-hangs": _off(Off.MAIN_LOOP),
    "main-program-stops": _off(Off.MAIN),
    "driving-program-hangs": _off(Off.DRIVER_LOOP),
    "driving-program-stops": _off(Off.DRIVER),
}
# In HARDWARE.md or order 68, and not here.
NOT_YET = {
    "motor-fuse": "the simulator has no fuse",
    "servo-stalls": "try it in test_head_*.py, with the knobs of one servo",
    "servo-hot": "the same",
    "head-held": "the same",
    "neck-rod-off": "nothing in him can notice it",
    "battery-sags": "it's 0.3 s, and the simulator already sags when he pulls",
    "charger-out": "it's the end of charger-in",
    "mac-stops": "the Mac's end is whoever listens on the port",
}
# What a knob is when nothing is wrong, if it isn't 0.
NORMAL = {
    "battery_mv": 13_200,
    "battery_ma": 700,
    "dead_floor": -1,
    "dead_depth": -1,
    "blind_floor": -1,
    "grip_left": 1e9,
    "grip_right": 1e9,
    "edge_d": 1e9,
    "edge_drop": 180,
}
_WHEELS = {Off.LEAD, Off.ANSWERS, Off.LIDAR, Off.GYRO, Off.WAY}
_DRIVING = {Off.DRIVER, Off.DRIVER_LOOP}


class Faults:
    def __init__(self, fake: Fake) -> None:
        self._fake = fake
        self._asked: deque[tuple[str, bool]] = deque()
        self.on: frozenset[str] = frozenset()

    def begin(self, name: str) -> None:
        self._ask(name, True)

    def end(self, name: str) -> None:
        self._ask(name, False)

    def _ask(self, name: str, on: bool) -> None:
        if name in NOT_YET:
            raise ValueError(f"{name} can't be tried here: {NOT_YET[name]}")
        f = FAULTS[name]
        # What's shared, such as usb-gone, works without wheels too.
        only_theirs = f.robot and not f.head and not f.off
        if not self._fake.wheels and (
            only_theirs or f.off and f.off <= _WHEELS | _DRIVING
        ):
            raise ValueError(f"{name} needs the pretend floor: LiveWheels, or --wheels")
        if not self._fake.pretend and f.off & {Off.RIBBON, Off.SPEAKER}:
            raise ValueError(f"{name} needs the pretend sound card")
        if not isinstance(self._fake.camera, LooseEyes) and f.off & {
            Off.LENSES,
            Off.NEWS,
        }:
            raise ValueError(f"{name} needs the pretend cameras")
        self._asked.append((name, on))

    def off(self, what: Off) -> bool:
        return any(what in FAULTS[name].off for name in self.on)

    def obey(self) -> None:
        """Only the program's own thread may call this. One at a time: each has at least
        a round of the loop to do something."""
        if self._asked:
            name, on = self._asked.popleft()
            before = self.on
            self.on = before | {name} if on else before - {name}
            if self.on != before:
                self._change(before)

    def _change(self, before: frozenset[str]) -> None:
        fake, wheels = self._fake, self._fake.wheels
        for part, knobs, set_ in (
            ("robot", _knobs, wheels.robot.set if wheels else None),
            ("head", _knobs, fake.head.set),
        ):
            was, now = knobs(before, part), knobs(self.on, part)
            for knob in was.keys() | now.keys():
                if set_ and was.get(knob) != now.get(knob):
                    set_(knob, now.get(knob, NORMAL.get(knob, 0)))
        had = {x for name in before for x in FAULTS[name].off}
        has = {x for name in self.on for x in FAULTS[name].off}
        # The network first: nothing that the rest of it does may still be told.
        for what in sorted(had ^ has, key=lambda x: x is not Off.FAREWELL):
            fake.lose(what, what in has)

    def person(self) -> Leg:
        """Somebody's leg, a hand's breadth in front of his bumper."""
        wheels = self._fake.wheels
        assert wheels
        r, ahead = wheels.robot, 88 + 100 + 60
        x, y = r.x + ahead * math.cos(r.heading), r.y + ahead * math.sin(r.heading)
        return Leg(x, y, 60, 0, 1700)


def _knobs(names: frozenset[str], part: str) -> dict[str, float]:
    found: dict[str, float] = {}
    for name in sorted(names):
        found |= getattr(FAULTS[name], part)
    return found
