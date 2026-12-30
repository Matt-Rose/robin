"""Is every part of him plugged in where we think it is? A person does one thing at a
time, and the right part has to answer, and no other. It runs on the Pi, with both of
his programs stopped, and the Mac starts it: body/system/wired.py. How to use it:
body/README.md, "Is he wired right?".

    python -m robin.body.wired /etc/robin

It changes nothing, and it's no lock: nothing refuses to drive because of it. The motors
come last, and only if everything before them was right.
"""

import math
import random
import signal
import sys
import termios
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from statistics import fmean, median
from typing import Protocol as Interface

from robin.body.around import Sensors, fitted, real
from robin.body.face import Face
from robin.body.lidar import STRUTS, hidden, wrap
from robin.body.shape import MM, TRACK
from robin.body.wire import NOTHING, Around, Gyro, Slice
from robin.braking_run import NotReady, ready
from robin.head_link import Command, HeadLink, Sign
from robin.safety_link import Fault, Grid, Hazard, Link, Part, Picture, State, Status

LOOK = 0.05  # s between two looks at him
MOVED = 15  # mm nearer than the bare floor
HELD = 0.5  # s that an answer has to last
PATIENCE = 20.0  # s for somebody to do it
TRIES = 3
FLOOR = 10.0  # s of looking at the bare floor
BLIND = 0.1  # of those looks may find no floor. One bad reading is nothing
# mm: a hand is this near, and this much nearer than what was there. The floor is only
# 206 from the lower one, at the bottom of its view.
CLOSE, CLOSER = 300, 40
SPEED, BACK, TURN = 80, 150, 90  # mm/s, mm, degrees
STRUT = 130  # mm from the lidar's middle. Whatever is nearer is a part of him
THING, NEARER = 900, 200  # mm: something held up for the lidar, as for a hand
BY_HAND = 20.0  # degrees that a person may be out
EXACT = 1.0  # degrees that the lidar may be: STRUTS has 1.5 to spare

DROPS = {
    Part.DROP_FL_OUTER: "front left outer drop sensor",
    Part.DROP_FL_INNER: "front left inner drop sensor",
    Part.DROP_FR_INNER: "front right inner drop sensor",
    Part.DROP_FR_OUTER: "front right outer drop sensor",
    Part.DROP_REAR_LEFT: "drop sensor at the back, on the left",
    Part.DROP_REAR_RIGHT: "drop sensor at the back, on the right",
    Part.DROP_WHEEL_LEFT: "drop sensor behind the left wheel",
    Part.DROP_WHEEL_RIGHT: "drop sensor behind the right wheel",
}
TOUCHED = {
    Hazard.BUMP_LEFT: ("left end of the bumper", "Press the bumper at its far left"),
    Hazard.BUMP_RIGHT: ("right end of the bumper", "Press the bumper at its far right"),
    Hazard.STOP_BUTTON: ("stop button", "Press the stop button"),
    Hazard.CHARGER: ("charger", "Plug the charger in"),
}
DEPTHS = {
    Part.DEPTH_UP: "depth sensor that looks up",
    Part.DEPTH_DOWN: "depth sensor that looks down",
}
SILENT = "it says nothing at all"
GONE = 1.0  # s without a word from the safety controller
# What a person sees when he's told to go backwards, and then to turn left on the spot.
# Backwards and not forwards, because he remembers the hands that were held up in front
# of him, and won't go there until he has backed away and seen that they've gone.
WENT = {"f": "forwards", "b": "backwards", "l": "turned left", "r": "turned right"}
MOTORS = {
    "bl": "",
    "br": "the two motors are swapped",
    "rf": "the left motor turns the wrong way",
    "lb": "the right motor turns the wrong way",
    "fr": "both motors turn the wrong way",
    "rb": "the two motors are swapped, and the left one turns the wrong way",
    "lf": "the two motors are swapped, and the right one turns the wrong way",
    "fl": "the two motors are swapped, and both turn the wrong way",
}


