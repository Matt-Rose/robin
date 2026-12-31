"""Where his wheels and gyro say that he is, and what his lidar saw in a whole turn."""

import math

import pytest

from robin.body.shape import LIDAR, TRACK
from robin.body.wire import HIMSELF, NOTHING, Gyro, Slice, Wheels
from robin.interface.way import (
    BEAMS,
    KEPT,
    Odometry,
    OnTheMap,
    Place,
    Plan,
    Scan,
    Turns,
    eye,
)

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


# ---- on a map ----


def test_where_he_is_on_the_map_goes_on_between_two_answers() -> None:
    """He drives 1 m a second along his own x, which is the map's y."""
    o = Odometry()
    m = OnTheMap(o)
    for i in range(21):
        o.wheels(wheels(i / 20, 50 * i, 50 * i))
    assert m.place(1) is None  # nobody has said yet
    # The answer is about half a second ago.
    m.told(Place(0.5, 3, 4, math.pi / 2))
    p = m.place(1)
    assert p and (p.x, p.y, p.heading) == pytest.approx((3, 4.5, math.pi / 2))


def test_an_answer_about_long_ago_changes_nothing() -> None:
    o = Odometry()
    m = OnTheMap(o)
    for i in range(round(3 * KEPT * 20)):
        o.wheels(wheels(i / 20, 0, 0))
    m.told(Place(0.1, 3, 4, 0))
    assert m.place(o.newest) is None


def room() -> Plan:
    """4 m by 3, with nothing in it. He may be anywhere."""
    x = [i / 40 for i in range(161)]
    y = [i / 40 for i in range(121)]
    return Plan(
        [(a, b) for a in x for b in (0, 3)] + [(a, b) for a in (0, 4) for b in y]
    )


def seen_from(place: Place) -> Scan:
    """What his lidar sees in that room."""
    x, y = eye(place)
    far: list[float | None] = []
    for i in range(BEAMS):
        a = place.heading - math.pi + i * math.tau / BEAMS
        c, s = math.cos(a), math.sin(a)
        far.append(
            min(
                ((4 if c > 0 else 0) - x) / c if abs(c) > 1e-9 else math.inf,
                ((3 if s > 0 else 0) - y) / s if abs(s) > 1e-9 else math.inf,
            )
        )
    return Scan(place.at, tuple(far))


def test_he_can_tell_that_hes_lost() -> None:
    really = Place(0, 1.2, 1, 0.4)
    scan = seen_from(really)
    assert room().fits(scan, really) > 0.99
    assert room().knows(scan, really)
    assert not room().knows(scan, Place(0, 1.6, 1.3, 0.4))
    assert not room().knows(scan, Place(0, 1.2, 1, 0.8))


