"""What may stand in his way that his lidar can't see: between two thin legs."""

import math
import random
from collections.abc import Iterable
from dataclasses import replace
from itertools import pairwise

import pytest

from robin.body.shape import BUMPER, HALF_WIDTH, OUTLINE
from robin.body.wire import InFront
from robin.interface.furniture import BACK_AGAIN, STEADY
from robin.interface.sides import Sides
from robin.interface.way import BEAMS, Place, Plan, Scan, eye
from robin.interface.worst import (
    BACK,
    BRIM,
    CELL,
    INTO,
    LASTS,
    LEFT,
    NEAR,
    OPENS,
    OVER,
    REFUSED,
    SEEN,
    STARES,
    STEPS,
    TURNING,
    Worst,
    under,
)
from robin.safety_link import Column, Place as Spot

type Round = tuple[float, float, float]  # m: where it stands, and its radius

LEGS: list[Round] = [(1.5, 0.5, 0.02), (1.5, -0.5, 0.02)]
WALL = 3.0  # m ahead of where he begins, and all round
ANGLES = [math.radians(5.5 * (3.5 - i)) for i in range(8)]


def scan(p: Place, things: Iterable[Round]) -> Scan:
    x0, y0 = eye(p)
    far: list[float | None] = []
    for i in range(BEAMS):
        a = p.heading - math.pi + i * math.tau / BEAMS
        c, s = math.cos(a), math.sin(a)
        best = min(
            ((WALL if v > 0 else -WALL) - o) / v
            for o, v in ((x0, c), (y0, s))
            if abs(v) > 1e-9
        )
        for x, y, r in things:
            along, beside = (x - x0) * c + (y - y0) * s, (y - y0) * c - (x - x0) * s
            if along > 0 and abs(beside) < r:
                best = min(best, along - math.sqrt(r * r - beside * beside))
        far.append(best)
    return Scan(p.at, tuple(far))


