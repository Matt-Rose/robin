"""Where on the floor is something that he saw in a still, and where does he stop?"""

import math
import random
from dataclasses import replace

import numpy as np
import pytest
from interface_legs import LENS, SENT, aimed

from robin.between import Why
from robin.body.wire import Eye
from robin.interface.spot import (
    BY_FLOOR,
    CLEAR,
    MOST,
    SHORT,
    Point,
    Points,
    Taken,
    Thing,
    Way,
    how_far,
    points,
    short_of,
    stands,
    towards,
)
from robin.interface.way import BEAMS, Place, Scan, eye
from robin.interface.where import Held

NOTHING: Points = np.zeros((0, 2))
HERE = Place(0, 0, 0, 0)


def taken(head: float = 0, stood: Place = HERE) -> Taken:
    return Taken(Eye.RIGHT, LENS, SENT, Held((-10, 0, head), 0, True, False), stood)


def way(far: float, out: float = 0, floor: bool = True) -> Way:
    """To something straight ahead, pointed at so many degrees too high."""
    x, y = aimed(far, 0)
    found = towards(taken(), (x, y), floor)
    return replace(found, down=found.down - math.radians(out))


def leg(far: float, left: float = 0) -> Points:
    """Something that the lidar sees, as far from the eye as that."""
    w = way(3)
    return np.array([[w.x + far, w.y + left]])


@pytest.mark.parametrize("x, y", [(1, 0), (2.5, 0.8), (-1.5, 2), (4, -3)])
@pytest.mark.parametrize("stood", [HERE, Place(0, 3, -2, 2.5)])
def test_a_point_in_a_picture_is_a_place_on_the_floor(
    x: float, y: float, stood: Place
) -> None:
    """With his head turned that way, wherever he stands."""
    head = math.degrees(math.atan2(y, x)) + 7
    w = towards(taken(head, stood), aimed(x, y, head), True)
    c, s = math.cos(stood.heading), math.sin(stood.heading)
    there = stood.x + x * c - y * s, stood.y + x * s + y * c
    far = w.height / math.tan(w.down)
    assert stands(w, Thing(far, True)) == pytest.approx(there, abs=1e-6)
    assert w.height == pytest.approx(0.376, abs=1e-3)  # with his head 10 degrees down


