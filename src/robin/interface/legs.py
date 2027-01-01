"""His wheels, for his mind to use: what `Legs` in between.py says.

Something else finds the way (`Finder`: ROS 2, in navigator.py, or a pretend one). This
passes on what it wants of his wheels, answering each of his `Wheels`, and is what
decides that a trip is over. The safety controller still has the last word.

**A trip ends for good.** He's told 0 at once, the finder is told to forget it, and only
another `go` begins one. He isn't told to move at all unless there's a trip.

**The finder is shown the worst** that his senses allow (worst.py), so that it doesn't
lead him under a low table.

**It doesn't trust the finder:** what it asked for counts for 0.3 s, never leads into a
marked place, and counts only while what his lidar sees fits the map.

**He can also be sent to something that he saw in a still** (spot.py). His lidar doesn't
turn until he's on his way, so how far off it is, and with that whether he may go there,
is worked out once he knows where he is, just before he sets off.

Nothing here says where he is, or the name of a place, to a log or in what it raises.
"""

import math
from collections import OrderedDict, deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np

from robin.between import Ahead, Bearing, Going, Legs, Trying, Why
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
    InFront,
    Slice,
    Wheels,
    Wish,
)
from robin.interface.lens import Lens
from robin.interface.maps import Floor, NoMap, Stands
from robin.interface.room import CREEPS, FRESH, TURNS, Room
from robin.interface.search import Looking
from robin.interface.sides import Sides
from robin.interface.spot import (
    SHORT,
    Point,
    Points,
    Taken,
    Way,
    how_far,
    points,
    short_of,
    stands,
    towards,
)
from robin.interface.way import Odometry, OnTheMap, Place, Plan, Scan, Turns, lies
from robin.interface.where import Held
from robin.interface.worst import FACING, TOOK, Worst

STEP = 0.02  # s between two ticks while there's a finder
SILENT = 1.5  # s without his wheels' figures. Twice a second is the least
DARKNESS = 10.0  # s that his eyes may take to light up
FASTEST_TURN = 0.9
SURE = 5  # scans running that fit, before he believes where he is
AGAIN = 5.0  # s before the finder is told once more where he may be
BETTER = 1.0  # s, the same, if what he sees says where he is
SEARCH = 40.0  # s of looking round, and then he's lost
DOUBT = 1.5  # s without one that fits, and he stands still and looks round
LOST = 10.0  # s of that
STARTS = 90.0  # s that the finder may take to be ready
AFRESH = 40.0  # s of that, and it's started once more. One in 74 hung as it began
AGAIN_STARTS = STARTS - AFRESH  # s that the second may take
LONGEST = 300.0  # s for a whole trip
AGREE = 0.15  # m between where the finder has him and where the lidar does
ON_MAP = 0.1  # m. What he sees this near to something on the map is that
CLOSE = 0.3  # m from the place, or he isn't there, whatever the finder says
SOON = 0.6  # s that he may still roll on for after a request
GLANCE = 8.0  # s of standing still before he looks to each side
KEEPS = 600.0  # s that the finder runs on without a trip
# When his readings come late, as over poor Wi-Fi, ROS 2 takes the goal for the place
# where his reckoning began. If he still stands there it says that he has arrived.
FAR_OFF = 1.0  # m from the place, and it can't be so. It gets the goal again
ONCE_MORE = 1.0  # s before that
WONT_GO = 20.0  # s of that, and the trip is over
LATE = 0.3  # s behind the others, and a reading came late
IS_WHY = 30.0  # s after it that it may be why
# Steps that ROS 2 has taken without a way, before he looks at what's doubted. A wait
# is one, and looking afresh after it two more. So it's after the first wait
TRIES = 2
KEEPS_STILLS = 4  # that somebody may point into
OLD = 120.0  # s after which nobody is still where a picture shows them
TURNS_SEEN = 5  # of the lidar, for how far off something is. One may miss a dark leg
AT_IT = 1.0  # m from a place, and he's at it
TIGHT = 5  # and then the way may lead right along a table
BUTTON = "stop button"  # in Wheels.because
PUSHING = "pushing"  # the same
HOLDS = {"obstacle", "remembered"}  # in Wheels.limits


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

    def behind(self, at: float, now: float) -> float:
        """How much later than the quickest of late something came, in s."""
        return now + max(self._ahead, default=at - now) - at