@dataclass(frozen=True)
class Seen:
    floor: tuple[int, ...]
    hazards: Hazard
    faults: Fault
    pictures: dict[Part, Picture]


type Point = tuple[float, float]  # a direction in degrees, left positive, and mm
type Corner = tuple[int, int]  # 0 or 1: top or bottom, left or right


@dataclass(frozen=True)
class Hand:
    best: Part  # the depth sensor that saw the most of it
    part: Part  # the one that was asked about, unless it saw nothing of it
    used: Corner  # where that one saw it, as he uses its picture
    given: Corner  # and as the sensor gives it


class Him(Interface):
    """What the check wants of his body. `Real` is it."""

    def look(self) -> Seen: ...  # keeps him parked, for LOOK
    def scan(self) -> list[Point]: ...  # a second of the lidar, struts too. []: none
    def heading(self) -> float | None: ...  # degrees, from anywhere
    # "": he went. Or why he stopped before. NotReady: he never set off
    def go(self, left: int, right: int, mm: float) -> str: ...
    @property
    def settings(self) -> tuple[bool, float, bool, int]: ...  # lidar, front, gyro, left


class Person(Interface):
    def please(self, what: str, words: str) -> None: ...  # `what` is for a pretend one
    def answer(self, words: str) -> str: ...
    def tell(self, words: str) -> None: ...


@dataclass
class Report:
    right: list[str] = field(default_factory=list[str])
    wrong: list[str] = field(default_factory=list[str])


