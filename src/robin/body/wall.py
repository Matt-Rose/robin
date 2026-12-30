"""How far out his lidar is, from turns that were recorded while he stood still in front
of a plain wall. Only sums. How to do it, and why: body/README.md, "How far out is his
lidar?".
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import mean, median

from robin.body.lidar import wrap
from robin.body.wire import HIMSELF, NOTHING, Slice

STRAY = 100  # mm from the wall: that wasn't the wall
LEG = 30  # mm nearer than the wall, and the interface takes it for a leg
FINE, BAD = 5, 10  # mm of spread. The interface's guess, from simulated readings
BANDS = {"straight on": (0, 20), "at 45 degrees": (40, 50), "at 70 degrees": (67, 73)}
WIDEST = 75  # degrees from straight on: beyond that it hardly sees a wall
MIDDLE = 8  # degrees to each side of straight ahead, where a leg may stand
PARTS = 10  # of a recording, to see whether he was moved
MOVED, TURNED = 10, 1  # mm and degrees between two of them
ASKEW = 10  # degrees that he may look past the wall
EDGE = 50  # mm of wall left out at each end
FEW = 20  # readings, to say anything about a direction


class Unfit(Exception):
    """The recording says nothing about his lidar. The words are for a person."""


@dataclass(frozen=True, slots=True)
class Reading:
    turn: int
    at: float  # s
    angle: float  # degrees from straight ahead. Left is positive
    mm: int


@dataclass(frozen=True)
class Line:
    """A wall: how far away its nearest point is, and in which direction."""

    mm: float
    angle: float

    def slant(self, angle: float) -> float:
        """Degrees from straight on."""
        return abs(wrap(angle - self.angle))

    def beyond(self, r: Reading) -> float:
        """mm by which it's further away than the wall."""
        return r.mm - self.mm / math.cos(math.radians(r.angle - self.angle))


@dataclass(frozen=True)
class Band:
    """The readings that meet the wall at much the same slant."""

    readings: int
    spread: float  # mm: how much one direction differs from turn to turn
    bent: float  # mm: how far a direction's average is from a straight wall, at worst
    together: float  # 0: neighbours have nothing to do with each other. 1: all in all
    missing: float  # the share of which nothing came back
    stray: float  # the share that was far off


@dataclass(frozen=True)
class Judged:
    wall: Line
    turns: int
    bands: dict[str, Band]  # by its name in BANDS, where there was enough wall
    legs: int  # turns with two neighbours or more that look like a leg

    @property
    def spread(self) -> float:
        return max(b.spread for b in self.bands.values())


@dataclass(frozen=True)
class Seen:
    """What it makes of a leg in front of the wall."""

    turns: int
    seen: int  # turns in which something stood out by more than LEG
    readings: float  # of it in such a turn: the middle value
    out: float  # mm that it stood out by: the middle value
    missing: float  # the share around it of which nothing came back


def readings(slices: Iterable[Slice]) -> list[Reading]:
    found: list[Reading] = []
    turn, before = 0, None
    for s in slices:
        for i, mm in enumerate(s.mm):
            angle = wrap(s.start + i * s.step)
            # It turns to the right, so behind him it goes from -180 to 180.
            if before is not None and angle > before + 180:
                turn += 1
            before = angle
            if abs(angle) <= WIDEST + ASKEW and mm != HIMSELF:
                found.append(Reading(turn, s.at + i * s.each, angle, mm))
    return found


def fit(found: Sequence[Reading], said: float, side: float, leg: bool = False) -> Line:
    """`said`: about how far away it is, in mm. `side`: how far it goes each way."""
    by_angle: defaultdict[int, list[int]] = defaultdict(list)
    for r in found:
        if r.mm != NOTHING and not (leg and abs(r.angle) <= MIDDLE):
            by_angle[round(r.angle)].append(r.mm)
    widest = min(45.0, math.degrees(math.atan((side - EDGE) / said)))
    points = {
        a: (m * math.cos(math.radians(a)), m * math.sin(math.radians(a)))
        for a, mm in by_angle.items()
        if abs(a) <= widest
        for m in [median(mm)]
    }
    if len(points) < 10:
        raise Unfit("The lidar saw too little of the wall.")
    # First without whatever is odd: a line through the middle of what each pair says.
    order = sorted(points)
    half = len(order) // 2
    slope = median(
        (points[b][0] - points[a][0]) / (points[b][1] - points[a][1])
        for a, b in zip(order, order[half:], strict=False)
    )
    start = median(x - slope * y for x, y in points.values())
    near = [(x, y) for x, y in points.values() if abs(x - slope * y - start) < STRAY]
    if len(near) < 0.95 * len(points):
        raise Unfit("That isn't one plain wall, or something was in the way.")
    x, y = mean(p[0] for p in near), mean(p[1] for p in near)
    slope = sum((p[0] - x) * (p[1] - y) for p in near) / sum(
        (p[1] - y) ** 2 for p in near
    )
    angle = -math.atan(slope)
    return Line(math.cos(angle) * (x - slope * y), math.degrees(angle))


