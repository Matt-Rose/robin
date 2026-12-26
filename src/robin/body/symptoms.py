"""What's wrong with him, as far as the Pi can see. The Mac keeps the history, and says
what's broken and what's only suspected: faults.py.

A symptom is a part, its side, and what's wrong with it. One bad reading isn't one, and
nor is anything that a person does: the stop button, the charger, a bump, an edge, or a
hand on his head. Design: body/README.md, "What's wrong with him".
"""

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from robin.body.wire import Missed, Seen, Trouble
from robin.head_link import Cause, Joint, Status as Head
from robin.safety_link import Battery, Fault, Hazard, Link, Part, State, Status

LASTS = 1.0  # s that something is wrong before it's a symptom
MENDED = 5.0  # s that it's right again before it's over. A loose wire comes and goes
STARTING = 15.0  # s after the program's start in which nothing is said
SILENT = 1.0  # s without a word from the safety controller
RISING = 1.0  # s without another missed reading, and a sensor is back
REOPEN = 0.5  # s between tries to find the safety controller
COUNTS = 600.0  # s between two messages that have only new counts

type Symptom = tuple[str, str, str]  # part, side, what's wrong

DROP, DEPTH, BATTERY = "drop sensor", "depth sensor", "battery sensor"
MOTOR, RELAY, PROGRAM = "motor", "motor relay", "safety program"
SAFETY, SERVO, NECK = "safety controller", "neck servo", "neck"
HEAD, MICROPHONES, CHIP, EYE = "head", "microphones", "sound chip", "eye"

# What each board's silence says nothing about
BEHIND_HEAD = {SERVO, NECK}
BEHIND_SAFETY = {DROP, DEPTH, BATTERY, MOTOR, RELAY, PROGRAM}

NAMES: dict[Part, tuple[str, str]] = {
    Part.DROP_FL_OUTER: (DROP, "front left, outer"),
    Part.DROP_FL_INNER: (DROP, "front left, inner"),
    Part.DROP_FR_INNER: (DROP, "front right, inner"),
    Part.DROP_FR_OUTER: (DROP, "front right, outer"),
    Part.DROP_REAR_LEFT: (DROP, "rear left"),
    Part.DROP_REAR_RIGHT: (DROP, "rear right"),
    Part.DROP_WHEEL_LEFT: (DROP, "behind the left wheel"),
    Part.DROP_WHEEL_RIGHT: (DROP, "behind the right wheel"),
    Part.DEPTH_UP: (DEPTH, "looking up"),
    Part.DEPTH_DOWN: (DEPTH, "looking down"),
    Part.BATTERY: (BATTERY, ""),
    Part.MOTOR_LEFT: (MOTOR, "left"),
    Part.MOTOR_RIGHT: (MOTOR, "right"),
}
MOTORS = {
    Fault.MOTOR_LEFT_ERROR: (MOTOR, "left", "error"),
    Fault.MOTOR_RIGHT_ERROR: (MOTOR, "right", "error"),
    Fault.MOTOR_LEFT_RUNAWAY: (MOTOR, "left", "runaway"),
    Fault.MOTOR_RIGHT_RUNAWAY: (MOTOR, "right", "runaway"),
}
STOPS = {
    Hazard.RELAY_STUCK: (RELAY, "", "stuck"),
    Hazard.RELAY_TIMING: (RELAY, "", "timing"),
    Hazard.RELAY_UNSEEN: (RELAY, "", "no power"),
    Hazard.RELAY_LOCKED: (RELAY, "", "locked"),
    Hazard.WATCHDOG: (PROGRAM, "", "crashed"),
    Hazard.LOOP_LATE: (PROGRAM, "", "late"),
}
JOINTS = ("nod", "tilt", "turn")


@dataclass
class Found:
    """What one look at everything finds."""

    there: set[Symptom] = field(default_factory=set[Symptom])
    unsure: set[str] = field(default_factory=set[str])  # parts that can't be asked now


def look_at_neck(s: Head, found: Found) -> None:
    for j, side in enumerate(JOINTS):
        for cause, what in ((Cause.ERROR_NOD, "error"), (Cause.LIMIT_NOD, "limits")):
            if s.causes & cause << j:
                found.there.add((SERVO, side, what))
        # A silent servo that's limp raises no event, but its joint says so.
        known = s.causes & (Cause.ERROR_NOD | Cause.LIMIT_NOD) << j
        if s.causes & Cause.SILENT_NOD << j or s.joints[j] is Joint.FAULT and not known:
            found.there.add((SERVO, side, "silent"))
    if Cause.HOT in s.causes:
        found.there.add((NECK, "", "hot"))