class Check:
    def __init__(
        self,
        him: Him,
        person: Person,
        clock: Callable[[], float],
        patience: float = PATIENCE,
    ) -> None:
        self._him, self._person, self._clock = him, person, clock
        self._patience = patience
        self.report = Report()
        self._floor: tuple[float, ...] = ()
        self._always = set[str]()  # they answer without being touched, or never do

    def run(self) -> Report:
        self._bare_floor()
        self._drops()
        self._touches()
        self._depths()
        lidar, front, gyro, left = self._him.settings
        if lidar:
            self._lidar(front)
        if gyro:
            self._gyro(left)
        if self.report.wrong:
            self._person.tell(
                "The motors aren't tried until everything else is right. Mend that, and"
                " start again."
            )
        else:
            self._motors()
        return self.report

    def _good(self, name: str) -> None:
        self.report.right.append(name)
        self._person.tell(f"  Right: the {name}.")

    def _bad(self, name: str, why: str) -> None:
        self.report.wrong.append(f"{name}: {why}")
        self._person.tell(f"  WRONG: the {name}: {why}.")

    # ---- one thing at a time ----

    def _answers(self, s: Seen) -> frozenset[str]:
        """The names of whatever is being touched now, as far as he can tell."""
        found = {
            name
            for part, name in DROPS.items()
            if self._floor
            and s.floor[part]  # 0: it sees no floor
            and self._floor[part] - s.floor[part] >= MOVED
        }
        found |= {name for hazard, (name, _) in TOUCHED.items() if hazard in s.hazards}
        return frozenset(found - self._always)

    def _wait[T](self, of: Callable[[Seen], T]) -> T | None:
        """What `of` finds, once it has found the same for HELD. None: it never did."""
        end = self._clock() + self._patience
        last: T | None = None
        since = 0.0
        while (now := self._clock()) < end:
            new = of(self._him.look())
            if not new or new != last:
                last, since = new, now
            elif now - since >= HELD:
                return new
        return None

    def _quiet(self) -> None:
        """Until nothing is touched. Whatever goes on answering is broken."""
        for _ in range(TRIES):
            if self._wait(lambda s: not self._answers(s)):
                return
            self._person.please("nothing", "Take everything away, and let go.")
        for name in sorted(self._answers(self._him.look())):
            self._bad(name, "it answers when nothing touches it")
            self._always.add(name)

    def _try(self, name: str, what: str, words: str) -> frozenset[str]:
        """What answers. Nobody passes by doing nothing, or fails by one slip: whatever
        isn't right is asked for again."""
        before: frozenset[str] | None = None
        only = frozenset({name})
        for _ in range(TRIES):
            self._person.please(what, words)
            found = self._wait(self._answers) or frozenset[str]()
            self._quiet()
            if found == only or found and found == before:
                return found
            if found:
                told = " and the ".join(sorted(found))
                self._person.tell(f"  The {told} answered. Once more, to be sure.")
            else:
                self._person.tell("  Nothing answered. Once more.")
            before = found
        return before or frozenset()

    def _judge(self, tried: dict[str, frozenset[str]]) -> None:
        """Two that answer for each other have been swapped."""
        for name, found in tried.items():
            only = frozenset({name})
            if found == only:
                self._good(name)
                continue
            [other] = found if len(found) == 1 else [""]
            if tried.get(other) == only:
                if name < other:  # once for both
                    self._bad(name, f"swapped with the {other}")
            elif not found:
                self._bad(name, "it never answered")
            elif name in found:
                more = " and the ".join(sorted(found - {name}))
                self._bad(name, f"the {more} answers too")
            else:
                more = " and the ".join(sorted(found))
                self._bad(name, f"the {more} answers instead")

    # ---- the parts ----

    def _bare_floor(self) -> None:
        self._person.please(
            "nothing",
            "Stand him on a flat, plain floor, with a metre clear all round."
            " Nothing touches him, and the charger is out.",
        )
        self._quiet()
        looks: list[Seen] = []
        end = self._clock() + FLOOR
        while self._clock() < end:
            looks.append(self._him.look())
        read = {p: [s.floor[p] for s in looks if s.floor[p]] for p in DROPS}
        self._floor = tuple(fmean(read[p] or [0]) for p in DROPS)
        self._person.tell(
            "What each drop sensor reads over a flat floor, in mm, for `baseline_mm` in"
            " config.hpp:"
        )
        for part, name in DROPS.items():
            self._person.tell(f"  {self._floor[part]:6.1f}  {name}")
        for part, name in (DROPS | DEPTHS).items():
            if looks[-1].faults & 1 << part:
                self._bad(name, SILENT)
            elif part in DROPS and len(read[part]) < (1 - BLIND) * len(looks):
                self._bad(name, "it can't see this floor. Is it dark, or far away?")
            elif part in DROPS and Hazard(1 << part) in looks[-1].hazards:
                mm = self._floor[part]
                self._bad(
                    name,
                    "the safety controller takes this floor for an edge. If it's flat,"
                    f" set its baseline_mm in config.hpp to {mm:.0f}",
                )
            else:
                continue
            self._always.add(name)

    def _drops(self) -> None:
        tried: dict[str, frozenset[str]] = {}
        for part, name in DROPS.items():
            if name not in self._always:
                tried[name] = self._try(
                    name,
                    f"drop {part}",
                    "Put a small block, 2 or 3 cm high and no wider than 5, on the"
                    f" floor under the {name}. Then take it away.",
                )
        self._judge(tried)

    def _touches(self) -> None:
        tried: dict[str, frozenset[str]] = {}
        for hazard, (name, words) in TOUCHED.items():
            if name not in self._always:
                tried[name] = self._try(
                    name, hazard.name or "", f"{words}, for a second. Then undo it."
                )
        self._judge(tried)

    def _step_back(self) -> None:
        """Or the person is a part of what he sees when nothing is there."""
        self._person.please(
            "step back", "Take everything away from him, and step back a good metre."
        )
        self._person.answer("Press Enter when nothing is near him. ")

    def _depths(self) -> None:
        wants = [p for p, name in DEPTHS.items() if name not in self._always]
        if not wants:
            return
        self._step_back()
        bare = self._him.look().pictures
        corners = [(r, c) for r in (0, 1) for c in (0, 1)]
        for part in wants:
            shown: dict[Corner, Hand | None] = {}
            for row, col in corners:
                where = f"{('top', 'bottom')[row]} {('left', 'right')[col]}"
                shown[row, col] = self._hand(part, (row, col), where, bare)
            self._judge_depth(part, shown)

    def _hand(
        self, part: Part, corner: Corner, where: str, bare: dict[Part, Picture]
    ) -> Hand | None:
        before = None
        for _ in range(TRIES):
            self._person.please(
                f"hand {part} {corner[0]} {corner[1]}",
                f"Hold a hand 10 to 15 cm in front of the {DEPTHS[part]}, in the"
                f" {where} of its view: his own left. Then take it away.",
            )
            found = self._wait(lambda s: find_hand(part, s.pictures, bare))
            self._wait(lambda s: find_hand(part, s.pictures, bare) is None)
            right = found and (found.part, found.used) == (part, corner)
            if found and (right or found == before):
                return found
            self._person.tell("  That isn't what he saw. Once more.")
            before = found
        return before

    def _judge_depth(self, part: Part, shown: dict[Corner, Hand | None]) -> None:
        name = DEPTHS[part]
        other = DEPTHS[Part.DEPTH_DOWN if part is Part.DEPTH_UP else Part.DEPTH_UP]
        found = {corner: s for corner, s in shown.items() if s}
        if len(found) < len(shown):
            self._bad(name, f"it saw a hand in only {len(found)} of its 4 corners")
        elif all(s.best is not part for s in found.values()):
            self._bad(name, f"swapped with the {other}, which saw the hand")
        elif any(s.part is not part for s in found.values()):
            # The two look past each other's edge, so one corner doesn't show a swap.
            why = f"in some corners only the {other} saw the hand. Was it in front of"
            self._bad(name, f"{why} the right one?")
        elif all(s.used == corner for corner, s in found.items()):
            self._good(name)
        else:
            settings = turned({corner: s.given for corner, s in found.items()})
            self._bad(name, f"its picture is turned. {settings}")

    def _lidar(self, front: float) -> None:
        name = "lidar"
        self._step_back()
        bare = self._him.scan()
        if not bare:
            self._bad(name, "it says nothing, or his eyes don't light for it")
            return
        seen: list[float] = []
        for what, where, wants in (
            ("ahead", "30 cm in front of his bumper, in the middle", 0.0),
            ("left", "30 cm from his left wheel", 90.0),
        ):
            found: float | None = None
            slipped = False
            for _ in range(TRIES):
                self._person.please(
                    f"box {what}",
                    f"Stand a box or a big book {where}, taller than his body, and"
                    " step back a good metre.",
                )
                self._person.answer("Press Enter when it stands there. ")
                found = something_new(bare, self._him.scan())
                if found is None:
                    self._person.tell("  He sees nothing new. Once more.")
                elif not wants or abs(wrap(found - seen[0]) - wants) <= 2 * BY_HAND:
                    slipped = False
                    break
                elif slipped:
                    break
                else:
                    slipped = True
                    self._person.tell("  He sees it somewhere else. Once more.")
            if slipped:  # twice, or once and never rightly
                self._bad(
                    name,
                    "its angles run the other way, or a box stood in a wrong place",
                )
                return
            if found is None:
                self._bad(name, f"it never saw what stood {what} of him")
                return
            seen.append(found)
        self._person.please("nothing", "Take the box away.")
        off = fit_struts([a for a, mm in bare if mm < STRUT], seen[0])
        if off is None:
            self._bad(name, "his three struts aren't where HARDWARE.md has them")
        elif abs(off) > EXACT:
            right = (front - off) % 360
            self._bad(name, f"set lidar_front = {right:.1f} in the private robin.toml")
        else:
            self._good(name)

    def _gyro(self, left: int) -> None:
        slipped = False
        for _ in range(TRIES):
            start = self._him.heading()
            if start is None:
                self._bad("gyro", SILENT)
                return
            self._person.please(
                "turn left", "Turn him by hand, a quarter turn to his own left."
            )
            turned = self._turned(start)
            if turned > 0:
                self._good("gyro")
                return
            if turned < 0 and not slipped:
                slipped = True
                self._person.tell("  That was to his right. His own left, once more.")
                continue
            if turned < 0:
                how = f"set gyro_left = {-left} in the private robin.toml"
                self._bad("gyro", f"it counts the other way: {how}")
                return
            self._person.tell("  He hasn't turned that far. Once more.")
        self._bad("gyro", "it never noticed that he was turned")

    def _turned(self, start: float) -> float:
        end = self._clock() + self._patience
        while self._clock() < end:
            self._him.look()
            now = self._him.heading()
            if now is not None and abs(by := wrap(now - start)) > 45:
                return by
        return 0

    def _motors(self) -> None:
        self._person.tell(
            "Now his motors. He goes 15 cm backwards, and then turns a quarter to his"
            " left on the spot. Clear a metre all round him, with no stairs near."
        )
        did = ""
        quarter = math.radians(TURN) * TRACK / 2
        for left, right, mm in ((-SPEED, -SPEED, BACK), (-SPEED, SPEED, quarter)):
            for _ in range(TRIES):
                said = self._person.answer(
                    "Put a hand on his stop button, and type go: "
                ).strip()
                if said != "go":
                    continue
                try:
                    why = self._him.go(left, right, mm)
                except NotReady as e:
                    self._person.tell(f"  He didn't set off: {e}")
                    continue
                if why:  # by a hand on the button, if he went the wrong way
                    self._person.tell(f"  He didn't finish: {why}")
                said = self._person.answer(
                    "What did he do? f: forwards, b: backwards, l: turned left, r:"
                    " turned right, n: nothing, or something else. "
                ).strip()
                if said in WENT:
                    did += said
                    break
            else:
                self._bad("motors", "he never did what he was told")
                return
        if did not in MOTORS:
            self._bad("motors", f"{WENT[did[0]]} and then {WENT[did[1]]} fit no fault")
        elif why := MOTORS[did]:
            self._bad("motors", why)
        else:
            self._good("motors")


