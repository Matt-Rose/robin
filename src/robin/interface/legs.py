"""His wheels, for his mind to use: what `Legs` in between.py says.

Something else finds the way (`Finder`: ROS 2, in navigator.py, or a pretend one). This
passes on what it wants of his wheels, answering each of his `Wheels`, and is what
decides that a trip is over. The safety controller still has the last word.

**A trip ends for good.** He's told 0 at once, the finder is told to forget it, and only
another `go` begins one. He isn't told to move at all unless there's a trip.

**It doesn't trust the finder:** what it asked for counts for 0.3 s, never leads into a
marked place, and counts only while what his lidar sees fits the map.

Nothing here says where he is, or the name of a place, to a log or in what it raises.
"""

import math
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from robin.between import Going, Legs, Why
from robin.body.shape import FASTEST, LIDAR
from robin.body.wire import (
    ASLEEP,
    DARK,
    FORBIDDEN,
    LOW,
    Allow,
    Clear,
    Drive,
    Eye,
    Eyes,
    Gyro,
    Slice,
    Wheels,
    Wish,
)
from robin.interface.maps import Floor, NoMap, Stands
from robin.interface.way import Odometry, OnTheMap, Place, Plan, Scan, Turns

STEP = 0.02  # s between two ticks while there's a finder
FRESH = 0.3  # s that what the finder asked for counts
SILENT = 1.5  # s without his wheels' figures. Twice a second is the least
DARKNESS = 10.0  # s that his eyes may take to light up
TURNS = 0.4  # rad/s, when he looks round
FASTEST_TURN = 0.9
SURE = 5  # scans running that fit, before he believes where he is
AGAIN = 5.0  # s before he's told once more where he may be
SEARCH = 40.0  # s of looking round, and then he's lost
DOUBT = 1.5  # s without one that fits, and he stands still and looks round
LOST = 10.0  # s of that
STARTS = 90.0  # s that the finder may take to be ready
LONGEST = 300.0  # s for a whole trip
CLOSE = 0.3  # m from the place, or he isn't there, whatever the finder says
SOON = 0.6  # s that he may still roll on for after a request
GLANCE = 8.0  # s of standing still before he looks to each side
KEEPS = 600.0  # s that the finder runs on without a trip
BUTTON = "stop button"  # in Wheels.because


class Finder(Protocol):
    """Finds the way. What's told and heard is in interface/way/bridge.py."""

    @property
    def alive(self) -> bool: ...
    def tell(self, what: Mapping[str, object]) -> None: ...
    def heard(self) -> Sequence[Mapping[str, Any]]: ...
    def close(self) -> None: ...


class Body(Protocol):
    """What it needs of robin.body.mac.Connected."""

    name: str

    def say(self, m: Wish) -> None: ...


class PiClock:
    """The Pi's clock, from when its messages came. It never goes back."""

    def __init__(self) -> None:
        self._ahead: deque[float] = deque(maxlen=60)
        self._last = -math.inf

    def came(self, at: float, now: float) -> None:
        self._ahead.append(at - now)

    def now(self, now: float) -> float | None:
        if not self._ahead:
            return None
        self._last = max(self._last, now + max(self._ahead))
        return self._last


@dataclass
class _Trip:
    place: str = field(repr=False)
    goal: tuple[float, float] = field(repr=False)
    began: float
    dark: float | None = None  # since when he waits for his eyes
    told: float = -math.inf  # when the finder heard last where he may be
    fits: int = 0  # scans running
    knows: float | None = None  # when one last fitted. None: he hasn't found himself
    sent: bool = False  # the finder has the goal


