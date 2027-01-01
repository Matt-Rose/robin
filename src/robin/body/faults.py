"""The list of what's wrong with him, for the agent. On the Mac, never on the Pi.

    faults = Faults(Path("faults.json"))
    async for event in body:
        if isinstance(event, Trouble):
            faults.hear(body.name, event)
    faults.wrong(body.name)             # whenever he's asked, or starts to talk

The Pi says what it sees now. This adds that up over days, through restarts of either,
and says what's broken and what's only suspected. If a body isn't connected, or one of
its boards has gone quiet, what was last known of it still stands.
"""

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from statistics import median
from typing import Any

from robin.body.symptoms import (
    BATTERY,
    CHIP,
    DEPTH,
    DRIVER,
    DROP,
    EYE,
    FAN,
    GYRO,
    HEAD,
    LIDAR,
    MICROPHONES,
    MOTOR,
    NAMES,
    NECK,
    PROGRAM,
    RELAY,
    RIBBON,
    SAFETY,
    SERVO,
    SPEED,
    SUPPLY,
    WIFI,
)
from robin.body.whole import Write, write_whole
from robin.body.wire import Trouble
from robin.safety_link import Part

DAY = 86400.0
KEEP = 30 * DAY  # how long a fault that's over still counts in `times`
MOST = 1000  # times that are kept of any one
OFTEN = 3  # times in a day, and a part is suspected even while it works
MANY = 1000  # readings missed in a day, before a sensor is compared with its twin...
MORE = 10  # ...and how many times as many as the twin's it takes
NORMAL, LATELY = 20, 5  # releases of the relay: its first ones, and its last
DRIFT = 0.25  # of what's normal for it

TWINS = [
    (Part.DROP_FL_OUTER, Part.DROP_FR_OUTER),
    (Part.DROP_FL_INNER, Part.DROP_FR_INNER),
    (Part.DROP_REAR_LEFT, Part.DROP_REAR_RIGHT),
    (Part.DROP_WHEEL_LEFT, Part.DROP_WHEEL_RIGHT),
    (Part.DEPTH_UP, Part.DEPTH_DOWN),
    (Part.MOTOR_LEFT, Part.MOTOR_RIGHT),
]
SEEN = {
    "gone": "the Pi can't find it",
    "no answer": "it doesn't answer",
    "silent": "it doesn't answer",
    "error": "it reports an error of its own",
    "limits": "it lost one of its limits, or wouldn't take it",
    "hot": "a servo got too hot",
    "runaway": "it turned faster than it was told",
    "stuck": "its contact stayed closed when it should have opened",
    "timing": "it let go too soon or too late",
    "no power": "it was switched on, and the motors got no power",
    "locked": "it let go badly three times running, so only switching him off and on"
    " unlocks it",
    "crashed": "it stopped, and was restarted by its watchdog",
    "no readings": "it answers, but sends nothing useful when it's told to turn",
    "late": "one round of its loop took too long",
    "flat": "its board sends perfect silence, which real microphones never do",
    "too hot": "it has been at 80 degrees or more for 10 seconds",
    "slowed": "it has slowed itself down, because of the heat",
    "doesn't turn": "it should turn now, and doesn't",
    "low": "it gets too little voltage, and his battery isn't low, so it's likelier to"
    " be a lead or the 5 V converter",
    "low, as is the battery": "it gets too little voltage, and his battery is low too,"
    " so charge him before looking further",
    "weak": "for a minute its signal was weak, or answers from the Mac came late",
}
# These may happen once to a healthy part, so even while they're there it's suspected.
DOUBTFUL = {"hot", "timing", "crashed", "late", "weak"}
CANNOT = {
    HEAD: "listen, look or move his head: without his lights he stays asleep",
    SERVO: "move his head as he's asked to",
    NECK: "move his head, until it has cooled",
    MICROPHONES: "hear, or speak: the speaker is on the same board",
    CHIP: "tell where a voice comes from",
    EYE: "see with that eye",
    LIDAR: "see the shape of a room, so he can't find his way",
    GYRO: "tell how far he has turned, so he finds his way badly",
    DRIVER: "drive, or know how his wheels and floor sensors are",
    SAFETY: "drive, or know how his wheels and floor sensors are",
    DROP: "drive",
    DEPTH: "drive",
    BATTERY: "tell how full his battery is",
    MOTOR: "drive",
    RELAY: "drive",
    PROGRAM: "drive, until somebody has looked and let him go on",
    RIBBON: "hear, though he can still speak",
    SPEED: "keep up: he's slow until it has cooled",
    FAN: "work hard for long without getting too hot",
    SUPPLY: "be relied on: the Pi may restart at any moment",
    WIFI: "drive evenly, or show much of what he sees",
}
# Parts that share a wire. All of them silent is one fault, and not one each.
SHARED = {DROP: 8, DEPTH: 2, MOTOR: 2, SERVO: 3}