class Safety:
    """Listens to the safety controller. It never says a word to it."""

    def __init__(
        self, find: Callable[[], Link] | None, clock: Callable[[], float]
    ) -> None:
        """`find` is None where there's none, such as on a Mac."""
        self._find, self._clock = find, clock
        self._link: Link | None = None
        self._status: Status | None = None
        self._open_at = -math.inf
        self._heard = clock()
        self._before = dict.fromkeys(Part, 0)  # the link's counts, at the last look
        self._rose = dict[Part, float]()  # when each count last went up, since named
        self.missed = dict.fromkeys(Part, 0)  # while it wasn't at fault
        self.release = 0  # ms that the relay last took. 0: not seen yet

    def look(self, found: Found) -> None:
        if self._find is None:
            return
        now = self._clock()
        try:
            if self._link is None and now >= self._open_at:
                self._open_at = now + REOPEN
                self._link = self._find()
                self._before = dict.fromkeys(Part, 0)
            if self._link and self._link.poll():
                self._listen(self._link, now)
        except OSError, ValueError:  # it's gone, or says what this has never heard of
            self._link = None
        s = self._status
        if s is None or now - self._heard > SILENT:
            found.unsure |= BEHIND_SAFETY
            if now - self._heard > SILENT:
                found.there.add((SAFETY, "", "no answer"))
            return
        found.there |= self._symptoms(s, now)

    def _listen(self, link: Link, now: float) -> None:
        s = link.status
        assert s
        old, self._status, self._heard = self._status, s, now
        for part in Part:
            more = link.missed[part] - self._before[part]
            self._before[part] = link.missed[part]
            if not s.faults & 1 << part:
                self.missed[part] += more
                self._rose.pop(part, None)
            elif more:
                self._rose[part] = now
        by_hand = (s.hazards | s.causes) & (Hazard.STOP_BUTTON | Hazard.CHARGER)
        if old and s.release_ms and s.release_ms != old.release_ms and not by_hand:
            self.release = s.release_ms  # by hand it lets go sooner, and that's right

    def _symptoms(self, s: Status, now: float) -> set[Symptom]:
        there = {(*NAMES[p], "silent") for p in Part if self._silent(p, s, now)}
        there |= {x for fault, x in MOTORS.items() if fault in s.faults}
        why = s.hazards | s.causes
        if Hazard.RELAY_LOCKED in why:
            why &= ~Hazard.RELAY_TIMING  # it's what locked it
        return there | {x for hazard, x in STOPS.items() if hazard in why}

    def _silent(self, p: Part, s: Status, now: float) -> bool:
        """While he's stopped, a part stays named until somebody acknowledges it. Is it
        still silent? A motor without power can't show that, but a sensor can."""
        if not s.faults & 1 << p:
            return False
        if s.state is not State.STOPPED or p >= Part.MOTOR_LEFT:
            return True
        if p is Part.BATTERY:
            still = s.battery is Battery.UNKNOWN
        else:
            kind = Hazard.DEPTH_SILENT if p >= Part.DEPTH_UP else Hazard.FLOOR_SILENT
            still = kind in s.hazards
        # One that has never spoken isn't missed, so its count says nothing.
        return still and now - self._rose.get(p, now) < RISING


@dataclass
class _Kept:
    since: float | None = None  # when it was first seen, if it's there now
    fine: float | None = None  # when it was first seen to have gone, if it has
    there: bool = False
    began: float = 0
    times: int = 0


class Symptoms:
    """Which of them have lasted, and how often each has begun."""

    def __init__(self, clock: Callable[[], float], starting: float = STARTING) -> None:
        self._clock = clock
        self._ready = clock() + starting
        self._run = f"{random.getrandbits(64):016x}"
        self._kept: dict[Symptom, _Kept] = {}
        self._unsure: set[str] = set()
        self._told: Trouble | None = None
        self._told_at = 0.0

    def tick(self, found: Found, connected: bool) -> None:
        now = self._clock()
        if not connected:
            self._told = None
        self._unsure = found.unsure
        for x in found.there:
            self._kept.setdefault(x, _Kept())
        for x, k in self._kept.items():
            if x[0] in found.unsure:
                k.fine = None
                if not k.there:
                    k.since = None
            elif x in found.there:
                k.fine = None
                k.since = now if k.since is None else k.since
                started = now >= self._ready
                if not k.there and now - k.since >= LASTS and started:
                    k.there, k.began, k.times = True, k.since, k.times + 1
            else:
                k.fine = now if k.fine is None else k.fine
                if not k.there or now - k.fine >= MENDED:
                    k.there, k.since = False, None

    def news(self, missed: dict[Part, int], release: int) -> Trouble | None:
        """Everything, if any of it is new to the Mac. Call it only while connected. At
        first the devices are still being opened, so nothing is said until that's over:
        the Mac goes by what it heard last."""
        now = self._clock()
        if now < self._ready:
            return None
        m = Trouble(
            self._run,
            tuple(
                Seen(*x, k.there, k.times, now - k.began)
                for x, k in sorted(self._kept.items())
                if k.times
            ),
            tuple(sorted(self._unsure)),
            tuple(Missed(*NAMES[p], n) for p, n in missed.items() if n),
            release,
        )
        if (old := self._told) and _same(m, old):
            if m.missed == old.missed or now < self._told_at + COUNTS:
                return None
        self._told, self._told_at = m, now
        return m


def _same(a: Trouble, b: Trouble) -> bool:
    def key(m: Trouble) -> object:
        seen = [(s.part, s.side, s.what, s.there, s.times) for s in m.seen]
        return seen, m.unsure, m.release

    return key(a) == key(b)