class HisLegs(Legs):
    def __init__(
        self,
        floor: Callable[[], Floor | None],
        finder: Callable[[Floor], Finder],
        clock: Callable[[], float],
        keep: Callable[[Stands], None],  # where he was last known, on this floor
        crashed: Callable[[BaseException], None],
    ) -> None:
        self._read, self._make, self._clock = floor, finder, clock
        self._keep, self._crashed = keep, crashed
        self._listeners: list[Callable[[Going], None]] = []
        self._body: Body | None = None
        self._trip: _Trip | None = None
        self._finder: Finder | None = None
        self._floor: Floor | None = None  # the finder's
        self._plan = Plan([])
        self._used = -math.inf  # when the last trip was
        self._afresh()

    def _afresh(self) -> None:
        """Another body, or he was away: nothing that he reckoned counts."""
        self._pi = PiClock()
        self._odometry = Odometry()
        self._turns = Turns(self._odometry)
        self._on_map = OnTheMap(self._odometry)
        self._wheels: Wheels | None = None
        self._came = -math.inf
        self._scan: Scan | None = None
        self._was: tuple[float, float] | None = None  # when, and his heading
        self._wants, self._wanted = (0.0, 0.0), -math.inf
        self._moved = -math.inf
        self._ready = False
        self._stands: Stands | None = None  # what the floor said, when last used
        self._close()

    # ---- for the mind ----

    def tells(self, went: Callable[[Going], None]) -> None:
        """Whoever hears of each Going: the mind, and the page."""
        self._listeners.append(went)

    def _went(self, going: Going) -> None:
        for one in self._listeners:
            one(going)

    def places(self) -> Sequence[str]:
        floor = self._now()
        return sorted(floor.places) if floor else []

    def cant(self) -> Why | None:
        floor = self._now()
        if floor is None or not floor.places:
            return Why.NO_MAP
        if self._body is None or self._wheels is None:
            return Why.BROKEN
        if why := against(self._wheels):
            return why
        if floor.stands is None and self._place is None:
            return Why.LOST
        return None

    def go(self, place: str) -> Why | None:
        floor = self._now()
        if floor and floor.places and place not in floor.places:
            raise KeyError("there's no such place")
        if why := self.cant():
            return why
        assert floor
        now, known = self._clock(), self._trip.knows if self._trip else None
        if self._finder is None or not self._same(floor):
            known = None
            self._close()
            try:
                self._finder = self._make(floor)
            except Exception as e:
                self._crashed(e)
                return Why.BROKEN
            self._floor, self._plan = floor, Plan(floor.drawn)
            self._tell(lidar=[x / 1000 for x in LIDAR])
        self._floor = floor
        if self._stands != floor.stands:
            # Somebody has shown him on the plan since. That counts for more.
            self._stands, known = floor.stands, None
            self._on_map = OnTheMap(self._odometry)
        self._trip = _Trip(place, floor.places[place], now, knows=known)
        self._moved = now
        return None

    def stop(self) -> None:
        self.stopped(Why.TOLD)

    # ---- for his senses, and the page ----

    def stopped(self, why: Why) -> None:
        """At once. The mind hears of it even if he wasn't going anywhere, because
        somebody's wish may still be waiting there."""
        if self._trip:
            self._end(why)
            return
        self._halt()
        if why is not Why.CALLED:
            self._went(Going("", False, why))

    @property
    def going(self) -> bool:
        return self._trip is not None

    @property
    def busy(self) -> bool:
        """Then `tick` is wanted every STEP. Otherwise now and then will do."""
        return self._finder is not None or self._trip is not None

    @property
    def body(self) -> Body | None:
        return self._body

    @property
    def stop_number(self) -> int:
        """Of the stop that he's in. 0: none."""
        return self._wheels.stop if self._wheels else 0

    @property
    def told(self) -> Wheels | None:
        return self._wheels

    def allow(self, yes: bool) -> bool:
        """Only for an adult who is signed in. Was there anybody to tell?"""
        if not yes:
            self.stopped(Why.PAGE)
        if self._body is None:
            return False
        self._body.say(Allow(yes))
        return True

    def clear(self, stop: int) -> bool:
        """Only for an adult who says that they've looked, and at that very stop."""
        w = self._wheels
        if self._body is None or w is None or not stop or w.stop != stop:
            return False
        self._body.say(Clear(w.at, stop))
        return True

    def here(self, body: Body | None) -> None:
        """The body whose wheels these are. None: it has gone."""
        if body is self._body:
            return
        if self._trip:
            self._end(Why.BROKEN)
        self._body = body
        self._afresh()

    def hear(self, e: Wheels | Gyro | Slice) -> None:
        match e:
            case Gyro():
                self._odometry.gyro(e)
            case Slice():
                self._turns.add(e)
            case Wheels():
                self._hear_wheels(e)

    def tick(self) -> None:
        now = self._clock()
        if self._trip and now - max(self._came, self._trip.began) > SILENT:
            self._end(Why.BROKEN)
        if self._finder is None:
            return
        if not self._finder.alive:
            self._close()
            if self._trip:
                self._end(Why.BROKEN)
            return
        if self._trip is None and now - self._used > KEEPS:
            self._close()
            return
        if (at := self._pi.now(now)) is not None:
            self._tell(clock=at)
        for m in self._finder.heard():
            self._heard(m, now)

    def close(self) -> None:
        if self._trip:
            self._end(Why.BROKEN)
        self._close()

    # ---- the finder ----

    def _now(self) -> Floor | None:
        try:
            return self._read()
        except NoMap as e:
            self._crashed(e)
            return None

    def _same(self, floor: Floor) -> bool:
        f = self._floor
        return (
            f is not None
            and self._finder is not None
            and self._finder.alive
            and (f.folder, f.drawn, f.marks) == (floor.folder, floor.drawn, floor.marks)
        )

    def _tell(self, **what: object) -> None:
        if self._finder:
            self._finder.tell(what)

    def _close(self) -> None:
        finder, self._finder, self._ready = self._finder, None, False
        if finder:
            finder.close()

    def _heard(self, m: Mapping[str, Any], now: float) -> None:
        match m:
            case {"go": [speed, turn]}:
                self._wants, self._wanted = (float(speed), float(turn)), now
            case {"at": [at, x, y, heading]}:
                self._on_map.told(Place(at, x, y, heading))
            case {"ready": _}:
                self._ready = True
            case {"done": how} if self._trip and self._trip.sent:
                self._done(how == "there", self._trip)
            case _:
                pass  # about a trip that's over

    def _done(self, there: bool, trip: _Trip) -> None:
        """It says so. Is he?"""
        p, (x, y) = self._place, trip.goal
        if there and p and math.hypot(p.x - x, p.y - y) < CLOSE:
            self._end(None)
        else:
            self._end(Why.IN_THE_WAY)

    # ---- his wheels ----

    @property
    def _place(self) -> Place | None:
        return self._on_map.place(self._odometry.newest)

    def _hear_wheels(self, w: Wheels) -> None:
        now = self._clock()
        self._wheels, self._came = w, now
        self._pi.came(w.at, now)
        p, was = self._odometry.wheels(w), self._was
        self._was = p.at, p.heading
        if self._finder:
            speed = (w.speed[0] + w.speed[1]) / 2000
            turn = 0.0
            if was and p.at > was[0]:
                turn = (p.heading - was[1]) / (p.at - was[0])
            self._tell(odom=[p.at, p.x, p.y, p.heading, speed, turn])
        for scan in self._turns.ready():
            self._tell(scan=[scan.at, scan.far])
            self._look_at(scan, now)
        if self._trip:
            self._drive(w, self._trip, now)

    def _look_at(self, scan: Scan, now: float) -> None:
        self._scan, trip = scan, self._trip
        if trip is None:
            return
        fits = self._plan.knows(scan, self._on_map.place(scan.at))
        trip.fits = trip.fits + 1 if fits else 0
        if trip.fits and trip.knows is not None:
            trip.knows = now
        elif trip.fits >= SURE:
            trip.knows = now
            self._went(Going(trip.place, False, None))

    def _drive(self, w: Wheels, trip: _Trip, now: float) -> None:
        if why := self._over(w, trip, now):
            self._end(why)
            return
        if w.waits:  # his eyes have to be lit first, and asking him to move helps
            self._say(Eyes(Eye.RIGHT))
        self._show(trip, now)
        if trip.knows is None or now - trip.knows > DOUBT:
            speed, turn = 0.0, TURNS if now % 8 < 4 else -TURNS
        else:
            if self._ready and not trip.sent:
                trip.sent = True
                self._wanted = -math.inf
                self._tell(goal=list(trip.goal))
            speed, turn = self._wish(now)
            if self._into_a_mark(speed, turn):
                self._end(Why.IN_THE_WAY)
                return
        self._say(Drive(w.at, 1000 * speed, turn))

    def _over(self, w: Wheels, trip: _Trip, now: float) -> Why | None:
        if why := against(w):
            return why
        trip.dark = (trip.dark or now) if w.waits else None
        if trip.dark and now - trip.dark > DARKNESS:
            return Why.BROKEN
        took = now - trip.began
        if trip.knows is None:
            return Why.LOST if took > SEARCH else None
        if now - trip.knows > LOST:
            return Why.LOST
        if not trip.sent and took > STARTS:
            return Why.BROKEN
        return Why.IN_THE_WAY if took > LONGEST else None

    def _show(self, trip: _Trip, now: float) -> None:
        """Until he has found himself, says where he may be."""
        if trip.knows is not None or now - trip.told < AGAIN or self._scan is None:
            return
        trip.told = now
        p = self._place or self._stands
        if p:
            self._tell(here=[self._odometry.newest, p.x, p.y, p.heading, 0.3])

    def _wish(self, now: float) -> tuple[float, float]:
        """What the finder wants, in m/s and rad/s, if it's fresh."""
        fresh = now - self._wanted < FRESH
        speed, turn = self._wants if fresh else (0.0, 0.0)
        if not (math.isfinite(speed) and math.isfinite(turn)):
            speed = turn = 0.0
        if speed or turn:
            self._moved = now
        elif (still := now - self._moved) > GLANCE:
            # Somebody stands there, say. After 20 s his lidar would stop, and he'd be
            # lost. So he looks a little to each side.
            turn = 0.3 if still < GLANCE + 0.7 else -0.3
            if still > GLANCE + 1.4:
                self._moved, turn = now, 0.0
        most = FASTEST / 1000
        return (
            min(most, max(-most, speed)),
            min(FASTEST_TURN, max(-FASTEST_TURN, turn)),
        )

    def _into_a_mark(self, speed: float, turn: float) -> bool:
        """Would he be, before another request could stop him?"""
        p, floor = self._place, self._floor
        if p is None or floor is None or not speed:
            return False
        a = p.heading + turn * SOON / 2
        x, y = p.x + speed * SOON * math.cos(a), p.y + speed * SOON * math.sin(a)
        if not floor.barred(x, y):
            return False
        # If he has been put down on one, he may still drive out of it.
        gone = [m.near(x, y) - m.near(p.x, p.y) for m in floor.marks]
        return not floor.barred(p.x, p.y) or min(gone) < 0

    def _say(self, m: Wish) -> None:
        if self._body:
            self._body.say(m)

    def _halt(self) -> None:
        if self._wheels:
            self._say(Drive(self._wheels.at, 0, 0))

    def _end(self, why: Why | None) -> None:
        """The one end of every trip. First his wheels, and then everybody else."""
        trip, self._trip = self._trip, None
        assert trip
        self._halt()
        now = self._clock()
        self._used, self._wanted = now, -math.inf
        self._tell(cancel=True)
        sure = trip.knows is not None and now - trip.knows <= DOUBT
        if sure and (p := self._place):
            self._stands = Stands(p.x, p.y, p.heading)
            try:
                self._keep(self._stands)
            except Exception as e:  # he only has to be shown again where he is
                self._crashed(e)
        elif why is Why.LOST:
            # What he believed was wrong.
            self._on_map = OnTheMap(self._odometry)
        self._went(Going(trip.place, why is None, why))


def against(w: Wheels) -> Why | None:
    """What his own body has against driving."""
    if w.stop:
        return Why.BUTTON if BUTTON in w.because else Why.STOPPED
    if w.waits in ("", ASLEEP, DARK):
        return None  # asking him to move sees to those two
    return {FORBIDDEN: Why.NOT_ALLOWED, LOW: Why.BATTERY}.get(w.waits, Why.BROKEN)
