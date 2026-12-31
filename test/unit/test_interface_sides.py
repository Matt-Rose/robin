"""Has he room beside him and behind? By what the lidar has just seen."""

import math

import pytest
from test_interface_worst import Round, scan

from robin.body.shape import BUMPER, HALF_WIDTH, OUTLINE
from robin.interface.sides import AHEAD, OLD, UNSEEN, Sides
from robin.interface.way import BEAMS, Place, Scan, eye

HERE = Place(10, 1.0, 2.0, 0.6)
TAIL, TAIL_HALF = (x / 1000 for x in OUTLINE[-1])


def beside(ahead: float, left: float, at: Place = HERE) -> Round:
    """A thin thing there, as he stands."""
    c, s = math.cos(at.heading), math.sin(at.heading)
    return at.x + ahead * c - left * s, at.y + ahead * s + left * c, 0.01


def share(
    *things: Round, speed: float = 0.0, turn: float = 0.0, now: Place = HERE
) -> float:
    sides = Sides()
    sides.sees(scan(HERE, things), HERE)
    return sides.room(now, speed, turn)


def test_with_nothing_near_he_may_do_all_of_it() -> None:
    assert share(speed=-0.1) == share(turn=0.7) == 1
    assert share(beside(-1, 0), beside(0, 1), beside(0, -1), turn=0.7) == 1


def test_he_doesnt_back_into_what_is_behind_him() -> None:
    behind = beside(-TAIL - 0.08, 0)
    assert share(behind, speed=-0.25) == 0.25  # slower, and he can still stop
    assert share(behind, speed=0.1) == 1
    assert share(beside(-TAIL - 0.03, 0), speed=-0.25) == 0


@pytest.mark.parametrize("side", [1, -1])
def test_his_tail_swings_the_other_way(side: int) -> None:
    """Turning to his left takes it to his right."""
    by = beside(-TAIL + 0.03, -side * (TAIL_HALF + 0.03))
    assert share(by, turn=side * 0.7) == 0
    assert share(by, turn=-side * 0.7) == 1


@pytest.mark.parametrize("side", [1, -1])
def test_one_end_of_his_bumper_swings_forwards(side: int) -> None:
    by = beside(BUMPER / 1000 + 0.03, side * (HALF_WIDTH / 1000 - 0.01))
    assert share(by, turn=-side * 0.7) < 1
    assert share(by, turn=side * 0.7) == 1


def test_it_counts_from_where_he_is_by_now() -> None:
    behind, back = beside(-TAIL - 0.1, 0), 0.08
    c, s = math.cos(HERE.heading), math.sin(HERE.heading)
    now = Place(10.2, HERE.x - back * c, HERE.y - back * s, HERE.heading)
    assert share(behind, speed=-0.1) == 1
    assert share(behind, speed=-0.1, now=now) == 0


def test_whatever_touches_him_already_he_may_move_away_from() -> None:
    touching = beside(-TAIL + 0.01, 0)
    assert share(touching, speed=0.1) == 1
    assert share(touching, speed=-0.1) == 0


def test_what_the_lidar_doesnt_see_counts_too() -> None:
    """A table's edge, over his tail."""
    sides = Sides()
    sides.sees(scan(HERE, []), HERE, [(-TAIL - 0.02, 0.0)])
    assert sides.room(HERE, -0.1, 0) == 0
    assert sides.room(HERE, 0.1, 0) == 1


def test_he_doesnt_do_again_what_made_him_push_on_something() -> None:
    """None of his senses knows what it was."""
    sides = Sides()
    sides.sees(scan(HERE, []), HERE)
    sides.met(HERE, 0.0, -0.5)
    assert sides.room(HERE, 0, -0.1) == sides.room(HERE, 0.05, -0.4) == 0
    assert sides.room(HERE, 0, 0.5) == sides.room(HERE, 0.1, -0.1) == 1
    sides.met(HERE, -0.1, 0.0)
    assert sides.room(HERE, -0.1, 0) == 0 and sides.room(HERE, 0.1, 0) == 1
    away = Place(HERE.at, HERE.x + 0.2, HERE.y, HERE.heading)
    assert sides.room(away, -0.1, 0) == 1
    assert sides.room(HERE, -0.1, 0) == 1  # and it's forgotten


