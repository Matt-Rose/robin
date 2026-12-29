"""Where his wheels and gyro say that he is, and what his lidar saw in a whole turn."""

import math

import pytest

from robin.body.shape import LIDAR, TRACK
from robin.body.wire import HIMSELF, NOTHING, Gyro, Slice, Wheels
from robin.interface.way import BEAMS, KEPT, Odometry, Scan, Turns

TURN = 1.0  # rad/s
STEP = 360 / BEAMS


def wheels(at: float, left: float, right: float, boot: int = 1) -> Wheels:
    return Wheels(
        at, "run", "", 0, (), "", (), (0, 0), (left, right), boot, 4000, 13_000
    )


def gyro(at: float, heading: float) -> Gyro:
    yaw = math.degrees(math.remainder(heading, math.tau))
    return Gyro(at, yaw, 0, 0, 0, 0, 1)


def spin(o: Odometry, seconds: float, late: float = 0.0, slip: float = 1.0) -> None:
    """On the spot. The gyro's messages come `late`, after the wheels' own."""
    told = 0
    for i in range(round(seconds * 100) + 1):
        at = i / 100
        while told / 100 <= at - late + 1e-9:
            o.gyro(gyro(told / 100, 3 + TURN * told / 100))
            told += 1
        if i % 5 == 0:
            went = slip * TURN * at * TRACK / 2
            o.wheels(wheels(at, -went, went))


def test_straight_on() -> None:
    o = Odometry()
    for i in range(21):
        o.gyro(gyro(i / 20, 1))
        o.wheels(wheels(i / 20, 10 * i, 10 * i))
    p = o.place(1)
    assert p and (p.x, p.y, p.heading) == pytest.approx((0.2, 0, 0))
    half = o.place(0.525)
    assert half and half.x == pytest.approx(0.105)


@pytest.mark.parametrize("late", [0.0, 0.02, 0.04])
def test_a_turn_that_the_gyro_tells_late_isnt_lost(late: float) -> None:
    """Each time, a little of it comes after the wheels' message. Those added up to 47
    degrees in one walk round a home."""
    o = Odometry()
    spin(o, 20, late)
    assert o.heading == pytest.approx(20 * TURN, abs=late * TURN + 0.001)


def test_the_gyro_says_how_far_he_turned_and_not_slipping_wheels() -> None:
    o = Odometry()
    spin(o, 5, slip=1.2)
    assert o.heading == pytest.approx(5 * TURN, abs=0.001)


def test_without_a_gyro_his_wheels_have_to_do() -> None:
    o = Odometry()
    for i in range(101):
        went = TURN * i / 20 * TRACK / 2
        o.wheels(wheels(i / 20, -went, went))
    assert o.heading == pytest.approx(5 * TURN)


@pytest.mark.parametrize("back", [95, 120])
def test_a_gyro_that_starts_afresh_turns_nothing(back: int) -> None:
    o = Odometry()
    for i in range(201):
        if not 80 < i < back:
            o.gyro(gyro(i / 100, 0 if i < back else 2))
        if i % 5 == 0:
            o.wheels(wheels(i / 100, i, i))
    assert o.heading == pytest.approx(0, abs=1e-6)


def test_a_new_odometer_doesnt_move_him() -> None:
    o = Odometry()
    o.wheels(wheels(0, 5000, 5000))
    o.wheels(wheels(0.05, 5010, 5010))
    p = o.wheels(wheels(0.1, 0, 0, boot=2))
    assert p.x == pytest.approx(0.01)


# ---- a whole turn of the lidar ----


def look(at: float, far: float = 2000) -> list[Slice]:
    """Two turns from then on, 0.1 s each, with everything that far away."""
    found: list[Slice] = []
    for n in range(2 * BEAMS // 40 + 1):
        t, start = at + n * 0.008, 180 - STEP * 40 * n
        mm = [round(far)] * 40
        found.append(
            Slice(t, 0.0002, math.remainder(start, 360), -STEP, tuple(mm)),
        )
    return found


def scans(o: Odometry, *slices: Slice) -> list[Scan]:
    t = Turns(o)
    for s in slices:
        t.add(s)
    return t.ready()


def test_a_whole_turn_while_he_stands() -> None:
    o = Odometry()
    spin(o, 0)
    for i in range(1, 11):
        o.wheels(wheels(i / 20, 0, 0))
    [first, *_] = scans(o, *look(0.1))
    known = [f for f in first.far if f is not None]
    assert len(known) >= BEAMS - 2
    assert known == pytest.approx([2.0] * len(known), abs=1e-3)


def test_what_he_sees_stays_where_it_is_while_he_turns() -> None:
    """A post straight ahead at the start of a turn, seen in the middle of it."""
    o = Odometry()
    spin(o, 1)
    began = 0.5
    seen = began + 0.05  # when the lidar looks straight ahead
    s = [
        Slice(
            began + n * 0.008,
            0.0002,
            math.remainder(180 - STEP * 40 * n, 360),
            -STEP,
            tuple(
                1000 if abs(180 - STEP * (40 * n + i)) < STEP / 2 else NOTHING
                for i in range(40)
            ),
        )
        for n in range(20)
    ]
    [scan, *_] = scans(o, *s)
    [post] = [i for i, f in enumerate(scan.far) if f is not None and f < 5]
    bearing = -math.pi + post * math.tau / BEAMS
    # His lidar is behind his middle, so it swung to one side as well.
    turned = TURN * (scan.at - seen)
    assert turned > 0.04
    r = 1 + LIDAR[0] / 1000  # the post is this far ahead of his axle
    x = r * math.cos(turned) - LIDAR[0] / 1000
    y = -r * math.sin(turned)
    assert bearing == pytest.approx(math.atan2(y, x), abs=1.1 * math.radians(STEP))
    assert scan.far[post] == pytest.approx(math.hypot(x, y), abs=2e-3)


def test_nothing_seen_isnt_the_same_as_himself() -> None:
    o = Odometry()
    for i in range(11):
        o.wheels(wheels(i / 20, 0, 0))
    s = [
        Slice(x.at, x.each, x.start, x.step, (NOTHING,) * 20 + (HIMSELF,) * 20)
        for x in look(0.1)
    ]
    far = scans(o, *s)[0].far
    assert far.count(math.inf) > 200 and far.count(None) > 200
    assert far.count(math.inf) + far.count(None) == BEAMS


def test_a_turn_waits_for_the_wheels_and_a_stale_one_goes() -> None:
    o = Odometry()
    t = Turns(o)
    o.wheels(wheels(0, 0, 0))
    for s in look(0.1):
        t.add(s)
    assert not t.ready()
    o.wheels(wheels(0.5, 0, 0))
    assert t.ready()
    for s in look(0.6):
        t.add(s)
    for i in range(3):
        o.wheels(wheels(3 + i * KEPT, 0, 0))
    assert not t.ready()
    for s in look(6.5):
        t.add(s)
    o.wheels(wheels(7, 0, 0))
    assert [round(x.at, 1) for x in t.ready()] == [6.6, 6.7]