# ---- the sums ----


def _quarter(cells: Sequence[tuple[int, int]]) -> Corner:
    return int(fmean(r for r, _ in cells) > 3.5), int(fmean(c for _, c in cells) > 3.5)


def _nearer(now: Grid, bare: Grid) -> list[tuple[int, int]]:
    return [
        (r, c)
        for r in range(8)
        for c in range(8)
        if 0 < now[r][c] < CLOSE and not 0 < bare[r][c] < now[r][c] + CLOSER
    ]


def find_hand(
    wanted: Part, now: dict[Part, Picture], bare: dict[Part, Picture]
) -> Hand | None:
    """The sensor that's asked about may see less of it than the other one does: they
    sit 28 mm apart, and an arm hangs into both views."""
    seen: dict[Part, int] = {}
    for part in DEPTHS:
        if part in now and part in bare:
            many = len(_nearer(now[part].used, bare[part].used))
            if many >= 4:
                seen[part] = many
    if not seen:
        return None
    best = max(seen, key=lambda p: seen[p])
    part = wanted if wanted in seen else best
    used = _quarter(_nearer(now[part].used, bare[part].used))
    given = _quarter(_nearer(now[part].given, bare[part].given))
    return Hand(best, part, used, given)


def turned(given: dict[Corner, Corner]) -> str:
    """What to set in config.hpp, from where each corner was in the sensor's own
    picture. Written out apart from DepthCfg::zone(), which it's about."""
    for how in range(8):
        swap, rows, cols = bool(how & 1), bool(how & 2), bool(how & 4)
        for (row, col), its in given.items():
            i, j = row ^ rows, col ^ cols
            if ((j, i) if swap else (i, j)) != its:
                break
        else:
            values = (f"{str(x).lower()}" for x in (swap, rows, cols))
            return "In config.hpp, transpose, flip_rows and flip_cols: " + ", ".join(
                values
            )
    return "But no setting fits all four corners, so a hand was in the wrong one"