@dataclass
class _Spot:
    """Something that he saw in a still, and is to go to. In his own reckoning."""

    way: Way
    seen: deque[Points] = field(default_factory=lambda: deque(maxlen=TURNS_SEEN))
    stands: Point | None = field(default=None, repr=False)  # once he can tell
    part: bool = False  # he only goes part of the way


def _near(p: Point, drawn: Points) -> bool:
    return bool((np.hypot(*(drawn - p).T) < ON_MAP).any())


@dataclass
class _Trip:
    place: str = field(repr=False)
    # On the map. None: he can't tell yet, because it's a `spot`.
    goal: Point | None = field(repr=False)
    began: float
    spot: _Spot | None = None
    dark: float | None = None  # since when he waits for his eyes
    told: float = -math.inf  # when the finder heard last where he may be
    fits: int = 0  # scans running
    knows: float | None = None  # when one last fitted. None: he hasn't found himself
    sent: bool = False  # the finder has the goal
    begun: bool = False  # and has looked for a way there
    dropped: float | None = None  # since when it drops the goal for no good reason
    asks: float = -math.inf  # when it may have it again
    late: float = -math.inf  # when a reading last came late
    afresh: bool = False  # it hung or went deaf, so there's a new one
    said: bool = False  # that he's on his way
    learnt: int = 0  # Worst.learnt, as the finder got the goal
    again: bool = False  # it has given up once, and got the goal again
    looking: Looking = field(default_factory=Looking)  # for a way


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
        self._newest_still = 0  # its number. None ever has the same as another
        self._afresh()

    def _afresh(self) -> None:
        """Another body, or he was away: nothing that he reckoned counts."""
        self._pi = PiClock()
        self._odometry = Odometry()
        self._turns = Turns(self._odometry)
        self._on_map = OnTheMap(self._odometry)  # as the finder has it
        self._closer: OnTheMap | None = None  # the same, by the lidar's last turn
        # By his wheels, since he last was sure, or since somebody showed him.
        self._own = OnTheMap(self._odometry)
        self._wheels: Wheels | None = None
        self._came = -math.inf
        self._scan: Scan | None = None
        self._sides = Sides()
        self._room = Room(self._sides, self._into_a_mark)
        self._asked = 0.0, 0.0  # of his wheels, last
        self._was: tuple[float, float] | None = None  # when, and his heading
        self._wants, self._wanted = (0.0, 0.0), -math.inf
        self._moved = -math.inf
        self._ready = False
        self._made = self._readied = -math.inf  # when the finder began, and was ready
        self._stands: Stands | None = None  # what the floor said, when last used
        self._worst = Worst(self._plan)
        self._fronts: deque[InFront] = deque(maxlen=20)  # until his wheels have spoken
        self.forget_stills()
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
        return self._hinders(floor)

    def _hinders(self, floor: Floor) -> Why | None:
        if self._body is None or self._wheels is None:
            return Why.CUT_OFF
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
        return self._begin(floor, place, floor.places[place])

    def go_to(
        self, still: int, x: float, y: float, what: str, floor: bool
    ) -> Why | None:
        if still not in self._stills:
            raise KeyError("he no longer has that still")
        taken, at = self._stills[still]
        if taken and self._clock() - at > OLD:
            raise KeyError("that still is too old")
        here = self._now()
        if here is None:
            return Why.NO_MAP
        if why := self._hinders(here):
            return why
        if taken is None:
            return Why.MOVED
        return self._begin(here, what, None, _Spot(towards(taken, (x, y), floor)))

    def _begin(
        self, floor: Floor, place: str, goal: Point | None, spot: _Spot | None = None
    ) -> Why | None:
        now, known = self._clock(), self._trip.knows if self._trip else None
        if self._finder is None or not self._same(floor):
            known = None
            if not self._begins(floor):
                return Why.BROKEN
            self._floor, self._plan = floor, Plan(floor.drawn)
            self._worst = Worst(self._plan)
        self._floor = floor
        if self._shown(floor):
            known = None
        self._worst.begin(self._odometry.newest)
        self._sides.begin()
        self._trip = _Trip(place, goal, now, spot, knows=known)
        self._moved, self._stuck = now, 0.0
        self._until = -math.inf
        return None

    def _shown(self, floor: Floor) -> bool:
        """Has somebody shown him on the plan since? That counts for more."""
        if self._stands == floor.stands:
            return False
        self._stands = floor.stands
        self._own = OnTheMap(self._odometry)
        if s := self._stands:
            self._own.told(Place(self._odometry.newest, s.x, s.y, s.heading))
        self._on_map, self._closer = OnTheMap(self._odometry), None
        self._worst = Worst(self._plan)
        return True

    def where(self) -> Sequence[Bearing]:
        floor = self._now()
        if floor is None or self._wheels is None:
            return ()
        if self._trip is None:
            self._shown(floor)
        newest = self._odometry.newest
        p = self._place if self._sure(self._clock()) else self._own.place(newest)
        if p is None:
            return ()
        return sorted(
            (_bearing(p, name, at) for name, at in floor.places.items()),
            key=lambda b: b.metres,
        )

    def stop(self) -> None:
        self.stopped(Why.TOLD)

    # ---- for his senses, and the page ----

    def took(
        self,
        eye: Eye,
        head: Held,
        lens: Lens,
        size: tuple[int, int],
        at: float,
    ) -> int:
        """A still that somebody may point into, and its number from now on. 0: he can't
        say where he was."""
        newest = self._odometry.newest
        if at - newest > SILENT:
            return 0
        # While he stands, his wheels speak only twice a second.
        stood = self._odometry.place(min(at, newest))
        if stood is None:
            return 0
        self._newest_still += 1
        self._stills[self._newest_still] = (
            Taken(eye, lens, size, head, stood),
            self._clock(),
        )
        while len(self._stills) > KEEPS_STILLS:
            self._stills.popitem(last=False)
        return self._newest_still

    def was_moved(self) -> None:
        """Somebody has moved him, so nothing is where a still shows it."""
        self._stills = OrderedDict[int, tuple[Taken | None, float]](
            (n, (None, at)) for n, (_, at) in self._stills.items()
        )

    def forget_stills(self) -> None:
        """Their conversation is over."""
        self._stills = OrderedDict[int, tuple[Taken | None, float]]()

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

    def here(self, body: Body | None, why: Why = Why.CUT_OFF) -> None:
        """The body whose wheels these are. None: it has gone. After a second without
        Wi-Fi it hangs up, and has parked itself by the time that it calls again."""
        if body is self._body:
            return
        if self._trip:
            self._end(why)
        self._body = body
        self._afresh()

    def hear(self, e: Wheels | Gyro | Slice | InFront) -> None:
        match e:
            case Gyro():
                self._odometry.gyro(e)
            case Slice():
                self._turns.add(e)
            case InFront():
                self._fronts.append(e)
            case Wheels():
                self._hear_wheels(e)

    def tick(self) -> None:
        now = self._clock()
        if self._trip and now - max(self._came, self._trip.began) > SILENT:
            self._end(Why.CUT_OFF)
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
        trip = self._trip
        if trip and not self._ready and not trip.afresh and now - self._made > AFRESH:
            trip.afresh = True
            if self._floor and not self._begins(self._floor):
                self._end(Why.BROKEN)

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

    def _begins(self, floor: Floor) -> bool:
        """A new finder."""
        self._close()
        # It doesn't know where he is, so he has to find himself again and tell it.
        self._on_map, self._closer = OnTheMap(self._odometry), None
        if self._trip:
            self._trip.knows, self._trip.told = None, -math.inf
            self._trip.sent = False
        try:
            self._finder = self._make(floor)
        except Exception as e:
            self._crashed(e)
            return False
        self._made = self._clock()
        self._tell(lidar=[x / 1000 for x in LIDAR])
        return True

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
                self._ready, self._readied = True, now
            case {"deaf": _}:
                self._ready, self._made = False, -math.inf  # `tick` sees to a new one
                self._used = -math.inf
            case {"tries": n} if self._trip and self._trip.sent:
                self._trip.begun = True
                if n >= TRIES and self._worst.doubts:
                    self._worst.dares = True
                    self._worst.close = n >= TIGHT
            case {"no way": _} if self._trip and self._trip.sent:
                self._trip.begun = True
                self._trip.looking.no_way(now)
            case {"way": way} if self._trip and self._trip.sent:
                self._trip.begun = True
                points = [(float(x), float(y)) for x, y in way]
                doubted = self._worst.doubted(points, self._odometry.newest)
                self._trip.looking.way(now, doubted)
            case {"doing": what} if self._trip and self._trip.sent:
                doing = {"wait": Trying.WAITS, "move": Trying.MOVES}
                self._trip.looking.tries(doing[what])
            case {"done": how} if self._trip and self._trip.sent:
                there = how == "there"
                if self._off(self._trip) > FAR_OFF if there else not self._trip.begun:
                    self._drops(self._trip, now)
                else:
                    self._done(there, self._trip)
            case _:
                pass  # about a trip that's over

    def _sends(self, trip: _Trip) -> None:
        assert trip.goal
        trip.sent, trip.begun = True, False
        self._tell(goal=list(trip.goal))

    def _settle(self, trip: _Trip, spot: _Spot) -> Why | None:
        """Where is it, and where does he stop? Only once, so he follows nobody."""
        floor, now = self._floor, self._odometry.newest
        here, own = self._where(now), self._odometry.place(now)
        assert floor and here and own
        x0, y0, turned = lies(here, own)

        def on_map(p: Point) -> Point:
            c, s = math.cos(turned), math.sin(turned)
            return x0 + p[0] * c - p[1] * s, y0 + p[0] * s + p[1] * c

        drawn = np.array(floor.drawn).reshape(-1, 2)

        def new(some: Points) -> Points:
            return np.array([p for p in some if not _near(on_map((p[0], p[1])), drawn)])

        def hinders(p: Point) -> Why | None:
            at = on_map(p)
            if floor.barred(*at):
                return Why.MARKED
            return None if floor.clear(*at) else Why.OFF_MAP

        seen = np.concatenate([*spot.seen])
        thing = how_far(spot.way, seen, new)
        if thing is None:
            return Why.UNPLACED
        spot.stands, spot.part = stands(spot.way, thing), not thing.sure
        if thing.sure and math.dist((own.x, own.y), spot.stands) < SHORT + CLOSE:
            trip.goal = here.x, here.y  # he's as near as he should be
            return None
        goal = short_of(spot.way, thing, seen, hinders)
        if isinstance(goal, Why):
            return goal
        trip.goal = on_map(goal)
        return None

    def _off(self, trip: _Trip) -> float:
        """How many m he is from where he's going."""
        p = self._place
        return math.dist((p.x, p.y), trip.goal) if p and trip.goal else math.inf

    def _drops(self, trip: _Trip, now: float) -> None:
        """He isn't there, or it hasn't even looked for a way. Nobody may say then that
        something is in the way."""
        if trip.dropped is None or now - trip.asks > WONT_GO:
            trip.dropped = now
        trip.sent, trip.asks = False, now + ONCE_MORE
        if now - trip.dropped > WONT_GO:
            late = now - trip.late < IS_WHY
            if not late:
                self._close()  # it's the finder, so the next trip has a new one
            self._end(Why.CUT_OFF if late else Why.BROKEN)

    def _done(self, there: bool, trip: _Trip) -> None:
        """It says so, or that there's no way. Is he? A chair may stand on the very
        place, and then this is as near as he can get."""
        if self._off(trip) < CLOSE:
            self._end(None)
        elif there and self._worst.doubts and not self._worst.close:
            # As near as it may lead him, because of where a table's top may be.
            self._worst.dares = self._worst.close = True
            self._sends(trip)
        elif (
            not there
            and self._worst.dares
            and self._worst.learnt > trip.learnt
            and not trip.again
        ):
            # He was still finding out what's open, so there may be a way by now.
            trip.again = True
            self._sends(trip)
        else:
            self._end(Why.IN_THE_WAY)

    # ---- his wheels ----

    @property
    def _place(self) -> Place | None:
        return self._where(self._odometry.newest)

    def _where(self, at: float) -> Place | None:
        """As exactly as he knows. If the two don't agree at all, it's the finder's."""
        his = self._on_map.place(at)
        closer = self._closer.place(at) if self._closer else None
        if his and closer and math.hypot(his.x - closer.x, his.y - closer.y) < AGREE:
            return closer
        return his

    def _look_closer(self, scan: Scan) -> Place | None:
        if thought := self._where(scan.at):
            self._closer = OnTheMap(self._odometry)
            self._closer.told(self._plan.closer(scan, thought))
        return self._where(scan.at)

    def _hear_wheels(self, w: Wheels) -> None:
        now = self._clock()
        self._wheels, self._came = w, now
        if w.stop:
            self.was_moved()  # somebody may have lifted him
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
            sure = self._sure(now)
            found = self._look_closer(scan) if sure else self._where(scan.at)
            if sure and self._closer and self._trip and self._trip.fits:
                self._own = self._closer
            then = self._odometry.place(scan.at)
            if found and then:
                self._tell(fix=[scan.at, *lies(found, then)])
            where = found if sure else None
            cut = self._worst.cut(scan, where) if where else scan
            if then:
                more = self._worst.beside(where) if where else ()
                self._sides.sees(scan, then, more)
            self._tell(cut=[cut.at, cut.far])
        self._look_ahead(now)
        if self._trip:
            self._drive(w, self._trip, now)

    def _sure(self, now: float) -> bool:
        """Does he know where he is on the map?"""
        trip = self._trip
        return bool(trip and trip.knows is not None and now - trip.knows <= DOUBT)

    def _look_ahead(self, now: float) -> None:
        newest = self._odometry.newest
        while self._fronts and self._fronts[0].at - TOOK <= newest:
            seen = self._fronts.popleft()
            p = self._where(seen.at - TOOK)
            if p and self._sure(now):
                self._worst.looks(seen, p)

    def _look_at(self, scan: Scan, now: float) -> None:
        self._scan, trip = scan, self._trip
        if trip is None:
            return
        if trip.spot and trip.goal is None and (at := self._odometry.place(scan.at)):
            trip.spot.seen.append(points(scan, at))
        place, own = self._on_map.place(scan.at), self._own.place(scan.at)
        fits = self._plan.knows(scan, place, own)
        trip.fits = trip.fits + 1 if fits else 0
        if trip.fits and trip.knows is not None:
            trip.knows = now
        elif trip.fits >= SURE:
            trip.knows = now
            if not trip.said:
                trip.said = True
                self._went(Going(trip.place, False, None))

    def _drive(self, w: Wheels, trip: _Trip, now: float) -> None:
        if why := self._over(w, trip, now):
            if PUSHING in w.because and (p := self._odometry.place(w.at)):
                self._sides.met(p, *self._asked)
            self._end(why)
            return
        if self._pi.behind(w.at, now) > LATE:
            trip.late = now
        if w.waits:  # his eyes have to be lit first, and asking him to move helps
            self._say(Eyes(Eye.RIGHT))
        self._show(trip, now)
        if trip.knows is None or now - trip.knows > DOUBT:
            speed, turn = 0.0, TURNS if now % 8 < 4 else -TURNS
        else:
            if self._ready and not trip.sent and now >= trip.asks:
                if trip.spot and trip.goal is None:
                    why = self._settle(trip, trip.spot)
                    if why or self._off(trip) < CLOSE:
                        self._end(why)
                        return
                self._wanted = -math.inf
                trip.learnt = self._worst.learnt
                self._sends(trip)
            speed, turn = self._wish(w, now)
            if self._into_a_mark(speed, turn):
                self._end(Why.IN_THE_WAY)
                return
            if p := self._place:
                self._worst.held(speed > 0 and _held(w), w.clear_mm / 1000, p)
                if trip.looking.on:
                    trip.looking.stands(self._ahead(p))
            if self._asked[0] > 0 and _held(w) and (p := self._odometry.place(w.at)):
                self._sides.held(p, *self._asked)
        at = self._odometry.place(w.at)
        speed, turn = self._room.given(at, (speed, turn), now)
        self._asked = speed, turn
        self._say(Drive(w.at, 1000 * speed, turn))
        if trip.said:
            changed, search = trip.looking.news(now)
            if changed:
                self._went(Going(trip.place, False, None, search))

    def _ahead(self, p: Place) -> Ahead | None:
        """What's just in front of him, for the mind to tell."""
        if self._worst.low(p):
            return Ahead.LOW
        return Ahead.SOMETHING if self._worst.tall(p) else None

    def _over(self, w: Wheels, trip: _Trip, now: float) -> Why | None:
        if why := against(w):
            return why
        trip.dark = (trip.dark or now) if w.waits else None
        if trip.dark and now - trip.dark > DARKNESS:
            return Why.BROKEN
        took = now - trip.began
        if not self._ready:  # so nobody can say that he's lost
            late = trip.afresh and now - self._made > AGAIN_STARTS
            return Why.BROKEN if late else None
        since = now - max(trip.began, self._readied)
        if trip.knows is None:
            return Why.LOST if since > SEARCH else None
        if now - trip.knows > LOST:
            return Why.LOST
        if not trip.sent and trip.dropped is None and since > STARTS:
            return Why.BROKEN
        return Why.IN_THE_WAY if took > LONGEST else None

    def _show(self, trip: _Trip, now: float) -> None:
        """While what he sees doesn't fit, says where he may be."""
        scan, since = self._scan, now - trip.told
        lost = trip.knows is None or now - trip.knows > DOUBT
        if not lost or since < BETTER or scan is None:
            return
        ideas = self._own, self._on_map
        some = [p for m in ideas if (p := m.place(scan.at))]
        if not some:
            return
        own = self._own.place(scan.at)
        tried = (self._plan.near(scan, p, own) for p in some)
        found = next(filter(None, tried), None)
        if found:
            sure = 0.05
        elif trip.knows is None and since >= AGAIN:
            found, sure = some[0], 0.3
        else:
            return
        trip.told = now
        self._tell(here=[scan.at, found.x, found.y, found.heading, sure])

    def _wish(self, w: Wheels, now: float) -> tuple[float, float]:
        """What the finder wants, in m/s and rad/s, if it's fresh."""
        fresh = now - self._wanted < FRESH
        speed, turn = self._wants if fresh else (0.0, 0.0)
        if not (math.isfinite(speed) and math.isfinite(turn)):
            speed = turn = 0.0
        if speed or turn:
            speed, turn = self._room.round(self._odometry.place(w.at), (speed, turn))
            self._moved = now
        elif way := self._steps_back():
            speed, self._moved = way * CREEPS, now
        elif (off := self._to_look()) is not None:
            # There's no way for now, so he has time to see whether there is one.
            turn = math.copysign(TURNS, off) if abs(off) > FACING / 2 else 0.0
            speed, turn = self._room.round(self._odometry.place(w.at), (0.0, turn))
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

    def _steps_back(self) -> int:
        p = self._place
        return self._worst.steps_back(p) if p and self._worst.dares else 0

    def _to_look(self) -> float | None:
        p = self._place
        return self._worst.to_look(p) if p and self._worst.dares else None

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
        if why in (Why.BROKEN, Why.CUT_OFF) and not self._ready:
            self._close()  # and the next trip has a new one
        if p := self._own.place(self._odometry.newest):
            # Even if he isn't sure any more: his wheels say how he has moved since.
            self._stands = Stands(p.x, p.y, p.heading)
            try:
                self._keep(self._stands)
            except Exception as e:  # he only has to be shown again where he is
                self._crashed(e)
        if why is Why.LOST:
            # What the finder believed may be wrong.
            self._on_map, self._closer = OnTheMap(self._odometry), None
            self._worst = Worst(self._plan)
        there, spot, left = why is None, trip.spot, None
        if there and spot and spot.stands:
            p = self._odometry.place(self._odometry.newest)
            left = _left(p, spot.stands) if p else None
        part = bool(there and spot and spot.part)
        self._went(Going(trip.place, there, why, part=part, left=left))


def _left(p: Place, at: Point) -> float:
    """In degrees, from straight ahead of him."""
    way = math.atan2(at[1] - p.y, at[0] - p.x)
    return math.degrees(math.remainder(way - p.heading, math.tau))


def _bearing(p: Place, name: str, at: Point) -> Bearing:
    far = math.dist((p.x, p.y), at)
    return Bearing(name, _left(p, at), 0.0 if far < AT_IT else far)


def against(w: Wheels) -> Why | None:
    """What his own body has against driving."""
    if w.stop:
        return Why.BUTTON if BUTTON in w.because else Why.STOPPED
    if w.waits in ("", ASLEEP, DARK):
        return None  # asking him to move sees to those two
    return {FORBIDDEN: Why.NOT_ALLOWED, LOW: Why.BATTERY}.get(w.waits, Why.BROKEN)


def _held(w: Wheels) -> bool:
    """By something in front of him, so that he doesn't get on?"""
    standing = max(abs(v) for v in w.speed) < 20
    return standing and not HOLDS.isdisjoint(w.limits)