def test_what_his_lidar_saw_is_in_the_same_reckoning() -> None:
    stood = Place(0, 1, 2, 0.7)
    far: list[float | None] = [None, math.inf] * (BEAMS // 2)
    far[BEAMS // 2] = 1.5  # straight ahead
    [[x, y]] = points(Scan(0, tuple(far)), stood)
    x0, y0 = eye(stood)
    assert (x, y) == pytest.approx(
        (x0 + 1.5 * math.cos(0.7), y0 + 1.5 * math.sin(0.7)), abs=0.01
    )


# ---- how far ----


def test_close_by_the_floor_is_enough() -> None:
    near = how_far(way(1.5), NOTHING)
    assert near and near.sure and near.far == pytest.approx(1.5, abs=0.1)


def test_farther_off_the_lidar_has_to_see_it() -> None:
    w = way(3)
    seen = how_far(w, leg(3.3))
    assert seen and seen.sure and seen.far == pytest.approx(3.3, abs=0.01)
    unseen = how_far(w, NOTHING)
    assert unseen and not unseen.sure and 2 < unseen.far < 2.6


@pytest.mark.parametrize("far", [1.2, 7])
def test_what_the_floor_doesnt_allow_is_something_else(far: float) -> None:
    """A chair on the way there, or the wall of the next room."""
    found = how_far(way(3), leg(far))
    assert found and not found.sure


def test_a_wall_behind_something_low_isnt_the_thing() -> None:
    """He'd drive onto the cat."""
    found = how_far(way(3), leg(4))
    assert found and not found.sure and found.far < 3


def test_of_two_things_that_way_its_the_nearer() -> None:
    seen = np.concatenate([leg(3.4), leg(2.9, 0.1)])
    found = how_far(way(3), seen)
    assert found and found.far == pytest.approx(2.9, abs=0.01)


def test_what_is_beside_it_doesnt_count() -> None:
    found = how_far(way(3), leg(3, 0.5))
    assert found and not found.sure


def test_the_wall_of_a_hall_isnt_who_stands_at_its_end() -> None:
    """It runs along beside them, and it's nearer."""
    wall = np.concatenate([leg(far / 10, -0.1) for far in range(10, 38)])
    seen = np.concatenate([wall, leg(3.7, 0.04), leg(3.7, 0.14)])
    asked: list[int] = []

    def new(some: Points) -> Points:
        asked.append(len(some))
        return some[some[:, 1] > way(3).y]

    found = how_far(way(3.7), seen, new)
    assert found and found.sure and found.far == pytest.approx(3.7, abs=0.01)
    assert asked == [pytest.approx(10, abs=3)]  # it takes time, so not of all of them


def test_if_all_of_it_is_on_the_map_its_the_nearer() -> None:
    """He may be asked to go to the sofa."""
    found = how_far(way(3), leg(2.9), lambda some: some[:0])
    assert found and found.sure and found.far == pytest.approx(2.9, abs=0.01)


def test_if_he_cant_see_where_it_stands_the_floor_says_little() -> None:
    found = how_far(way(1.8, floor=False), NOTHING)
    assert found and not found.sure and found.far < 1.4


def test_what_is_up_on_the_wall_is_nowhere_on_the_floor() -> None:
    assert how_far(way(3, out=30), leg(3)) is None


def test_near_the_horizon_he_goes_only_a_little_at_once() -> None:
    found = how_far(way(3, out=8), NOTHING)
    assert found and not found.sure and found.far == MOST


# ---- where he stops ----


def free(_: Point) -> Why | None:
    return None


def test_he_stops_a_metre_short() -> None:
    w, thing = way(3), Thing(3, True)
    goal = short_of(w, thing, leg(3), free)
    assert goal == pytest.approx((w.x + 2, w.y), abs=0.02)


def test_if_he_cant_tell_he_goes_as_far_as_is_surely_right() -> None:
    w = way(3)
    found = how_far(w, NOTHING)
    assert found
    goal = short_of(w, found, NOTHING, free)
    assert not isinstance(goal, Why) and goal[0] < w.x + 3 - SHORT - 0.4


def test_somewhere_else_round_it_if_something_stands_there() -> None:
    w, thing = way(3), Thing(3, True)
    chair = np.array([[w.x + 2, w.y]])
    goal = short_of(w, thing, chair, free)
    assert not isinstance(goal, Why)
    assert math.dist(goal, stands(w, thing)) == pytest.approx(SHORT)
    assert math.dist(goal, (w.x + 2, w.y)) >= CLEAR


@pytest.mark.parametrize("sure", [True, False])
@pytest.mark.parametrize("why", [Why.MARKED, Why.OFF_MAP])
def test_never_where_he_may_not(why: Why, sure: bool) -> None:
    assert short_of(way(3), Thing(3, sure), NOTHING, lambda _: why) is why


def test_what_isnt_sure_and_all_but_here_isnt_worth_going_to() -> None:
    assert short_of(way(1.2), Thing(1.2, False), NOTHING, free) is Why.UNPLACED


def test_he_hardly_ever_stops_right_at_somebody() -> None:
    """As far out as the real Claudes were, and his lidar sees two legs or only one,
    and the wall behind them. The safety controller is for the rest."""
    r, near, gone = random.Random(4), 0, 0
    for _ in range(2000):
        far = r.uniform(1.3, 5)
        out = r.gauss(0, 2.0 if r.random() < 0.05 else 0.73)
        legs = [leg(far, side) for side in (-0.09, 0.09)][r.random() < 0.1 :]
        w = way(far, out)
        seen = np.concatenate([*legs, leg(far + r.uniform(0.3, 2))])
        thing = how_far(w, seen)
        assert thing
        goal = short_of(w, thing, seen, free)
        if not isinstance(goal, Why):
            gone += 1
            near += math.dist(goal, (w.x + far, w.y)) < 0.6
    assert gone > 1900 and near < 0.01 * gone


def test_by_the_floor_alone_it_is_near_enough_out_to_there() -> None:
    """Half a metre, if the point is 2 degrees too high or too low."""
    for out in -2, 2:
        found = how_far(way(BY_FLOOR - 0.3, out), NOTHING)
        assert found and abs(found.far - BY_FLOOR + 0.3) < 0.5