def _by_degree(scan: list[Point]) -> dict[int, float]:
    found: dict[int, list[float]] = {}
    for angle, mm in scan:
        found.setdefault(round(angle) % 360, []).append(mm)
    return {angle: median(many) for angle, many in found.items()}


def something_new(bare: list[Point], now: list[Point]) -> float | None:
    """The middle of what wasn't there before, in degrees."""
    before = _by_degree(bare)
    new = [
        math.radians(angle)
        for angle, mm in _by_degree(now).items()
        if STRUT < mm < THING and before.get(angle, math.inf) - mm > NEARER
    ]
    if len(new) < 5:
        return None
    x, y = fmean(map(math.cos, new)), fmean(map(math.sin, new))
    return math.degrees(math.atan2(y, x)) if math.hypot(x, y) > 0.8 else None


def fit_struts(near: list[float], ahead: float) -> float | None:
    """How far to the left everything seems to be, from the three struts. By themselves
    they can't say: they're almost evenly spaced, so it takes `ahead`, a person's idea
    of it."""
    best, off = 0.0, None
    for tenths in range(round(-10 * BY_HAND), round(10 * BY_HAND) + 1):
        by = ahead + tenths / 10
        inside = [a for a in near if hidden(wrap(a - by))]
        if len(inside) < 0.98 * len(near):
            continue
        # In the middle of all three gaps, and not only somewhere in them
        room = min(
            min(abs(wrap(a - by - edge)) for a in inside)
            for strut in STRUTS
            for edge in strut
        )
        met = all(any(s <= x <= e for x in _both(inside, by)) for s, e in STRUTS)
        if met and (off is None or room > best):
            best, off = room, wrap(by)
    return off