class Looks:
    """Him, standing somewhere, and what his senses say there."""

    def __init__(self, things: Iterable[Round] = LEGS) -> None:
        self.worst, self.things = Worst(), list(things)
        self.at, self.x = 100.0, 0.0
        self.turns(STEADY)

    @property
    def place(self) -> Place:
        return Place(self.at, self.x, 0, 0)

    def turns(self, n: int = 1) -> None:
        for _ in range(n):
            self.at += 0.1
            self.last = self.worst.cut(scan(self.place, self.things), self.place)

    def sees(self, thing: float | None = None, up: int = 1, down: int = 1) -> None:
        """In each column. `thing`: m ahead. Without one, it's open all the way."""
        for upper, n in ((True, up), (False, down)):
            columns = tuple(self.column(a, thing, upper) for a in ANGLES)
            for _ in range(n):
                self.at += 0.03
                self.worst.looks(InFront(self.at, upper, columns), self.place)
        self.turns()

    @staticmethod
    def column(a: float, thing: float | None, upper: bool) -> Column:
        def spot(ahead: float, up: int = 0) -> Spot:
            return Spot(round(1000 * ahead), round(1000 * ahead * math.tan(a)), up)

        begin = 0.38 if upper else 0.12
        if thing is None:
            return Column(None, (spot(begin), spot(1.0)))
        clear = (spot(begin), spot(thing)) if thing > begin else None
        return Column(spot(thing, 400), clear)

    @property
    def ahead(self) -> float:
        """m to the first thing straight ahead of the axle, as it was cut."""
        [far] = [self.last.far[BEAMS // 2]]
        assert far is not None
        return far + eye(self.place)[0] - self.x


def test_between_two_legs_its_shut() -> None:
    looks = Looks()
    looks.worst.close = True
    looks.turns()
    assert looks.ahead == pytest.approx(1.5, abs=0.05)


def test_and_as_far_out_as_a_top_may_stick() -> None:
    """The finder's way led right round the corner of a table, where his sides won't
    go, and he stood there until he gave up."""
    looks = Looks()
    assert looks.ahead == pytest.approx(1.5 - BRIM, abs=0.05)
    looks.x = 0.6
    looks.sees(0.9, up=OPENS, down=OPENS)  # the edge is right where the legs are
    assert looks.ahead == pytest.approx(0.9, abs=0.06)


def test_but_never_so_near_that_the_finder_has_him_in_it() -> None:
    looks = Looks([(-0.5, 0.4, 0.02), (0.5, 0.4, 0.02)])
    x0, y0 = eye(looks.place)
    for i, r in enumerate(looks.last.far):
        a = i * math.tau / BEAMS - math.pi
        x, y = x0 + (r or 0) * math.cos(a), y0 + (r or 0) * math.sin(a)
        assert not under(looks.place, x, y, LEFT - 0.01)


def test_a_reading_missing_here_and_there_changes_nothing() -> None:
    looks = Looks([])
    for i in range(9):
        looks.at += 0.1
        whole = scan(looks.place, LEGS)
        far = [None if j % 3 == i % 3 else r for j, r in enumerate(whole.far)]
        looks.last = looks.worst.cut(Scan(looks.at, tuple(far)), looks.place)
    assert looks.ahead == pytest.approx(1.5 - BRIM, abs=0.05)


@pytest.mark.parametrize(
    "things",
    [
        [],
        [LEGS[0]],  # one alone
        [(1.5, 0.5, 0.08), (1.5, -0.5, 0.08)],  # too thick for legs
        [(1.5, 1.2, 0.02), (1.5, -1.2, 0.02)],  # too far apart
    ],
)
def test_nothing_else_is_doubted(things: list[Round]) -> None:
    looks = Looks(things)
    assert looks.ahead == pytest.approx(WALL, abs=0.05) and not looks.worst.doubts


def doorway(p: Place) -> Scan:
    """A thin wall across the room at x = 1.5 with a door in it, 0.8 m wide."""
    x0, y0 = eye(p)
    far: list[float | None] = []
    for i, r in enumerate(scan(p, []).far):
        a = p.heading - math.pi + i * math.tau / BEAMS
        d = (1.5 - x0) / math.cos(a) if abs(math.cos(a)) > 1e-9 else math.inf
        assert r is not None
        far.append(d if 0 < d < r and abs(y0 + d * math.sin(a)) > 0.4 else r)
    return Scan(p.at, tuple(far))


@pytest.mark.parametrize("x", [0.0, 1.2, 1.35, 1.42])
def test_a_doorway_isnt_doubted(x: float) -> None:
    """He drives past it, near the wall. Along the wall, only its end is seen, and the
    next reading is far off."""
    worst = Worst()
    for i in range(45):
        p = Place(i / 10, x, 2.2 - 0.1 * i, -math.pi / 2)
        assert worst.cut(doorway(p), p).far == doorway(p).far
    assert not worst.doubts


def test_nor_are_two_legs_with_a_wall_between_them() -> None:
    wall = [(1.2 + 0.03 * i, 0.0) for i in range(20)]
    for drawn, doubted in (wall, False), ([(1.5, 0.0)], True):
        worst = Worst(Plan(drawn))  # the dot is a leg that has long gone
        for i in range(5):
            p = Place(i / 10, 0, 0, 0)
            worst.cut(scan(p, LEGS), p)
        assert worst.doubts is doubted


def test_the_end_of_a_wall_on_the_map_is_no_leg() -> None:
    drawn = [(1.5, 0.5 + 0.03 * i) for i in range(20)]
    looks = Looks()
    looks.worst = Worst(Plan(drawn))
    looks.turns(STEADY)
    assert looks.ahead > 2
    looks.worst = Worst(Plan([(1.5, 0.5), (1.5, -0.5)]))  # but a leg that's drawn is
    looks.turns(STEADY)
    assert looks.ahead < 2


@pytest.mark.parametrize(
    "x, y, him",
    [
        *[(0.08, 0.2, True), (0.2, 0.0, False), (-0.05, 0.2, True)],
        *[(-0.3, 0.0, True), (-0.3, 0.15, False), (-0.45, 0.0, False)],
    ],
)
def test_he_isnt_shut_in_by_what_he_stands_on(x: float, y: float, him: bool) -> None:
    a = 0.7
    p = Place(0, 1, 2, a)
    c, s = math.cos(a), math.sin(a)
    assert under(p, 1 + x * c - y * s, 2 + x * s + y * c) is him


def test_with_his_bumper_between_two_legs_he_can_still_get_out() -> None:
    """There's nothing in the way where he is."""
    looks = Looks()
    looks.x = 1.5 - BUMPER / 1000 + 0.02
    looks.turns()
    x0, y0 = eye(looks.place)
    raw = scan(looks.place, looks.things).far
    cut = 0
    for i, (r, was) in enumerate(zip(looks.last.far, raw, strict=True)):
        if r == was:
            continue
        cut += 1
        a = i * math.tau / BEAMS - math.pi
        assert r is not None
        assert not under(looks.place, x0 + r * math.cos(a), y0 + r * math.sin(a))
    assert cut  # to each side of him it's as shut as before


def test_nothing_hangs_between_two_legs_that_he_stands_between() -> None:
    """So the whole way is open. Otherwise the rest of it would hold him fast, and he
    couldn't turn."""
    looks = Looks()
    looks.x = 1.5
    looks.turns()
    assert looks.last.far == scan(looks.place, looks.things).far
    looks.x = 0  # and it stays so
    looks.turns()
    assert looks.ahead > 2


def test_nor_if_only_a_corner_of_his_stands_on_the_line() -> None:
    """A table can't be where he is. But for a moment his reckoning may be out."""
    back, side = (x / 1000 for x in OUTLINE[-1])  # his tail
    x, y = 0.028 - back, side - 0.028
    looks = Looks([(x + t, y + t, 0.02) for t in (-0.15, 0.45)])

    def edge() -> bool:
        return bool(looks.worst._edges)  # pyright: ignore[reportPrivateUsage]

    assert edge()
    looks.turns(round(10 * INTO[1]) + 1)
    assert not edge()


def test_a_leg_counts_once_it_has_stood_there() -> None:
    looks = Looks([])
    looks.things = LEGS
    looks.turns(STEADY - 1)
    assert looks.ahead > 2
    looks.turns()
    assert looks.ahead < 2
    looks.things = []
    looks.turns(STEADY)
    assert looks.ahead > 2


def near(things: Iterable[Round] = LEGS, off: float = NEAR + 0.05) -> Looks:
    """He dares, and has driven up to the way between the legs."""
    looks = Looks(things)
    looks.worst.dares = True
    looks.x = 1.5 - off
    looks.turns()
    return looks


def test_he_may_drive_up_to_what_nobody_knows() -> None:
    looks = near()
    assert looks.ahead > 2
    looks.x = 1.5 - NEAR + 0.05
    looks.turns()
    assert looks.ahead < NEAR
    assert looks.worst.doubts


def test_its_open_once_both_sensors_have_looked() -> None:
    looks = near(off=0.7)
    looks.sees(up=OPENS)
    looks.sees(up=OPENS, down=0)
    assert looks.ahead < 1  # only the upper one so far
    looks.sees(down=OPENS)
    assert looks.ahead > 2
    looks.worst.dares = False
    looks.x = 0
    looks.turns()
    assert looks.ahead > 2


def test_what_he_has_seen_since_the_last_turn_of_the_lidar_counts() -> None:
    """Most of it is only worked out once a turn."""
    looks = near(off=0.7)
    p, worst = looks.place, looks.worst
    before = worst.beside(p)
    columns = tuple(looks.column(a, None, True) for a in ANGLES)
    for upper in [True, False] * OPENS:
        worst.looks(InFront(p.at, upper, columns), p)
    after = worst.beside(p)
    assert len(after) < len(before)
    assert sorted(after) == sorted(worst.beside(replace(p, at=p.at + 0.001)))


def opened() -> Looks:
    looks = near(off=0.7)
    looks.sees(up=OPENS, down=OPENS)
    return looks


def test_open_in_the_middle_is_open_to_both_ends() -> None:
    """He only sees so much of it from there. But a table's edge would go the whole
    way, and where he hasn't looked it would hold his sides back."""
    looks = near([(1.5, 0.9, 0.02), (1.5, -0.9, 0.02)], off=0.7)
    assert max(left for _, left in looks.worst.beside(looks.place)) > 0.6
    looks.sees(up=OPENS)
    assert looks.worst.beside(looks.place)
    looks.sees(up=OPENS, down=OPENS)
    assert looks.worst.beside(looks.place) == []


def test_what_he_did_see_in_it_stays_shut() -> None:
    looks = near([(1.5, 0.9, 0.02), (1.5, -0.9, 0.02)], off=0.7)
    p, sees = looks.place, InFront(looks.at, True, (Column(Spot(700, 250, 400), None),))
    for i in range(SEEN):
        looks.worst.looks(sees, Place(looks.at + i * 0.2, p.x, p.y, 0))
    looks.sees(up=OPENS, down=OPENS)
    assert any(abs(left - 0.25) < 0.05 for _, left in looks.worst.beside(looks.place))


def test_a_gap_that_he_doesnt_fit_through_isnt_one_beside_what_he_saw() -> None:
    """A thin top, that his sensors missed in the middle and saw on both sides."""
    looks = near(off=0.7)
    p = looks.place
    seen = tuple(Column(Spot(670, left, 440), None) for left in (200, -150))
    for i in range(SEEN):
        looks.worst.looks(
            InFront(looks.at, True, seen), Place(looks.at + i * 0.2, p.x, p.y, 0)
        )
    looks.at += SEEN * 0.2
    looks.sees(up=OPENS, down=OPENS)
    beside = [left for ahead, left in looks.worst.beside(looks.place) if ahead > 0.6]
    assert max(b - a for a, b in pairwise(sorted(beside))) < 0.05
    assert min(beside) < -0.45 and max(beside) > 0.45
    # Looking on, he learns nothing new there, or he'd try that way over and over.
    learnt = looks.worst.learnt
    looks.sees(up=OPENS, down=OPENS)
    assert looks.worst.learnt == learnt
    # On the next trip he has to see it again, and here it's gone.
    looks.worst.begin(looks.at)
    looks.worst.dares = True
    looks.sees(up=OPENS, down=OPENS)
    assert looks.worst.beside(looks.place) == []


def test_but_one_that_he_fits_through_is() -> None:
    looks = near([(1.5, 0.9, 0.02), (1.5, -0.9, 0.02)], off=0.7)
    p, sees = looks.place, InFront(looks.at, True, (Column(Spot(700, 250, 400), None),))
    for i in range(SEEN):
        looks.worst.looks(sees, Place(looks.at + i * 0.2, p.x, p.y, 0))
    looks.sees(up=OPENS, down=OPENS)
    beside = [left for _, left in looks.worst.beside(looks.place)]
    assert beside and not any(-0.6 < left < 0.15 for left in beside)


def test_nor_is_there_anything_where_he_stands_himself() -> None:
    looks = near(off=0.7)
    p, sees = looks.place, InFront(looks.at, True, (Column(Spot(700, 400, 400), None),))
    for i in range(SEEN):
        looks.worst.looks(sees, Place(looks.at + i * 0.2, p.x, p.y, 0))
    looks.at, looks.x = looks.at + SEEN * 0.2, 1.5
    looks.turns()
    beside = looks.worst.beside(looks.place)
    assert beside and not any(under(Place(0, 0, 0, 0), *at, 0) for at in beside)
    # No edge runs from leg to leg through him. So what he saw is no part of one, and
    # its top may go on in any direction, not only along that line.
    assert max(abs(ahead) for ahead, _ in beside) > BRIM / 2


def test_open_wears_off() -> None:
    looks = opened()
    looks.worst.dares = False
    looks.at += LASTS - 5
    looks.turns()
    assert looks.ahead > 2
    looks.at += 10
    looks.turns()
    assert looks.ahead < 1


def test_what_he_saw_before_the_table_came_says_nothing() -> None:
    """In a trial he'd looked there minutes before, and touched its edge."""
    looks = opened()
    looks.things = []
    looks.turns(STEADY)
    assert not looks.worst.doubts
    looks.at += BACK_AGAIN
    looks.things = list(LEGS)
    looks.turns(STEADY)
    looks.worst.dares = False
    looks.turns()
    assert looks.ahead < 1 and looks.worst.beside(looks.place)


def test_but_a_leg_that_he_lost_sight_of_for_a_moment_is_the_same_one() -> None:
    looks = opened()
    looks.things = LEGS[:1]
    looks.turns(STEADY)
    looks.things = list(LEGS)
    looks.turns(STEADY)
    looks.worst.dares = False
    looks.turns()
    assert looks.ahead > 2


def seen_between_legs() -> Looks:
    """On an earlier trip. Now it's only doubted."""
    looks = near([(1.5, 0.3, 0.02), (1.5, -0.3, 0.02)], off=0.62)
    for _ in range(SEEN):
        looks.at += 0.1
        looks.sees(thing=0.62)
    looks.at += 1
    looks.worst.begin(looks.at)
    looks.turns()
    return looks


def test_what_he_saw_between_legs_goes_when_they_do() -> None:
    """He'd be held for good by a table that somebody took away behind his back."""
    looks = seen_between_legs()
    assert looks.worst.doubts and looks.worst.beside(looks.place)
    looks.things = []
    looks.turns(STEADY)
    assert not looks.worst.doubts and not looks.worst.beside(looks.place)


def test_but_not_while_one_of_them_still_stands() -> None:
    """He may only have lost sight of the other."""
    looks = seen_between_legs()
    looks.things = looks.things[:1]
    looks.turns(STEADY)
    assert looks.worst.doubts


def test_nor_on_the_trip_on_which_he_saw_it() -> None:
    looks = near([(1.5, 0.3, 0.02), (1.5, -0.3, 0.02)], off=0.62)
    for _ in range(SEEN):
        looks.at += 0.1
        looks.sees(thing=0.62)
    looks.things = []
    looks.turns(STEADY)
    assert is_shut(looks)


def test_beside_him_a_thing_is_where_he_saw_it() -> None:
    """Not in the middle of its square, which may be a few cm farther off."""
    looks = Looks([])
    for _ in range(SEEN):
        looks.at += 0.1
        looks.sees(thing=0.62)
    looks.sees(0.62, up=OPENS, down=OPENS)
    ahead = [x for x, left in looks.worst.beside(looks.place) if abs(left) < 0.02]
    assert min(ahead) == pytest.approx(0.62, abs=0.006)


def test_a_thing_counts_for_more_than_any_number_of_open_looks() -> None:
    """A thin top shows in one picture of four."""
    looks = near(off=0.7)
    for _ in range(SEEN):
        looks.sees(up=OPENS - 1, down=OPENS - 1)
        looks.sees(0.7)
    looks.sees(up=99, down=99)
    assert looks.ahead == pytest.approx(0.7, abs=0.06)
    # The next trip has to look again.
    looks.worst.begin(looks.at)
    looks.turns()
    assert looks.ahead < 1 and looks.worst.doubts
    looks.sees(up=OPENS, down=OPENS)
    assert looks.ahead > 2


def test_any_sense_may_shut_a_way_though_there_are_no_legs() -> None:
    looks = Looks([])
    for _ in range(SEEN):
        assert looks.ahead > 2
        looks.sees(0.8)
    looks.sees(0.8, up=OPENS, down=OPENS)
    assert looks.ahead == pytest.approx(0.8, abs=0.06)
    assert not looks.worst.doubts  # there's nothing to look at again


def test_somebody_who_walks_by_leaves_nothing_behind() -> None:
    looks = Looks([])
    for i in range(9):
        looks.sees(0.4 + 0.07 * i)
    assert looks.ahead > 2


def test_nor_does_somebody_who_stands_in_front_of_him_for_a_while() -> None:
    """A depth sensor saw their leg just before the lidar did, and only once. Then they
    hid that spot from him for so long that he took it for shut, on the whole trip."""
    looks = Looks([])
    looks.sees(0.5, up=1, down=0)
    looks.things = [(0.5, 0.0, 0.09)]
    looks.turns()
    hidden_from(looks)
    looks.x -= BACK - 0.05  # as he does to look again
    hidden_from(looks)
    looks.x, looks.things = 0.0, []
    looks.turns()
    assert looks.ahead > 2


@pytest.mark.parametrize("far", [WALL - 0.05, 2.0])
def test_what_the_lidar_sees_too_or_is_far_off_adds_nothing(far: float) -> None:
    looks = Looks([])
    looks.x = 2.0 if far > 2 else 0.0
    looks.turns()
    before = looks.last.far
    for _ in range(9):
        looks.sees(far - looks.x)
    assert looks.last.far == before


def hidden_from(looks: Looks, n: int = STARES) -> None:
    for _ in range(n):
        looks.at += 0.066
        columns = (Column(None, None),) * 8
        looks.worst.looks(InFront(looks.at, True, columns), looks.place)
    looks.turns()


def stares(looks: Looks, n: int = STARES) -> None:
    """And it doesn't come open. The floor is too dark for the sensor, say."""
    assert looks.worst.doubts
    hidden_from(looks, n)


def is_shut(looks: Looks) -> bool:
    """Seen from far off, where he'd dare to go up to what's only doubtful."""
    was, looks.x = looks.x, 0
    looks.turns()
    found, looks.x = looks.ahead < 1.6, was
    return found


def test_if_it_doesnt_come_open_from_farther_off_either_its_shut() -> None:
    looks = near(off=0.7)
    stares(looks)
    assert not is_shut(looks)
    stares(looks)
    assert is_shut(looks)


def test_he_steps_back_to_look_from_there() -> None:
    """What was there may be gone, and his safety controller remembers it until it sees
    past it. He once stood in front of a chair as it was taken away, and took the empty
    floor for shut."""
    looks = near(off=0.7)
    stares(looks, STARES - 1)
    assert not looks.worst.steps_back(looks.place)
    stares(looks, 1)
    assert looks.worst.steps_back(looks.place)
    looks.x -= BACK - 0.01
    assert looks.worst.steps_back(looks.place)
    looks.x -= 0.02
    assert not looks.worst.steps_back(looks.place)
    looks.x += BACK
    assert not looks.worst.steps_back(looks.place), "once is enough"


def test_if_he_cant_step_back_he_doesnt_try_for_ever() -> None:
    looks = near(off=0.7)
    stares(looks)
    looks.at += STEPS + 0.1
    assert not looks.worst.steps_back(looks.place)


@pytest.mark.parametrize(("off", "way"), [(0.3, -1), (-0.4, 1), (0.6, 0)])
def test_he_steps_away_from_what_is_too_near_to_be_looked_at(
    off: float, way: int
) -> None:
    """It was there on an earlier trip. He stood with it 6 cm in front of his bumper,
    couldn't look at it from there, and took himself to be shut in."""
    looks = Looks([])
    for _ in range(SEEN):
        looks.at += 0.1
        looks.sees(0.6)
    looks.x = 0.6 - off
    looks.worst.begin(looks.at)
    assert looks.worst.steps_back(looks.place) == way
    looks.x += way * (BACK + 0.01)
    assert not looks.worst.steps_back(looks.place)


@pytest.mark.parametrize(
    ("was", "back", "later", "gone"),
    [
        (0.08, 0.0, True, True),
        (4.0, 0.0, True, False),  # it never knew of anything there
        (0.08, 0.1, True, False),  # he has moved, so it may just have forgotten
        (0.08, 0.0, False, False),  # he saw it on this very trip
    ],
)
def test_if_the_safety_controller_sees_past_it_its_gone(
    was: float, back: float, later: bool, gone: bool
) -> None:
    """A wall behind him, and just ahead a bed that somebody took away. He couldn't
    look at it from there, nor step back, and stood there trip after trip."""
    looks = Looks([])
    for _ in range(SEEN):
        looks.at += 0.1
        looks.sees(0.6)
    looks.x = 0.6 - 0.2
    looks.at += 0.1
    looks.worst.held(False, was, looks.place)
    if later:
        looks.worst.begin(looks.at)
    looks.x -= back
    looks.at += 0.1
    looks.worst.held(False, 2.4, looks.place)
    assert (not looks.worst.beside(looks.place)) == gone


def test_how_long_he_looked_on_an_earlier_trip_doesnt_count() -> None:
    looks = near(off=0.7)
    stares(looks, STARES - 1)
    looks.worst.begin(looks.at)
    stares(looks, STARES - 1)
    assert not looks.worst.steps_back(looks.place)


def test_from_far_off_a_thing_is_drawn_no_wider_than_it_may_be() -> None:
    """A column is 115 mm wide by then. One chair would close a way that he fits
    through, and on the same trip nothing opens it again."""
    looks = Looks([])
    [c] = [i for i, a in enumerate(ANGLES) if a == min(ANGLES, key=abs)][:1]
    a, far = ANGLES[c], 1.3
    seen = Spot(round(1000 * far), round(1000 * far * math.tan(a)), 400)
    columns = [Column(None, None)] * 8
    columns[c] = Column(seen, None)
    for _ in range(SEEN):
        looks.at += 0.11
        looks.worst.looks(InFront(looks.at, True, tuple(columns)), looks.place)
    looks.turns()
    x0, _ = eye(looks.place)
    cut = [
        r * math.sin(i * math.tau / BEAMS - math.pi)
        for i, r in enumerate(looks.last.far)
        if r is not None and r < WALL - x0 - 0.2 and abs(i - BEAMS // 2) < 40
    ]
    wide = max(cut) - min(cut)
    assert 0.04 < wide < 0.1


@pytest.mark.parametrize("shift", [0.0, 0.01, 0.02, 0.03, 0.04])
def test_a_table_is_drawn_where_it_ends_and_not_where_his_square_does(
    shift: float,
) -> None:
    """Two of them 600 mm apart leave him room, but not if each is drawn too wide."""
    looks = Looks([(1.5, 0.3 + shift, 0.012), (1.5, 1.2, 0.02)])
    assert looks.worst.doubts
    looks.worst.close = True
    looks.turns()
    x0, _ = eye(looks.place)
    ends: list[float] = []
    for i, r in enumerate(looks.last.far):
        assert r
        a = i * math.tau / BEAMS - math.pi
        if 1.4 < r * math.cos(a) + x0 < 1.6 and r * math.sin(a) > 0:
            ends.append(r * math.sin(a))
    assert min(ends) == pytest.approx(0.3 + shift, abs=0.013)


def refuse(looks: Looks, clear: float, seconds: float = REFUSED + 0.1) -> None:
    for _ in range(math.ceil(seconds / 0.05)):
        looks.at += 0.05
        looks.worst.held(True, clear, looks.place)
    looks.worst.held(False, 4, looks.place)
    looks.turns()


def test_what_it_only_remembers_isnt_where_he_looks() -> None:
    """Somebody stood right beside him, and has gone. It holds him until he backs off,
    and says how far he sees now, which is right across the room. In the hall of the
    invented home, that shut the way at its far end for the rest of the trip."""
    looks = Looks([])
    for _ in range(2):
        refuse(looks, 1.2)
    assert looks.ahead > 2


def test_where_the_safety_controller_wont_go_is_shut() -> None:
    looks = Looks([])
    refuse(looks, 0.3, REFUSED - 0.1)
    assert looks.ahead > 2
    refuse(looks, 0.3)
    assert looks.ahead == pytest.approx(0.388, abs=0.06)
    # Somebody stood there perhaps. So he may look once more, but not twice.
    looks.sees(up=OPENS, down=OPENS)
    assert looks.ahead > 2
    refuse(looks, 0.3)
    looks.sees(up=99, down=99)
    assert looks.ahead == pytest.approx(0.388, abs=0.06)


def test_a_long_refusal_is_one() -> None:
    looks = Looks([])
    refuse(looks, 0.3, 20)
    looks.sees(up=OPENS, down=OPENS)
    assert looks.ahead > 2


def test_what_he_was_told_isnt_changed() -> None:
    """The lidar's own picture says where he is, so it has to stay as it was."""
    looks = Looks()
    raw = scan(looks.place, looks.things)
    before = raw.far
    cut = looks.worst.cut(raw, looks.place)
    assert raw.far is before and cut.far != before
    assert all(
        c is not None and r is not None and c <= r
        for c, r in zip(cut.far, before, strict=True)
    )


def test_what_is_too_near_to_look_at_isnt_shut_for_good() -> None:
    looks = near(off=0.36)  # the upper sensor begins at 0.38
    looks.sees(up=STARES + 5, down=STARES + 5)
    looks.x -= 0.2  # he backs off, and now it can come open
    looks.turns()
    looks.sees(up=OPENS, down=OPENS)
    assert looks.ahead > 2


def test_hemmed_in_he_may_turn_to_a_doubtful_place_and_look() -> None:
    """Somebody has put a table down beside him. It's nearer than he may drive to, and
    he can't see it from where he stands."""

    def table(left: float) -> list[Round]:
        return [(-0.5, left, 0.02), (0.5, left, 0.02)]

    def doubted(left: float, dares: bool) -> bool:
        looks = Looks(table(left))
        looks.worst.dares = dares
        looks.turns()
        far = looks.last.far[BEAMS * 3 // 4]  # to his left
        assert far is not None
        return far < left + 0.05

    assert doubted(0.6, False) and not doubted(0.6, True)
    close = TURNING - 0.05  # his tail would meet it before he had turned
    assert doubted(close, False) and doubted(close, True)


def test_he_turns_to_the_doubtful_place_thats_nearest_to_where_he_looks() -> None:
    looks = Looks([(-0.5, 0.6, 0.02), (0.5, 0.6, 0.02)])  # a table to his left
    off = looks.worst.to_look(looks.place)
    assert off and 0.5 < off < math.pi / 2
    turned = Place(looks.at, 0, 0, math.pi)
    assert (off := looks.worst.to_look(turned)) and -math.pi / 2 < off < -0.5
    assert Looks([]).worst.to_look(looks.place) is None
    assert Looks().worst.to_look(looks.place) is None  # it's too far off to matter


# ---- his sides ----

EDGE = 0.35  # m from its middle to each side of a table


def passes(
    towards: float,
    off: float,
    dares: bool,
    out: float = 0.02,
    speed: float = 0.1,
    edge: float = EDGE,
) -> float:
    """He drives past a table that nobody has looked at, as if it wasn't there. How
    near does any part of him come to its edge, in m? That's `out` past its legs."""
    leg = edge - out
    table = [(x, y, 0.02) for x in (-leg, leg) for y in (-leg, leg)]
    c, s = math.cos(towards), math.sin(towards)
    x, y, nearest = off - 0.8 * c, edge + 0.2 - 0.8 * s, math.inf
    worst, sides = Worst(), Sides()
    worst.begin(100)
    for i in range(300):
        p = Place(100 + i / 20, x, y, towards)
        if i % 2 == 0:
            seen = scan(p, table)
            worst.cut(seen, p)
            sides.sees(seen, p, worst.beside(p))
        worst.dares = dares and i > 10
        if i > 2 * STEADY:
            gone = sides.room(p, speed, 0) * speed / 20
            x, y = x + gone * c, y + gone * s
        for k in range(round(200 * edge) + 1):
            dx, dy = k / 100 - edge - x, edge - y
            if under(p, dx + x, dy + y, 0):
                return 0.0
            nearest = min(nearest, math.hypot(dx, dy))
    return nearest


@pytest.mark.parametrize("dares", [True, False])
@pytest.mark.parametrize(
    "degrees, off", [(-33, -0.03), (-10, 0.24), (-10, 0.3), (-60, 0.18), (-45, 0.06)]
)
def test_a_corner_of_his_never_meets_what_nobody_has_looked_at(
    degrees: int, off: float, dares: bool
) -> None:
    """The finder isn't told of what's as near as that, or he'd be shut in. His sides
    are. Driving along it, he hasn't been through it."""
    assert passes(math.radians(degrees), off, dares) > 0


@pytest.mark.parametrize("degrees, off", [(-33, -0.03), (-10, 0.24), (-45, 0.06)])
def test_a_tables_top_sticks_out_past_its_legs(degrees: int, off: float) -> None:
    """He sees only the legs. In one trial he kept clear of the line between them, and
    met the top."""
    assert passes(math.radians(degrees), off, False, out=OVER) > 0


def meets(
    off_wall: float, *, turned: float = 0.0, noise: float = 0.0, wide: float = 0.7
) -> float:
    """He drives along a wall, towards a table that stands against it. How far does his
    bumper get past its edge, in m? Its two legs there are `off_wall` from the wall."""
    ends = 1.9, WALL - off_wall
    table = [(x, y, 0.02) for x in (0.02, wide - 0.02) for y in ends]
    r, worst, sides = random.Random(1), Worst(), Sides()
    worst.begin(100)
    x, y = -1.0, 2.5 - math.tan(turned)
    for i in range(400):
        p = Place(100 + i / 20, x, y, turned)
        if i % 2 == 0:
            far = [f and f + r.gauss(0, noise) for f in scan(p, table).far]
            seen = Scan(p.at, tuple(far))
            worst.cut(seen, p)
            sides.sees(seen, p, worst.beside(p))
        if i > 2 * STEADY:
            gone = sides.room(p, 0.1, 0) * 0.1 / 20
            x, y = x + gone * math.cos(turned), y + gone * math.sin(turned)
    c, s = math.cos(turned), math.sin(turned)
    front = BUMPER / 1000
    return max(
        x + front * c - side * s for side in (-HALF_WIDTH / 1000, HALF_WIDTH / 1000)
    )


@pytest.mark.parametrize("off_wall", [0.03, 0.056, 0.1, 0.14, 0.2])
@pytest.mark.parametrize("turned", [-0.3, 0.0, 0.3])
@pytest.mark.parametrize("noise", [0.0, 0.005])
def test_a_leg_close_to_a_wall_is_one_too(
    off_wall: float, turned: float, noise: float
) -> None:
    """It doesn't stand clear, so he didn't know it, nor the edge that goes to it. In
    one trial he met a bed and a table like that."""
    assert meets(off_wall, turned=turned, noise=noise) < 0


# Of a bed, 1.9 m from a wall.
FOOT: list[Round] = [(1.0, 1.1, 0.02), (2.5, 1.1, 0.02)]


def beside_a_bed(things: list[Round], y: float = 2.0, drawn: bool = True) -> float:
    """How far can he go, between its foot and the wall to his left, in m?"""
    wall = [(x / 40, WALL) for x in range(-100, 101)] if drawn else []
    worst, p = Worst(Plan(wall)), Place(100, 0, y, 0)
    far = None
    for _ in range(2 * STEADY):
        far = worst.cut(scan(p, things), p).far[BEAMS // 2]
    assert far is not None
    return far + eye(p)[0]


def test_two_legs_in_front_of_a_wall_may_be_a_bed() -> None:
    """Its head has a board and no legs, or they're too close to the wall to see."""
    assert beside_a_bed(FOOT) == pytest.approx(1.0 - BRIM, abs=0.06)
    seen = [*FOOT, (2.5, WALL - 0.05, 0.02)]  # but only the one on its far side
    assert beside_a_bed(seen) == pytest.approx(1.0 - BRIM, abs=0.06)


@pytest.mark.parametrize(
    "things, y",
    [
        ([*FOOT, (1.0, 2.2, 0.02), (2.5, 2.2, 0.02)], 2.6),  # a table, clear of it
        ([*FOOT, (2.5, 2.2, 0.02)], 2.6),  # the same, and one leg is hidden
        ([(x, y - 0.5, r) for x, y, r in FOOT], 2.0),  # 2.4 m from it
        ([FOOT[0], (2.5, 0.8, 0.02)], 2.0),  # askew
    ],
)
def test_but_not_any_two_legs(things: list[Round], y: float) -> None:
    assert beside_a_bed(things, y) == pytest.approx(WALL, abs=0.06)


def test_where_he_stands_there_is_no_bed() -> None:
    """Between two legs and a wall behind him, he took them for one, and himself for
    shut in by its sides."""
    legs: list[Round] = [(1.0, 2.0, 0.02), (2.0, 2.0, 0.02)]
    wall = [(x / 40, WALL) for x in range(-100, 101)]
    worst = Worst(Plan(wall))
    for x, known in (0.2, True), (1.5, False):  # beside it, and in it
        p = Place(100, x, 2.5, 0)
        for _ in range(2 * STEADY):
            worst.cut(scan(p, legs), p)
        side = [q for q in worst.beside(p) if 0.1 < q[1] < 0.4]
        assert bool(side) is known


def test_nor_where_the_map_has_no_wall() -> None:
    assert beside_a_bed(FOOT, drawn=False) == pytest.approx(WALL, abs=0.06)


def test_three_corners_make_a_fourth_until_he_has_looked_there() -> None:
    """The end of a wall, or a cupboard, hides it."""
    three: list[Round] = [(1.0, 1.4, 0.02), (2.0, 1.4, 0.02), (2.0, 0.4, 0.02)]
    worst, p = Worst(), Place(100, 0, 0, 0)
    x0, y0 = eye(p)
    # Too thick for a leg, and in front of (1.0, 0.4).
    hides = x0 + 0.7 * (1.0 - x0), y0 + 0.7 * (0.4 - y0), 0.06

    def edge() -> bool:
        there = worst.beside(Place(100, 0.5, 0.9, 0))
        return any(abs(x - 0.5) < 0.04 and abs(y) < 0.1 for x, y in there)

    for things, known in (
        ([*three, hides], True),
        (three, False),  # nothing hides it now, and there's no leg
        ([*three, hides], False),  # he remembers that
    ):
        for _ in range(2 * STEADY):
            worst.cut(scan(p, things), p)
        assert edge() is known
    worst.begin(100)  # but not on the next trip: somebody may have moved it
    worst.cut(scan(p, [*three, hides]), p)
    assert edge()


def test_a_leg_between_other_things_is_one_too() -> None:
    """On the one side of it the next reading was far off, and the one after that near.
    He took the three for a wall that he looks along."""
    x0, y0 = eye(Place(0, 0, 0, 0))
    leg = math.atan2(0.5 - y0, 1.5 - x0)
    for beams in 1.6, 1.8, 2.0, 2.2, 2.4:
        a = leg + beams * math.tau / BEAMS + 0.02 / 1.6 + math.asin(0.1 / 0.9)
        near = x0 + 0.9 * math.cos(a), y0 + 0.9 * math.sin(a), 0.1
        assert Looks([*LEGS, near]).ahead == pytest.approx(1.5 - BRIM, abs=0.06)


def test_pipes_along_a_wall_are_a_table_too() -> None:
    pipes = [(WALL - 0.05, y, 0.02) for y in (-0.5, 0.5)]
    assert Looks(pipes).ahead == pytest.approx(WALL - 0.05 - BRIM, abs=0.03)


def test_a_wall_beside_one_leg_never_says_that_there_is_no_edge() -> None:
    """In one trial a box stood just behind a table's leg. Seen at a slant it ran
    straight on to both sides of that, along the table. So he took the leg for one at a
    wall, and the edge for none, and turned into it."""
    legs = [(x, y, 0.02) for x in (2.18, 2.84) for y in (1.49, 2.15)]
    box = [(2.97 + i / 100, 1.62, 0.02) for i in range(45)]
    bench = [(2.0 + i / 100, 1.62, 0.02) for i in range(100)]  # pushed under it
    for behind, drawn in ([], False), (box, False), (box, True), (bench, True):
        worst = Worst(Plan([(x, y) for x, y, _ in behind] if drawn else []))
        place = Place(100, 2.1, 1.15, 0.0)
        for _ in range(STEADY):
            worst.cut(scan(place, [*legs, *behind]), place)
        there = [(2.1 + x, 1.15 + y) for x, y in worst.beside(place)]
        assert any(math.dist(at, (2.5, 1.49)) < 0.06 for at in there)


def test_nor_that_there_is_no_bed() -> None:
    """Only from a leg at a wall that's on the map does no bed go on to one."""
    box = [(2.4 + i / 100, 1.0, 0.02) for i in range(45)]
    assert beside_a_bed([*FOOT, *box]) == pytest.approx(1.0 - BRIM, abs=0.06)


CHAIR = 0.21  # m from its middle to each side of its seat


@pytest.mark.parametrize("degrees", [-20, -45, -70, -90])
@pytest.mark.parametrize("off", [i / 20 for i in range(-5, 6)])
def test_no_corner_of_his_gets_in_between_the_legs_of_a_chair(
    degrees: int, off: float
) -> None:
    """All of him doesn't fit there, so he took it for no way at all, and forgot the
    seat. In one trial the corner of his bumper met that."""
    assert passes(math.radians(degrees), off, False, edge=CHAIR) > 0


def test_there_is_a_seat_though_he_sees_only_two_of_its_legs() -> None:
    d = CHAIR - 0.02
    looks = Looks([(0.5, -d, 0.018), (0.5, d, 0.018)])
    beside = looks.worst.beside(looks.place)
    assert any(abs(ahead - 0.5) < 0.05 and abs(left) < 0.1 for ahead, left in beside)


def test_nobody_has_to_look_between_the_legs_of_a_chair() -> None:
    d = CHAIR - 0.02
    looks = Looks([(1.5 + x, y, 0.018) for x in (-d, d) for y in (-d, d)])
    assert not looks.worst.doubts


def test_his_sides_are_told_what_he_dares_to_go_near() -> None:
    looks = Looks([(-0.5, 0.6, 0.02), (0.5, 0.6, 0.02)])
    looks.worst.dares = True
    looks.turns()
    beside = looks.worst.beside(looks.place)
    assert len(beside) > 10
    assert all(
        -BRIM < left - 0.6 + 0.01 and left - 0.6 < OVER + 0.03 for _, left in beside
    )
    assert all(abs(ahead) < 0.5 + BRIM + 0.01 for ahead, _ in beside)


def may(looks: Looks, speed: float = 0.0, turn: float = 0.0) -> float:
    """What his sides let him do of it, once they've heard of the table."""
    looks.turns()
    p, sides = looks.place, Sides()
    sides.sees(scan(p, looks.things), p, looks.worst.beside(p))
    return sides.room(p, speed, turn)


NEXT_TO_IT: list[Round] = [(0.32, 0.3, 0.02), (0.32, -0.3, 0.02)]


def test_beside_a_table_he_doesnt_swing_a_corner_in_under_its_top() -> None:
    """It stuck out 165 mm past the legs, and his lidar only sees those. He turned on
    the spot, and only stopped because he pushed on it."""
    looks = Looks(NEXT_TO_IT)
    assert may(looks, turn=0.4) < 1 > may(looks, turn=-0.4)
    assert may(looks, speed=-0.1) == 1


def test_unless_he_has_seen_that_no_top_sticks_out() -> None:
    looks = Looks(NEXT_TO_IT)
    looks.x = -0.6
    p = looks.place
    looks.sees(up=OPENS, down=OPENS)
    assert not any(abs(left) < 0.3 for _, left in looks.worst.beside(p))
    looks.x = 0.0
    assert may(looks, turn=0.4) == 1


def test_or_how_far_the_one_that_is_there_sticks_out() -> None:
    looks = Looks(NEXT_TO_IT)
    looks.x = -0.6
    looks.sees(0.92, up=OPENS, down=OPENS)
    looks.x = 0.0
    assert may(looks, turn=0.4) == 1


@pytest.mark.parametrize("off", [0.07, 0.1, 0.3])
def test_he_may_go_straight_along_a_table(off: float) -> None:
    """There's no top where he stands, so its edge is no nearer farther on."""
    side = HALF_WIDTH / 1000 + off
    looks = Looks([(-0.6, side, 0.02), (0.6, side, 0.02)])
    assert may(looks, speed=0.2) == may(looks, speed=-0.1) == 1
    assert may(looks, turn=0.4) == (off == 0.3)


def on_one_leg() -> Looks:
    """He has seen some of its edge, right ahead of him, and turned away."""
    looks = Looks([(1.2, 0, 0.045)])
    top = Column(Spot(500, 0, 400), None)
    for _ in range(SEEN + 1):
        looks.at += 0.2
        for upper in True, False:
            looks.worst.looks(InFront(looks.at, upper, (top,)), looks.place)
    looks.turns()
    return looks


def test_a_top_on_one_leg_goes_on_until_he_has_seen_its_end() -> None:
    """Nothing else says where it ends. He has touched one with a corner, just beside
    what he'd seen of it."""
    looks = on_one_leg()
    left = [y for x, y in looks.worst.beside(looks.place) if abs(x - 0.5) < 0.03]
    assert max(left) == pytest.approx(BRIM, abs=CELL)
    assert min(left) == pytest.approx(-BRIM, abs=CELL)
    assert looks.ahead == pytest.approx(0.5 - BRIM, abs=CELL)


def test_he_sees_its_end_by_looking_past_it() -> None:
    looks = on_one_leg()
    for a, thing in ((0.0, 0.5), (0.3, None), (-0.3, None)):
        c, s = math.cos(a), math.sin(a)
        far = thing or 1.0
        spot = Spot(round(1000 * far * c), round(1000 * far * s), 400)
        open_ = Spot(round(120 * c), round(120 * s), 0), spot
        column = Column(spot if thing else None, open_)
        for _ in range(OPENS):
            looks.at += 0.03
            for upper in True, False:
                looks.worst.looks(InFront(looks.at, upper, (column,)), looks.place)
    beside = looks.worst.beside(looks.place)
    assert not [y for x, y in beside if abs(x - 0.5) < 0.03 and 0.12 < abs(y) < 0.18]


def test_but_not_what_two_legs_hold_up() -> None:
    """How far that sticks out he knows by its legs."""
    looks = Looks(NEXT_TO_IT)
    looks.x = -0.6
    looks.sees(0.92, up=OPENS, down=OPENS)
    assert not looks.worst._goes_on(looks.place)  # pyright: ignore[reportPrivateUsage]


def test_what_he_only_drives_along_stays_doubtful() -> None:
    """It's 2 cm from his side. He hasn't been through it, so nothing says it's open."""
    side = HALF_WIDTH / 1000 + 0.02
    looks = Looks([(-0.5, side, 0.02), (0.5, side, 0.02)])
    looks.turns()
    assert any(abs(ahead) < 0.05 for ahead, _ in looks.worst.beside(looks.place))


def test_a_corner_of_his_doesnt_fit_between_two_of_those_spots() -> None:
    looks = Looks([(-0.5, 0.6, 0.02), (0.5, 0.6, 0.02)])
    beside = looks.worst.beside(looks.place)
    along = sorted(x for x, left in beside if abs(left - 0.6) < 0.02)
    assert max(b - a for a, b in pairwise(along)) <= CELL / 2 + 0.001


def test_nor_are_they_held_by_what_he_has_seen_open() -> None:
    """Even if it's too little of it to say anything about the rest."""
    looks = near(off=0.7)
    middle = tuple(Column(None, (Spot(120, y, 0), Spot(1000, y, 0))) for y in (-40, 40))
    for upper in (True, False):
        for _ in range(OPENS + 1):
            looks.worst.looks(InFront(looks.at, upper, middle), looks.place)
    looks.turns()
    beside = [abs(left) for _, left in looks.worst.beside(looks.place)]
    assert beside and 0.05 < min(beside) < 0.3