def test_held_twice_he_doesnt_ask_a_third_time() -> None:
    """In one trial he crept up to a table and was held 12 times, for five minutes."""
    sides = Sides()

    def may(at: float, speed: float, turn: float = 0.0, x: float = HERE.x) -> bool:
        now = Place(at, x, HERE.y, HERE.heading)
        sides.sees(scan(now, []), now)
        return sides.room(now, speed, turn) == 1

    def held(since: float) -> None:
        for i in range(10):
            now = Place(since + i / 20, HERE.x, HERE.y, HERE.heading)
            sides.held(now, 0.05, 0.0)
            assert may(now.at, 0.05)  # as long as that try goes on

    held(20)
    assert may(22, 0.05), "it may have been somebody who has gone"
    held(22)
    assert not may(24, 0.05) and not may(100, 0.2)
    assert may(100, -0.1) and may(100, 0.04, 0.5) and may(100, 0.1, x=HERE.x + 0.2)
    assert not may(101, 0.05), "back in the same place"
    sides.begin()
    assert may(102, 0.05)


def test_an_old_scan_says_nothing() -> None:
    later = Place(HERE.at + OLD + 0.1, HERE.x, HERE.y, HERE.heading)
    assert share(now=later, turn=0.1) == 0


def test_nor_does_what_it_doesnt_know() -> None:
    nothing = Scan(10, (None, math.inf) * (BEAMS // 2))
    sides = Sides()
    sides.sees(nothing, HERE)
    assert sides.room(HERE, -0.1, 0.5) == 1


def test_he_stops_in_time_from_as_fast_as_he_goes() -> None:
    """Asked again 50 times a second, he never gets there."""
    wall = [beside(-TAIL - 0.3, y / 50) for y in range(-15, 16)]
    sides = Sides()
    sides.sees(scan(HERE, wall), HERE)
    c, s = math.cos(HERE.heading), math.sin(HERE.heading)
    gone = 0.0
    for i in range(400):
        now = Place(10 + i / 1000, HERE.x - gone * c, HERE.y - gone * s, HERE.heading)
        gone += 0.02 * 0.25 * sides.room(now, -0.25, 0)
    assert 0.2 < gone < 0.3
    assert 0.25 * AHEAD < 0.15


@pytest.mark.parametrize("speed", [0.05, 0.1, 0.25])
def test_nor_does_a_break_in_the_connection_make_him_touch_anything(
    speed: float,
) -> None:
    """The last that he heard was that he may go on. Then he hears nothing for 0.3 s."""
    wall = [beside(-TAIL - 0.3, y / 50) for y in range(-15, 16)]
    sides, gone = Sides(), 0.0
    sides.sees(scan(HERE, wall), HERE)
    c, s = math.cos(HERE.heading), math.sin(HERE.heading)
    for i in range(400):
        now = Place(10 + i / 1000, HERE.x - gone * c, HERE.y - gone * s, HERE.heading)
        his = speed * sides.room(now, -speed, 0)
        assert gone + his * (0.3 + 0.06 + 0.05) + his**2 / (2 * 1.5) < 0.29
        gone += his * 0.02
    assert gone > 0.2


def test_nor_a_little_nearer_each_time() -> None:
    """He's asked again 20 times a second, and each time only a little would be lost."""
    x, y = -TAIL + 0.03, -TAIL_HALF - 0.035  # beside his tail, which will swing there
    sides, now = Sides(), HERE
    sides.sees(scan(HERE, [beside(x, y)]), HERE)
    for i in range(400):
        turn = 0.05 * 0.04 * sides.room(now, 0, 0.04)
        now = Place(HERE.at + i / 1000, now.x, now.y, now.heading + turn)
    assert 0 < now.heading - HERE.heading < 0.09


def test_he_may_slip_straight_along_what_is_close_beside_him() -> None:
    """It gets no nearer. A rounding error said that it did, so he couldn't leave."""
    refused: list[tuple[int, float]] = []
    for degrees in range(0, 360, 10):
        for back in (-0.06, 0.0, 0.06):
            sides, where = Sides(), Place(0, 0.45, -3.15, math.radians(degrees))
            near = back, HALF_WIDTH / 1000 + 0.0035
            sides.sees(Scan(0, (None,) * 500), where, [near])
            if sides.room(where, -0.08, 0) < 1:
                refused.append((degrees, back))
    assert not refused


def test_he_remembers_what_a_strut_hides() -> None:
    leg = beside(-TAIL + 0.03, -TAIL_HALF - 0.03)
    seen = scan(HERE, [leg])
    away = scan(HERE, [])
    hidden = [None if a != b else b for a, b in zip(seen.far, away.far, strict=True)]
    for far, share in ((hidden, 0), (away.far, 1)):  # and it may have been taken away
        sides = Sides()
        sides.sees(seen, HERE)
        for i in range(1, 4):
            later = Place(HERE.at + i / 10, HERE.x, HERE.y, HERE.heading)
            sides.sees(Scan(later.at, tuple(far)), later)
        after = Place(HERE.at + 0.4, HERE.x, HERE.y, HERE.heading)
        assert sides.room(after, 0, 0.7) == share


def test_but_not_where_he_stands_himself() -> None:
    """Whatever it was, it's gone."""
    sides = Sides()
    now, later = Place(10, 0, 0, 0), Place(10.1, 0.1, 0, 0)
    sides.sees(scan(now, [beside(BUMPER / 1000 + 0.04, 0, now)]), now)
    sides.sees(Scan(later.at, (None,) * BEAMS), later)
    assert sides.room(later, 0.1, 0) == 1


def test_nor_what_was_only_guessed() -> None:
    """How far a table's top sticks out is guessed anew each time, from where he stands.
    The guesses from where he stood before hemmed him in for 30 s."""
    sides = Sides()
    now, later = Place(10, 0, 0, 0), Place(10.1, 0, 0, 0)
    sides.sees(Scan(now.at, (None,) * BEAMS), now, [(BUMPER / 1000 + 0.02, 0.0)])
    assert sides.room(now, 0.1, 0) == 0
    sides.sees(Scan(later.at, (None,) * BEAMS), later)
    assert sides.room(later, 0.1, 0) == 1


def test_close_to_one_thing_he_still_doesnt_get_close_to_another() -> None:
    nose = beside(BUMPER / 1000 + 0.015, 0)
    tail = beside(-TAIL - 0.028, 0)
    assert share(nose, speed=-0.05) == 1
    assert share(nose, tail, speed=-0.05) == 0


def test_a_door_seen_along_it_ends_later_than_its_last_reading() -> None:
    """The lidar's readings of it are some 40 mm apart, and his tail swings in there."""
    x0, y0 = eye(HERE)
    far: list[float | None] = [math.inf] * BEAMS
    end = -0.33  # m: how far behind the lidar it ends, 40 mm to its right
    for i in range(BEAMS):
        a = i * math.tau / BEAMS - math.pi
        if math.sin(a) < 0 and math.cos(a) < 0:
            r = -0.04 / math.sin(a)
            if -2 < r * math.cos(a) < end:
                far[i] = r
    sides = Sides()
    sides.sees(Scan(HERE.at, tuple(far)), HERE)
    seen = max(
        r * math.cos(i * math.tau / BEAMS - math.pi)
        for i, r in enumerate(far)
        if r is not None and math.isfinite(r)
    )
    assert seen < end - 0.01  # nobody saw its end
    c, s = math.cos(HERE.heading), math.sin(HERE.heading)
    reach = max((x - x0) * c + (y - y0) * s for x, y, _ in sides.seen)
    assert end <= reach <= seen + UNSEEN + 0.001