def _both(angles: list[float], by: float) -> list[float]:
    found = [wrap(a - by) for a in angles]
    return found + [a + 360 for a in found]


# ---- the real one ----


class Real:
    """Joins the safety controller's link, the two sensors, and the head: the lidar
    turns only while his eyes are lit, here too."""

    def __init__(
        self,
        link: Link,
        sensors: Sensors,
        head: HeadLink | None,
        settings: tuple[bool, float, bool, int],
        clock: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        self._link, self._sensors, self._head = link, sensors, head
        self._settings, self._clock, self._sleep = settings, clock, sleep
        self._face = Face(random.Random())
        self._heading: tuple[float, float] | None = None  # when, and degrees
        self._command_at = 0.0

    @property
    def settings(self) -> tuple[bool, float, bool, int]:
        return self._settings

    def _tick(self, looks: bool) -> list[Around]:
        lit = (looks or self._sensors.devices.turning) and self._eyes()
        found = self._sensors.tick(looks and lit)
        for g in found:
            if isinstance(g, Gyro):
                self._heading = g.at, g.yaw
        return found

    def _eyes(self) -> bool:
        """Lights them, and says whether people can see it."""
        head = self._head
        if head is None:
            return False
        try:
            head.poll()
            seen, now = head.confirmed(Sign.EYES), self._clock()
            if now >= self._command_at:
                self._command_at = now + 0.04
                lights = self._face.draw(now, Sign.EYES, seen, sensing=True)
                head.send(Command(signs=Sign.EYES, lights=lights))
        except OSError:
            self._head = None
            return False
        return seen

    def look(self) -> Seen:
        began = self._clock()
        heard: Status | None = None
        while heard is None or self._clock() < began + LOOK:
            self._link.look()
            self._tick(False)
            self._sleep(LOOK / 3)
            heard = (self._link.poll() or [heard])[-1]
            if heard is None and self._clock() > began + GONE:
                raise NotReady("his safety controller says nothing")
        s = heard
        return Seen(s.floor_mm, s.hazards, s.faults, dict(self._link.depth))

    def scan(self) -> list[Point]:
        try:
            return self._scan()
        finally:
            self.rest()

    def rest(self) -> None:
        """Until the lidar stands still."""
        # Nobody can say how long the next question takes.
        end = self._clock() + 4  # or it has stopped listening
        while self._sensors.devices.turning and self._clock() < end:
            self._tick(False)
            self._sleep(0.019)

    def _scan(self) -> list[Point]:
        return [
            (wrap(s.start + i * s.step), mm)
            for s in self.slices(1)
            for i, mm in enumerate(s.mm)
            if mm != NOTHING
        ]

    def slices(self, seconds: float) -> list[Slice]:
        """Of the lidar, from when it turns. He's parked. Whoever asks for them has to
        let it stop afterwards, as `scan` does."""
        found: list[Slice] = []
        began: float | None = None
        end = self._clock() + 10
        while (now := self._clock()) < (end if began is None else began + seconds):
            self._link.park()
            for s in self._tick(True):
                if isinstance(s, Slice):
                    began = now if began is None else began
                    found.append(s)
            self._sleep(0.019)
        return found

    def heading(self) -> float | None:
        end = self._clock() + 4
        while self._clock() < end:
            self._tick(False)
            if self._heading and self._clock() - self._heading[0] < 0.2:
                return self._heading[1]
            self._sleep(0.019)
        return None

    def go(self, left: int, right: int, mm: float) -> str:
        """Until his wheels say that they've gone so far, whichever way."""
        link = self._link
        try:
            # He has been touched all over, and the person has just said go.
            ready(link, self._clock, self._sleep, looked=True)
            start = self._state()
            end = self._clock() + 2 * mm / SPEED
            while self._clock() < end:
                link.drive(left, right)
                self._sleep(0.02)
                s = self._state()
                if s.state is not State.RUN:
                    return f"he stopped: {s.causes.name}"
                gone = (
                    abs(a - b) * MM
                    for a, b in zip(s.odometer, start.odometer, strict=True)
                )
                if max(gone) >= mm:
                    return ""
            return "his wheels hardly turned"
        finally:
            for _ in range(25):  # brakes, and then the power goes
                link.park()
                self._sleep(0.02)

    def _state(self) -> Status:
        s = self._link.status
        assert s
        return s


class Terminal:
    def please(self, what: str, words: str) -> None:
        print(f"\n{words}", flush=True)

    def answer(self, words: str) -> str:
        """Only what's typed from now on. An Enter from before, or a `go`, may have been
        meant for something else."""
        if sys.stdin.isatty():
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
        return input(words)

    def tell(self, words: str) -> None:
        print(words, flush=True)


def main(folder: Path) -> int:
    settings = tomllib.loads((folder / "robin.toml").read_text())
    his, clock = fitted(folder / "robin.toml"), time.monotonic
    try:
        head = HeadLink.open(settings["head"])
    except OSError as e:
        print(f"His head can't be reached, so his eyes can't light: {e}")
        head = None
    try:
        link = Link.open(settings["safety"])
    except OSError as e:
        print(f"His safety controller can't be reached: {e}")
        return 1
    him = Real(
        link,
        real(his, clock, whole=True),
        head,
        (bool(his.lidar), his.lidar_front, bool(his.gyro), his.gyro_left),
        clock,
        time.sleep,
    )
    try:
        report = Check(him, Terminal(), clock).run()
    except (NotReady, OSError) as e:
        print(f"\nIt can't go on: {e}")
        return 1
    print("\nRight:")
    print("\n".join(f"  {x}" for x in report.right) or "  nothing")
    print("Wrong:")
    print("\n".join(f"  {x}" for x in report.wrong) or "  nothing")
    return 1 if report.wrong else 0


def _hung_up(*_: object) -> None:
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGHUP, _hung_up)  # the Mac has gone
    try:
        sys.exit(main(Path(sys.argv[1])))
    except KeyboardInterrupt, EOFError:
        print("\nStopped, and nothing was changed.")
        sys.exit(1)
