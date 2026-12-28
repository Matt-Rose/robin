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

from robin.body.reins import Reins
from robin.body.wire import Around, Missed, Seen, Trouble
from robin.head_link import Cause, Joint, Status as Head
from robin.safety_link import Battery, Fault, Hazard, Part, State, Status

LASTS = 1.0  # s that something is wrong before it's a symptom
MENDED = 5.0  # s that it's right again before it's over. A loose wire comes and goes
STARTING = 15.0  # s after the program's start in which nothing is said
SILENT = 1.0  # s without a word from the safety controller
RISING = 1.0  # s without another missed reading, and a sensor is back
REOPEN = 0.5  # s between tries to find the safety controller
SETTLES = LASTS + 0.5  # s that a board has to answer before its parts are sure again
OPEN = 5000  # mV at the motors, far below any battery: the relay has let go
LAST = 10  # beginnings whose times are told
COUNTS = 600.0  # s between two messages that have only new counts

type Symptom = tuple[str, str, str]  # part, side, what's wrong

DROP, DEPTH, BATTERY = "drop sensor", "depth sensor", "battery sensor"
MOTOR, RELAY, PROGRAM = "motor", "motor relay", "safety program"
SAFETY, SERVO, NECK = "safety controller", "neck servo", "neck"
DRIVER = "driving program"  # on the Pi: drive.py, which has these two as well
LIDAR, GYRO = "lidar", "gyro"
HEAD, MICROPHONES, CHIP, EYE = "head", "microphones", "sound chip", "eye"
RIBBON = "microphones' ribbon"  # to the board that they and the speaker are on
# The Pi's own: health.py. Each is one reading, so that each can be unsure by itself
HEAT, SPEED, FAN, SUPPLY = "Pi's heat", "Pi's speed", "Pi's fan", "Pi's supply"
WIFI = "Wi-Fi"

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
    again: set[Symptom] = field(default_factory=set[Symptom])  # these began anew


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
    """Listens to the safety controller, through drive.py, which has its port."""

    def __init__(
        self, find: Callable[[], Reins] | None, clock: Callable[[], float]
    ) -> None:
        """`find` is None where there's none, such as on a Mac."""
        self._find, self._clock = find, clock
        self.link: Reins | None = None
        self._status: Status | None = None
        self._open_at = -math.inf
        self._heard = clock()
        self._before = dict.fromkeys(Part, 0)  # the link's counts, at the last look
        self._rose = dict[Part, float]()  # when each count last went up, since named
        self.missed = dict.fromkeys(Part, 0)  # while it wasn't at fault
        self.releases = self.release = 0  # how often the relay let go. The last, in ms
        self._letting_go = self._by_hand = False
        self._crashed = False

    @property
    def at(self) -> float:
        """When that came out of the port."""
        return self.link.at if self.link else 0.0

    @property
    def around(self) -> list[Around]:
        """What the lidar and the gyro found, new at this look."""
        return self.link.around if self.link else []

    @property
    def lidar_turns(self) -> bool:
        """Or it may."""
        d = self.link.devices if self.link else None
        return d is not None and d.turning

    @property
    def answers(self) -> bool:
        return self._status is not None and self._clock() - self._heard <= SILENT

    @property
    def status(self) -> Status | None:
        """The last that it said, however long ago."""
        return self._status

    def look(self, found: Found) -> None:
        if self._find is None:
            return
        now = self._clock()
        try:
            if self.link is None and now >= self._open_at:
                self._open_at = now + REOPEN
                self.link = self._find()
                self._before = dict.fromkeys(Part, 0)
            if self.link and self.link.poll():
                self._listen(self.link, now)
        except OSError, ValueError:  # it says what this has never heard of
            self.link = None
        if self.link and now - self.link.alive > SILENT:
            found.there.add((DRIVER, "", "no answer"))
            found.unsure |= BEHIND_SAFETY | {SAFETY, LIDAR, GYRO}
            return
        if self.link and (d := self.link.devices):
            both = (LIDAR, d.lidar), (GYRO, d.gyro)
            found.there |= {(part, "", what) for part, what in both if what}
        else:
            found.unsure |= {LIDAR, GYRO}
        s = self._status
        if s is None or now - self._heard > SILENT:
            found.unsure |= BEHIND_SAFETY
            if now - self._heard > SILENT:
                found.there.add((SAFETY, "", "no answer"))
            return
        found.unsure |= _unnamed(s)
        found.there |= self._symptoms(s, now)
        if self._crashed:
            self._crashed = False
            found.again.add(STOPS[Hazard.WATCHDOG])

    def _listen(self, link: Reins, now: float) -> None:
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
        if old and s.boot != old.boot and Hazard.WATCHDOG in s.causes:
            self._crashed = True  # the cause may still be there from the last time
        if old and s.boot == old.boot:
            self._time(old, s)
        else:
            self._letting_go = False

    def _time(self, old: Status, s: Status) -> None:
        """Count each time that the relay lets go after a run, once it really has: until
        then the status has the time before. By hand it's sooner, and that's right."""
        if s.state is State.RUN:
            self._letting_go = False
            return
        if old.state is State.RUN:
            self._letting_go, self._by_hand = True, False
        hand = Hazard.STOP_BUTTON | Hazard.CHARGER
        self._by_hand |= bool((s.hazards | s.causes) & hand)
        if self._letting_go and s.relay_mv < OPEN:
            self._letting_go = False
            if not self._by_hand:
                self.releases, self.release = self.releases + 1, s.release_ms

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