def steady(
    found: Sequence[Reading], said: float, side: float, leg: bool = False
) -> Line:
    """The wall, if it was one, and he stood still in front of it."""
    wall = fit(found, said, side, leg)
    if abs(wall.mm - said) > max(100, said / 10):
        raise Unfit(f"The wall is {wall.mm:.0f} mm from his lidar, and not {said:.0f}.")
    if abs(wall.angle) > ASKEW:
        way = "left" if wall.angle > 0 else "right"
        raise Unfit(f"Turn him {abs(wall.angle):.0f} degrees to his {way}.")
    turns = found[-1].turn + 1
    parts: list[Line] = []
    for i in range(PARTS):
        some = [r for r in found if r.turn * PARTS // turns == i]
        parts.append(fit(some, said, side, leg))
    if (
        max(p.mm for p in parts) - min(p.mm for p in parts) > MOVED
        or max(p.angle for p in parts) - min(p.angle for p in parts) > TURNED
    ):
        raise Unfit("He was moved, or his lidar's readings drift.")
    return wall


def judge(slices: Iterable[Slice], said: float, side: float) -> Judged:
    found = readings(slices)
    if not found:
        raise Unfit("The lidar said nothing.")
    wall = steady(found, said, side)
    tangent = (side - EDGE) / wall.mm
    ours = [
        r
        for r in found
        if (slant := wall.slant(r.angle)) <= WIDEST
        and math.tan(math.radians(slant)) <= tangent
    ]
    bands: dict[str, Band] = {}
    for name, (least, most) in BANDS.items():
        if math.tan(math.radians(most)) <= tangent or least == 0:
            some = [r for r in ours if least <= wall.slant(r.angle) <= most]
            if len(some) >= 10 * FEW:
                bands[name] = band(some, wall)
    if not bands:
        raise Unfit("The lidar saw too little of the wall.")
    turns = found[-1].turn + 1
    near = {
        a.turn
        for a, b in neighbours(ours)
        if all(r.mm != NOTHING and wall.beyond(r) < -LEG for r in (a, b))
    }
    return Judged(wall, turns, bands, len(near))


def neighbours(some: Sequence[Reading]) -> list[tuple[Reading, Reading]]:
    """Two that were taken one after the other, with nothing lost between them."""
    gaps = [b.at - a.at for a, b in pairwise(some)]
    each = median(gaps) if gaps else 0
    return [(a, b) for a, b in pairwise(some) if b.at - a.at < 1.5 * each]


def band(some: Sequence[Reading], wall: Line) -> Band:
    good = {r: d for r in some if r.mm != NOTHING and abs(d := wall.beyond(r)) <= STRAY}
    missing = sum(r.mm == NOTHING for r in some)
    stray = len(some) - missing - len(good)
    by_angle: defaultdict[int, list[float]] = defaultdict(list)
    for r, d in good.items():
        by_angle[round(2 * r.angle)].append(d)
    usual = {a: mean(d) for a, d in by_angle.items() if len(d) >= FEW}
    if not usual:
        raise Unfit("Too little came back from the wall.")
    left = {
        r: d - usual[a] for r, d in good.items() if (a := round(2 * r.angle)) in usual
    }
    varies = sum(d * d for d in left.values()) / max(1, len(left) - len(usual))
    pairs = [left[a] * left[b] for a, b in neighbours(some) if a in left and b in left]
    return Band(
        len(some),
        math.sqrt(varies),
        max(abs(d) for d in usual.values()),
        mean(pairs) / varies if pairs and varies else 0.0,
        missing / len(some),
        stray / len(some),
    )


def leg(slices: Iterable[Slice], said: float, side: float) -> Seen:
    """With one standing in front of the wall, straight ahead of him."""
    found = readings(slices)
    if not found:
        raise Unfit("The lidar said nothing.")
    wall = steady(found, said, side, leg=True)
    middle = [r for r in found if abs(r.angle) <= MIDDLE]
    by_turn: defaultdict[int, list[float]] = defaultdict(list)
    for r in middle:
        if r.mm != NOTHING and (out := -wall.beyond(r)) > LEG:
            by_turn[r.turn].append(out)
    return Seen(
        found[-1].turn + 1,
        len(by_turn),
        median(len(x) for x in by_turn.values()) if by_turn else 0,
        median(d for x in by_turn.values() for d in x) if by_turn else 0,
        sum(r.mm == NOTHING for r in middle) / max(1, len(middle)),
    )


def told(j: Judged, said: float) -> list[str]:
    """For a person, and for whoever sets the simulator."""
    lines = [
        f"{j.turns} turns. The wall is {j.wall.mm - said:+.0f} mm from where the tape"
        " has it, which does no harm."
    ]
    for name in BANDS:
        if name not in j.bands:
            lines.append(f"  {name}: not measured, there was too little wall")
            continue
        b = j.bands[name]
        lines.append(
            f"  {name}: spread {b.spread:.1f} mm, bent by {b.bent:.1f} at most,"
            f" neighbours together {b.together:.2f},"
            f" missing {b.missing:.1%}, far off {b.stray:.1%}"
        )
    lines.append(f"  Turns with a leg that isn't there: {j.legs}")
    lines.append(f"  {verdict(j)} (These limits are a guess.)")
    return lines


def verdict(j: Judged) -> str:
    if j.spread >= BAD:
        return "Too much: the interface's rules for legs have to change."
    if j.spread > FINE or j.legs:
        return "Unsure: the interface has to try its rules on this recording."
    return "Fine."


def told_leg(s: Seen) -> list[str]:
    return [
        f"{s.turns} turns. The leg stood out in {s.seen / s.turns:.0%} of them, by"
        f" {s.out:.0f} mm, in {s.readings:.0f} readings.",
        f"  Around it nothing came back of {s.missing:.1%}.",
    ]