def test_somebody_beside_him_doesnt_make_him_lost() -> None:
    """They cover 30 degrees of what he sees."""
    really = Place(0, 1.2, 1, 0.4)
    far = list(seen_from(really).far)
    far[100 : 100 + BEAMS // 12] = [0.5] * (BEAMS // 12)
    assert room().knows(Scan(0, tuple(far)), really)


def beside_a_bed(share: float) -> tuple[Place, Scan]:
    """It has moved since the map was made, and covers so much of what he sees."""
    really = Place(0, 1.2, 1, 0.4)
    far = list(seen_from(really).far)
    n = round(share * BEAMS)
    far[100 : 100 + n] = [0.5] * n
    return really, Scan(0, tuple(far))


def test_less_has_to_fit_where_his_wheels_have_him_too() -> None:
    really, scan = beside_a_bed(0.4)
    assert not room().knows(scan, really)
    assert room().knows(scan, really, Place(0, 1.3, 1.1, 0.5))
    assert not room().knows(scan, really, Place(0, 1.6, 1, 0.4))
    assert not room().knows(scan, really, Place(0, 1.2, 1, 0.7))
    turned = really.heading + math.tau  # a heading goes on counting
    assert room().knows(scan, really, Place(0, 1.2, 1, turned))


def test_but_half_of_it_has_to() -> None:
    really, scan = beside_a_bed(0.6)
    assert not room().knows(scan, really, really)


def test_and_nobody_sees_through_a_wall() -> None:
    """A wall that's nearer than it should be may be a bed. One that's farther off
    says that he's somewhere else."""
    really = Place(0, 1.2, 1, 0.4)
    far = [
        r and r + 0.4 * (i < BEAMS // 6) for i, r in enumerate(seen_from(really).far)
    ]
    scan = Scan(0, tuple(far))
    assert room().fits(scan, really) > 0.8
    assert not room().knows(scan, really, really)


def test_beside_a_bed_he_finds_himself_by_his_wheels() -> None:
    really, scan = beside_a_bed(0.4)
    own = Place(0, 1.3, 0.9, 0.5)
    assert room().near(scan, own) is None
    found = room().near(scan, own, own)
    assert found and math.hypot(found.x - really.x, found.y - really.y) < 0.05


def test_what_he_doesnt_see_says_nothing() -> None:
    really = Place(0, 1.2, 1, 0.4)
    far = list(seen_from(really).far)
    far[:200] = [None] * 100 + [math.inf] * 100
    assert room().fits(Scan(0, tuple(far)), really) > 0.99
    assert not room().knows(Scan(0, (None,) * BEAMS), really)
    assert not room().knows(None, really) and not room().knows(seen_from(really), None)


def corner() -> tuple[Plan, Place, Scan]:
    """A box makes one end of the room unlike the other."""
    box = [(3.2, y / 40) for y in range(40)] + [(3.2 + x / 40, 1) for x in range(33)]
    x = [i / 40 for i in range(161)]
    y = [i / 40 for i in range(121)]
    walls = [(a, b) for a in x for b in (0, 3)] + [(a, b) for a in (0, 4) for b in y]
    really = Place(0, 1.2, 1, 0.4)
    far = list(seen_from(really).far)
    ex, ey = eye(really)
    for i in range(BEAMS):
        a = really.heading - math.pi + i * math.tau / BEAMS
        c, s = math.cos(a), math.sin(a)
        if c > 0 and 0 <= ey + (3.2 - ex) / c * s <= 1:
            far[i] = (3.2 - ex) / c
        elif s < 0 and ex + (1 - ey) / s * c >= 3.2:
            far[i] = (1 - ey) / s
    return Plan(walls + box), really, Scan(0, tuple(far))


@pytest.mark.parametrize("x, y, turned", [(0.4, 0, 0), (-0.3, 0.4, -0.2), (0, 0, 0.3)])
def test_he_finds_himself_nearby(x: float, y: float, turned: float) -> None:
    plan, really, scan = corner()
    thinks = Place(-5, really.x + x, really.y + y, really.heading + turned)
    assert not plan.knows(scan, thinks)
    found = plan.near(scan, thinks)
    assert found and found.at == scan.at
    assert math.hypot(found.x - really.x, found.y - really.y) < 0.04
    assert found.heading == pytest.approx(really.heading, abs=0.03)


@pytest.mark.parametrize(
    "x, y, turned", [(0.08, 0, 0), (-0.05, 0.08, -0.06), (0, 0, 0.05)]
)
def test_what_he_sees_says_more_exactly_where_he_is(
    x: float, y: float, turned: float
) -> None:
    """To about 1 cm, though somebody stands beside him."""
    plan, really, scan = corner()
    far = list(scan.far)
    far[100 : 100 + BEAMS // 12] = [0.5] * (BEAMS // 12)
    thinks = Place(5, really.x + x, really.y + y, really.heading + turned)
    found = plan.closer(Scan(0, tuple(far)), thinks)
    assert found.at == 5
    assert math.hypot(found.x - really.x, found.y - really.y) < 0.015
    assert found.heading == pytest.approx(really.heading, abs=0.01)


def test_along_a_bare_wall_he_stays_where_he_thought_he_was() -> None:
    """It looks the same from everywhere along it."""
    plan = Plan([(i / 40, 0) for i in range(-400, 401)])
    thinks = Place(0, 0.3, 1.05, math.pi / 2)
    x0, y0 = eye(Place(0, 0.3, 1.0, math.pi / 2))
    far: list[float | None] = [None] * BEAMS
    for i in range(BEAMS):
        s = math.sin(thinks.heading - math.pi + i * math.tau / BEAMS)
        far[i] = -y0 / s if s < -0.2 else math.inf
    found = plan.closer(Scan(0, tuple(far)), thinks)
    assert found.x == pytest.approx(0.3, abs=0.011) and x0
    assert found.y == pytest.approx(1.0, abs=0.011)


def test_he_sees_nothing_or_has_no_map() -> None:
    _, really, scan = corner()
    assert Plan([]).closer(scan, really).x == pytest.approx(really.x, abs=0.03)
    assert corner()[0].closer(Scan(0, (None,) * BEAMS), really) == really


def test_farther_off_he_says_that_he_doesnt_know() -> None:
    plan, really, scan = corner()
    assert plan.near(scan, Place(0, really.x + 1.2, really.y, really.heading)) is None
    assert plan.near(scan, Place(0, really.x, really.y, really.heading + 1)) is None
    assert plan.near(Scan(0, (None,) * BEAMS), really) is None
    assert Plan([]).near(scan, really) is None


def test_a_tables_leg_isnt_large_and_a_wall_is() -> None:
    plan = Plan([(1, 1), (1.03, 1.03), *((2, i / 33) for i in range(20))])
    assert plan.drawn(1, 1) and not plan.solid(1, 1)
    assert plan.drawn(2, 0) and plan.solid(2.05, 0.3)
    assert not plan.drawn(1.5, 1.5) and not plan.solid(1.5, 1.5)
    assert not plan.drawn(99, -99)