def _unnamed(s: Status) -> set[str]:
    """Sensors of which one is silent, and it doesn't say which. It names none that may
    still be starting, or that wait while another is being set up."""
    kinds = {
        DROP: (Hazard.FLOOR_SILENT in s.hazards, range(Part.DEPTH_UP)),
        DEPTH: (Hazard.DEPTH_SILENT in s.hazards, range(Part.DEPTH_UP, Part.BATTERY)),
        BATTERY: (s.battery is Battery.UNKNOWN, (Part.BATTERY,)),
    }
    return {
        kind
        for kind, (silent, parts) in kinds.items()
        if silent and not any(s.faults & 1 << p for p in parts)
    }


@dataclass
class _Kept:
    since: float | None = None  # when it was first seen, if it's there now
    fine: float | None = None  # when it was first seen to have gone, if it has
    there: bool = False
    began: tuple[float, ...] = ()  # the last few, the newest first
    times: int = 0

    def begin(self, when: float) -> None:
        self.there, self.times = True, self.times + 1
        self.began = (when, *self.began)[:LAST]


class Symptoms:
    """Which of them have lasted, and how often each has begun."""

    def __init__(self, clock: Callable[[], float], starting: float = STARTING) -> None:
        self._clock = clock
        self._started = clock()
        self._ready = self._started + starting
        self._run = f"{random.getrandbits(64):016x}"
        self._kept: dict[Symptom, _Kept] = {}
        self._unsure: dict[str, float] = {}  # when each last couldn't be asked
        self._told: Trouble | None = None
        self._told_at = 0.0

    def tick(self, found: Found, connected: bool) -> None:
        now = self._clock()
        if not connected:
            self._told = None
        self._unsure |= dict.fromkeys(found.unsure, now)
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
                    k.begin(k.since)
                elif k.there and x in found.again:
                    k.begin(now)
            else:
                k.fine = now if k.fine is None else k.fine
                if not k.there or now - k.fine >= MENDED:
                    k.there, k.since = False, None

    def news(self, safety: Safety) -> Trouble | None:
        """Everything, if any of it is new to the Mac. Call it only while connected. At
        first the devices are still being opened, so nothing is said until that's over:
        the Mac goes by what it heard last."""
        now = self._clock()
        if now < self._ready:
            return None
        m = Trouble(
            self._run,
            tuple(
                Seen(*x, k.there, k.times, tuple(now - t for t in k.began))
                for x, k in sorted(self._kept.items())
                if k.times
            ),
            # Not at once: what's wrong with them takes a moment to show.
            tuple(sorted(p for p, at in self._unsure.items() if now - at < SETTLES)),
            tuple(Missed(*NAMES[p], n) for p, n in safety.missed.items() if n),
            now - self._started,
            safety.releases,
            safety.release,
        )
        if (old := self._told) and _same(m, old):
            if m.missed == old.missed or now < self._told_at + COUNTS:
                return None
        self._told, self._told_at = m, now
        return m


def _same(a: Trouble, b: Trouble) -> bool:
    def key(m: Trouble) -> object:
        seen = [(s.part, s.side, s.what, s.there, s.times) for s in m.seen]
        return seen, m.unsure, m.releases

    return key(a) == key(b)