@dataclass(frozen=True)
class Group:
    """Different parts that go together. All of `needs` silent is one fault."""

    name: str
    needs: frozenset[tuple[str, str]]  # part, side
    also: frozenset[tuple[str, str]]  # part, what: only its doing, while it's gone
    seen: str
    cannot: str

    def explains(self, part: str, side: str, what: str) -> bool:
        """Is that its doing? A bad picture isn't, though the eye is on the same USB."""
        by_wire = {(part, side), (part, "all")} & self.needs and what in QUIET
        return bool(by_wire) or (part, what) in self.also


SAYS_NOTHING = "no answer", "silent"
QUIET = "gone", *SAYS_NOTHING  # what a part is whose wire or supply has gone

# HARDWARE.md, "What can fail, and what fails together". The biggest first.
GROUPS = (
    Group(
        "USB",
        frozenset({(EYE, "left"), (EYE, "right"), (MICROPHONES, ""), (SAFETY, "")}),
        frozenset({(CHIP, "no answer"), (RIBBON, "flat")}),
        "everything on his four USB sockets went, so it's likelier to be what they"
        " share: the Pi switches them off together if they take too much",
        "hear, see, speak or drive",
    ),
    Group(
        "5 V supply",
        frozenset({(HEAD, ""), (DROP, "all"), (DEPTH, "all"), (BATTERY, "")}),
        frozenset({(RELAY, "timing"), (RELAY, "no power"), (MOTOR, "silent")}),
        "his head and all his floor, depth and battery sensors went, so it's likelier"
        " to be the 5 V supply that they share",
        "listen, look, move his head or drive",
    ),
    Group(
        "floor sensors' wire",
        frozenset({(DROP, "all"), (BATTERY, "")}),
        frozenset(),
        "all 8 drop sensors and the battery sensor went, so it's likelier to be the"
        " wire that they share",
        "drive, or tell how full his battery is",
    ),
)


class Sure(StrEnum):
    BROKEN = "broken"  # it's wrong now
    SUSPECTED = "suspected"


@dataclass(frozen=True)
class Wrong:
    part: str
    side: str  # his own left and right. "": there's only one. "all": every one
    seen: str
    sure: Sure
    since: float  # when it began, as time.time()
    times: int  # how often in the last 30 days
    cannot: str  # "he can't ...". "": it doesn't stop him from doing anything
    what: str = ""  # `seen` by its name in SEEN, for this file. "": it has none


_Where = tuple[str, str]  # part, side
_Key = tuple[str, str, str]  # part, side, what
_Miss = tuple[int, str, str, int]  # which hour, part, side, how many
_Release = tuple[float, int]  # when, and how many ms the relay took


@dataclass
class _Kept:
    there: bool = False
    began: float = 0
    heard: int = 0  # how often it has begun, by the Pi's count since its start
    carried: bool = False  # it was there before the Pi restarted, and may still be
    times: list[float] = field(default_factory=list[float])


@dataclass
class _Body:
    run: str = ""
    kept: dict[_Key, _Kept] = field(default_factory=dict[_Key, _Kept])
    # By part and side, and by the Pi's count since its start.
    missed: dict[_Where, int] = field(default_factory=dict[_Where, int])
    misses: list[_Miss] = field(default_factory=list[_Miss])
    heard_at: float = 0  # when the Pi last said anything about this
    released: int = 0  # how often the relay has, by the Pi's count since its start
    releases: list[_Release] = field(default_factory=list[_Release])


class Faults:
    def __init__(
        self,
        file: Path,
        clock: Callable[[], float] = time.time,
        write: Write = write_whole,
    ) -> None:
        self._file, self._clock, self._write = file, clock, write
        self._bodies: dict[str, _Body] = {}
        if file.exists():
            x = json.loads(file.read_text())
            self._bodies = {name: _read(b) for name, b in x.items()}

    def hear(self, body: str, m: Trouble) -> None:
        b, now = self._bodies.setdefault(body, _Body()), self._clock()
        if b.run != m.run:
            b.run, b.missed, b.released = m.run, {}, 0
            for k in b.kept.values():
                k.heard, k.carried = 0, k.there
        told: set[_Key] = set()
        for s in m.seen:
            key = s.part, s.side, s.what
            told.add(key)
            k = b.kept.setdefault(key, _Kept())
            more = s.times - k.heard
            if more > 0 and k.carried:  # the same one, still going on
                more, k.carried = more - 1, False
            if more > 0:
                # Those that are too long ago to be told count as the oldest that is.
                ago = [*s.ago, *[s.ago[-1]] * more][:more]
                k.began = now - s.ago[0]
                k.times = [*k.times, *(now - x for x in reversed(ago))][-MOST:]
            k.heard, k.there = s.times, s.there
        for key, k in b.kept.items():
            if key not in told and key[0] not in m.unsure:
                k.there = k.carried = False
        # In which hours these may have been missed. Many, if the Mac was away.
        since = min(max(b.heard_at, now - m.up), now)
        hours = range(int(since // 3600), int(now // 3600) + 1)
        for x in m.missed:
            where = x.part, x.side
            more = x.count - b.missed.get(where, 0)
            b.missed[where] = x.count
            if more > 0:
                each, rest = divmod(more, len(hours))
                b.misses += [(h, *where, each) for h in hours[:-1] if each]
                b.misses.append((hours[-1], *where, each + rest))
        b.heard_at = now
        if m.releases > b.released:
            b.released = m.releases
            b.releases.append((now, m.release))
            if len(b.releases) > NORMAL + LATELY:
                del b.releases[NORMAL]
        self._prune(b, now)
        self._save()

    def mended(self, body: str, part: str) -> None:
        """Somebody has repaired it: a part, or what several share, by its name in
        wrong(). Its past says nothing about it any more. If it's still wrong now, it
        stays on the list."""
        b = self._bodies.get(body)
        if b is None:
            return
        shared = [g for g in GROUPS if g.name == part]
        for key, k in b.kept.items():
            if key[0] == part or any(g.explains(*key) for g in shared):
                k.times = [k.began] if k.there else []
        b.misses = [x for x in b.misses if x[1] != part]
        if part == RELAY:
            b.releases = []
        self._save()

    def wrong(self, body: str) -> list[Wrong]:
        """Everything, what's broken first."""
        b, now = self._bodies.get(body, _Body()), self._clock()
        found: list[Wrong] = []
        for (part, side, what), k in b.kept.items():
            lately = [t for t in k.times if t > now - DAY]
            if not k.there and len(lately) < OFTEN:
                continue
            sure = k.there and what not in DOUBTFUL
            text = SEEN.get(what, what)
            found.append(
                Wrong(
                    part,
                    side,
                    text if k.there else f"it keeps coming and going: {text}",
                    Sure.BROKEN if sure else Sure.SUSPECTED,
                    k.began if k.there else min(lately),
                    sum(t > now - KEEP for t in k.times),
                    CANNOT.get(part, "") if k.there else "",
                    what,
                )
            )
        named = {(w.part, w.side) for w in found}
        found += [w for w in _worse_than_twin(b, now) if (w.part, w.side) not in named]
        if RELAY not in {w.part for w in found}:
            found += _drifting(b)
        found = _together(found)
        return sorted(found, key=lambda w: (w.sure, w.part, w.side))

    def _prune(self, b: _Body, now: float) -> None:
        for k in b.kept.values():
            k.times = [t for t in k.times if t > now - KEEP]
        b.kept = {x: k for x, k in b.kept.items() if k.there or k.times or k.heard}
        hours: dict[tuple[int, str, str], int] = {}
        for hour, part, side, n in b.misses:
            if hour * 3600 > now - DAY:
                hours[hour, part, side] = hours.get((hour, part, side), 0) + n
        b.misses = [(*x, n) for x, n in hours.items()]

    def _save(self) -> None:
        x = {name: _written(b) for name, b in self._bodies.items()}
        self._write(self._file, json.dumps(x, indent=1))


def _worse_than_twin(b: _Body, now: float) -> list[Wrong]:
    """A bad joint shows as missed readings before it fails."""
    missed: dict[tuple[str, str], int] = {}
    first: dict[tuple[str, str], float] = {}
    for hour, part, side, n in b.misses:
        if hour * 3600 > now - DAY:
            missed[part, side] = missed.get((part, side), 0) + n
            first.setdefault((part, side), hour * 3600)
    found: list[Wrong] = []
    for pair in TWINS:
        for one, other in (pair, pair[::-1]):
            n, twin = missed.get(NAMES[one], 0), missed.get(NAMES[other], 0)
            if n >= MANY and n >= MORE * twin:
                text = f"it missed {n} readings in a day, and its twin {twin}"
                who = NAMES[one]
                found.append(Wrong(*who, text, Sure.SUSPECTED, first[who], 1, ""))
    return found


def _drifting(b: _Body) -> list[Wrong]:
    if len(b.releases) < NORMAL + LATELY:
        return []
    took = [ms for _, ms in b.releases]
    normal, lately = median(took[:NORMAL]), median(took[-LATELY:])
    if abs(lately - normal) <= DRIFT * normal:
        return []
    text = f"it now takes {lately:.0f} ms to let go, and used to take {normal:.0f}"
    return [Wrong(RELAY, "", text, Sure.SUSPECTED, b.releases[-LATELY][0], 1, "")]


def _together(found: list[Wrong]) -> list[Wrong]:
    """Parts that share a wire, and are all silent, are one entry."""
    for part, how_many in SHARED.items():
        for sure in Sure:
            same = [
                w
                for w in found
                if w.part == part and w.sure is sure and w.what in SAYS_NOTHING
            ]
            if len(same) < how_many:
                continue
            text = f"all {how_many} at once, so it's likelier to be the wire or the"
            text += f" supply that they share: {same[0].seen}"
            one = replace(
                same[0],
                side="all",
                seen=text,
                since=min(w.since for w in same),
                times=min(w.times for w in same),
            )
            found = [w for w in found if w not in same] + [one]
    for g in GROUPS:
        for sure in Sure:
            found = _as_one(found, g, sure)
    return found


def _as_one(found: list[Wrong], g: Group, sure: Sure) -> list[Wrong]:
    """`sure`: they're all gone now, or they've all come and gone. One that's gone now
    while the others work is a fault of its own."""
    same = [
        w
        for w in found
        if (w.part, w.side) in g.needs and w.sure is sure and w.what in QUIET
    ]
    if not g.needs <= {(w.part, w.side) for w in same}:
        return found
    since, times = min(w.since for w in same), min(w.times for w in same)
    if sure is Sure.SUSPECTED:
        seen = f"it keeps coming and going: {g.seen}"
        one = Wrong(g.name, "", seen, sure, since, times, "")
        return [w for w in found if w not in same] + [one]
    also = [w for w in found if (w.part, w.what) in g.also]
    one = Wrong(g.name, "", g.seen, sure, since, times, g.cannot)
    return [w for w in found if w not in same and w not in also] + [one]


def _written(b: _Body) -> dict[str, Any]:
    return {
        "run": b.run,
        "kept": [[*x, asdict(k)] for x, k in b.kept.items()],
        "missed": [[*x, n] for x, n in b.missed.items()],
        "misses": b.misses,
        "heard_at": b.heard_at,
        "released": b.released,
        "releases": b.releases,
    }


def _read(x: dict[str, Any]) -> _Body:
    return _Body(
        x["run"],
        {(p, side, what): _Kept(**k) for p, side, what, k in x["kept"]},
        {(p, side): n for p, side, n in x["missed"]},
        [(hour, p, side, n) for hour, p, side, n in x["misses"]],
        x["heard_at"],
        x["released"],
        [(at, ms) for at, ms in x["releases"]],
    )
