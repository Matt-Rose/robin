"""What's in front of him, told to the Pi for finding the way (work order 73). It's
compared with what the pretend room really has there."""

import math
import random

import pytest
from room import Leg, Piece, Room, Step, Wall, box
from safety_sim import Robot, cfg

from robin.safety_link import (
    VERSION,
    Ahead,
    Column,
    Limit,
    Part,
    Picture,
    State,
    decode,
    encode,
)

UP, DOWN = Part.DEPTH_UP, Part.DEPTH_DOWN
FRONT, HIGH, LOW = cfg("bumper_front"), cfg("obstacle_high"), cfg("obstacle_low")
WITHIN = cfg("tell_within")
MIDDLE = {UP: (145, HIGH), DOWN: (LOW, 139)}  # the heights that each looks at


def asking(room: Room | None = None, **knobs: float) -> Robot:
    r = Robot(**knobs)
    r.room = room
    r.pi.tell_ahead = True
    return r


def told(r: Robot, ms: int = 500) -> dict[Part, tuple[Column, ...]]:
    r.pi.ahead.clear()
    r.run(ms)
    return {part: a.columns for part, a in r.pi.ahead.items()}


def is_open(column: Column, ahead: float) -> bool:
    return bool(column.open and column.open[0].ahead <= ahead <= column.open[1].ahead)


def furniture(rng: random.Random) -> list[Piece]:
    """Thick enough that no zone within a metre can miss it."""
    x, y = rng.uniform(300, 1500), rng.uniform(-500, 500)
    if rng.random() < 0.4:
        return [Leg(x, y, rng.uniform(30, 80), 0, rng.uniform(160, 700))]
    bottom = rng.choice([0, 0, rng.uniform(60, 600)])
    wide, deep = rng.uniform(150, 900), rng.uniform(150, 900)
    if abs(y) < deep / 2 + 240 and x - wide / 2 < 120:
        x += wide / 2  # not on top of him
    return box(x, y, wide, deep, bottom, bottom + rng.uniform(120, 500))


@pytest.mark.parametrize("seed", range(40))
def test_things_are_where_the_room_has_them_and_open_is_open(seed: int) -> None:
    rng = random.Random(seed)
    room = Room(**{f"it{i}": furniture(rng) for i in range(rng.randint(1, 4))})
    found = told(asking(room))
    assert set(found) == {UP, DOWN}
    pieces = [p for p in room if not isinstance(p, Step)]
    for part, columns in found.items():
        low, high = MIDDLE[part]
        there = [p for p in pieces if p.bottom < high and p.top > low]
        assert len(columns) == 8
        for c in columns:
            if t := c.thing:
                solid = [p for p in pieces if p.bottom - 2 <= t.up <= p.top + 2]
                # It gives the nearest of what's in a zone, as if in the zone's middle.
                assert min(p.off(t.ahead, t.left) for p in solid) < 0.06 * t.ahead + 5
                assert LOW <= t.up <= HIGH
            if c.open:
                a, b = c.open
                assert FRONT < a.ahead < b.ahead <= WITHIN
                assert not c.thing or b.ahead <= c.thing.ahead
                for i in range(20):  # up to just short of what it met
                    share = i / 20
                    x = a.ahead + share * (b.ahead - a.ahead)
                    y = a.left + share * (b.left - a.left)
                    assert all(p.off(x, y) > 0 for p in there), (part, x, y)


def test_with_nothing_there_it_says_so() -> None:
    found = told(asking())
    for part, nearest in ((UP, 380), (DOWN, 121)):
        for c in found[part]:
            assert c.thing is None and c.open
            assert c.open[0].ahead == pytest.approx(nearest, abs=2)
            assert c.open[1].ahead == WITHIN
        ends = [c.open[1].left for c in found[part] if c.open]
        assert ends == sorted(ends, reverse=True) and ends[0] > 300 > -300 > ends[-1]


@pytest.mark.parametrize("bottom", [200, 330, 400, 450])
def test_driving_at_a_table_he_tells_its_edge_before_he_stops_for_it(
    bottom: int,
) -> None:
    room = Room(
        top=box(1500, 0, 800, 1200, bottom, bottom + 30),
        legs=[Leg(1140, y, 20, 0, bottom) for y in (-560, 560)],
    )
    r = asking(room).start()
    r.drive(1000)
    first: float | None = None
    while r.speed > 1 or r.x < 100:
        r.run(20)
        a = r.pi.ahead[UP]
        middle = a.columns[3].thing
        if middle and middle.ahead + r.x > 1800:
            continue  # the far edge: it's only 30 mm thick, so it can hide at first
        if middle and first is None and Limit.OBSTACLE not in r.status.limits:
            first = 1100 - FRONT - r.x
            assert abs(middle.up - (bottom + 15)) < 50
            assert middle.ahead + r.x == pytest.approx(1100, abs=25)
            assert not is_open(a.columns[3], 1130 - r.x)
    assert first and first > 200 and not r.touched
    assert FRONT + r.x < 1100


def test_what_he_surely_fits_under_is_open_and_nothing_else() -> None:
    def middle(bottom: float) -> Column:
        room = Room(top=box(900, 0, 600, 1200, bottom, bottom + 100))
        return told(asking(room))[UP][3]

    assert is_open(middle(HIGH + 80), 900)
    for bottom in range(150, int(HIGH) + 10, 10):
        assert not is_open(middle(bottom), 650), bottom
    assert middle(HIGH - 80).thing and not middle(HIGH + 5).thing


def test_it_says_the_same_as_what_stops_him() -> None:
    for seed in range(20):
        rng = random.Random(seed)
        r = asking(Room(it=[Leg(rng.uniform(200, 900), rng.uniform(-60, 60), 40)]))
        found = told(r)
        nearest = min(c.thing.ahead for cs in found.values() for c in cs if c.thing)
        assert nearest - FRONT == pytest.approx(r.status.clearance_mm, abs=1)


def test_of_two_things_in_a_column_it_tells_the_nearer() -> None:
    high, low = Wall(500, -900, 500, 900, 300, 470), Wall(900, -900, 900, 900, 0, 250)
    for c in told(asking(Room(it=[high, low])))[UP]:
        assert c.thing and abs(c.thing.ahead - 500) < 2 and c.thing.up > 290


@pytest.mark.parametrize("bottom", [200, 330, 400, 440])
def test_what_has_passed_out_of_view_isnt_open(bottom: int) -> None:
    """He stands close to a thin table top, and looks out under it and over it."""
    room = Room(top=box(1800, 0, 600, 1100, bottom, bottom + 30))
    r = asking(room).start()
    r.drive(200)
    r.run(12_000)
    edge = 1500 - r.x
    assert r.speed < 1 and FRONT < edge < FRONT + 60
    for a in r.pi.ahead.values():
        assert not any(is_open(c, edge + 20) for c in a.columns[2:6])
    room.take("top")
    r.drive(-100)  # he has to back away to see that it has gone
    r.run(4000)
    # At the edges of his view he can't be sure, so there he goes on remembering it.
    for a in r.pi.ahead.values():
        assert all(is_open(c, 600) for c in a.columns[2:6])


def test_it_isnt_open_where_an_echo_cant_be_trusted() -> None:
    clear = told(asking())
    shiny = told(asking(post_on=1, post_x=600, post_w=60, post_fades=900))
    for part in (UP, DOWN):
        assert is_open(clear[part][3], 500) and is_open(clear[part][0], 500)
        assert shiny[part][3] == Column(None, None)
        assert is_open(shiny[part][0], 500)


def test_it_isnt_open_over_a_floor_that_it_cant_see() -> None:
    found = told(asking(dark_from=300))
    assert all(c == Column(None, None) for c in found[DOWN])
    assert all(is_open(c, 500) for c in found[UP]), "which never looks at the floor"


@pytest.mark.parametrize("drop", [100, 180, 400, 3000])
@pytest.mark.parametrize("edge", [250, 400, 600, 800])
def test_it_isnt_open_over_a_step_down(edge: int, drop: int) -> None:
    """Whether the lower floor sends an echo back or is too far down."""
    step = Step(edge, -2000, edge, 2000, drop)
    for c in told(asking(Room(step=[step])))[DOWN]:
        assert not c.open or c.open[1].ahead <= edge
        assert c.open or drop == 3000, "it's open as far as it saw the floor"


def test_a_rug_or_a_rough_reading_doesnt_shut_the_floor() -> None:
    rug = asking(rug_on=1, rug_x0=300, rug_x1=900, rug_h=10)
    assert all(is_open(c, WITHIN) for c in told(rug)[DOWN])
    rough = asking(depth_noise=20)
    for _ in range(30):
        assert all(is_open(c, WITHIN) for cs in told(rough, 70).values() for c in cs)


def test_a_thing_close_to_the_sensor_isnt_lost() -> None:
    r = asking(hand_on=UP, hand_mm=27)  # level with his axle: 0 ahead
    assert all(c.thing and c.open is None for c in told(r)[UP][:3])


@pytest.mark.parametrize("how", range(1, 8))
def test_however_the_sensors_are_mounted(how: int) -> None:
    room = Room(it=[Leg(600, 120, 40)], top=[Wall(800, -900, 800, 0, 300, 420)])
    turned = {f"{k}_{s}": how for k in ("mount", "cfg_turn") for s in ("up", "down")}
    assert told(asking(room, **turned)) == told(asking(room))


def test_asking_changes_nothing_about_how_he_drives() -> None:
    def drive(ask: bool, seed: int) -> list[tuple[object, ...]]:
        rng = random.Random(seed)
        r = Robot(seed=seed, depth_noise=5)
        r.room = Room(it=furniture(rng), wall=[Wall(1900, -2000, 1900, 2000)])
        r.pi.tell_ahead = ask
        r.start()
        seen: list[tuple[object, ...]] = []
        for _ in range(12):
            r.drive(rng.uniform(-100, 300), rng.uniform(-100, 300))
            for _ in range(40):
                r.run(20)
                seen.append((r.status, r.x, r.y, r.heading, r.wheels, r.causes))
        assert bool(r.pi.ahead) == ask
        return seen

    for seed in range(6):
        assert drive(True, seed) == drive(False, seed)


def test_each_new_picture_is_told_once_and_soon_whatever_hes_doing() -> None:
    r = asking(depth_period=67)
    r.pi_alive = False
    states: set[State | None] = set()
    numbers: dict[Part, list[int]] = {UP: [], DOWN: []}
    began = 1000
    for ms in range(0, 9000, 5):
        r.set("bump_left", 6000 < ms < 6500)
        if ms % 20 == 0:
            speed = 100 if ms > 4000 else 0
            r.feed(r.pi.command(speed, speed, enable=ms > 2000))
        r.step(5)
        for packet in r.read().split(b"\0")[:-1]:
            if (a := Ahead.parse(decode(packet) or b"\0")) and ms > began:
                states.add(r.state)
                numbers[a.part].append(a.number)
                late = r.t - a.uptime_ms
                assert 5 <= late <= 30, "not in the moment that it came, which is full"
            r.pi.feed(packet + b"\0")
    assert states == {State.PARKED, State.ARMING, State.RUN, State.STOPPED}
    for seen in numbers.values():
        steps = {(b - a) % 256 for a, b in zip(seen, seen[1:], strict=False)}
        assert steps == {1} and len(seen) == pytest.approx(8000 / 67, abs=2)


def test_it_was_so_at_the_time_that_it_gives() -> None:
    r = asking(Room(wall=[Wall(2500, -900, 2500, 900)])).start()
    r.drive(1000)
    r.run(1000)
    where: dict[int, float] = {}
    for _ in range(300):
        r.run(5, step=5)
        where[int(r.t)] = r.x
        a = r.pi.ahead[DOWN]
        if a.uptime_ms in where and (it := a.columns[4].thing):
            then = where[a.uptime_ms - 20] if a.uptime_ms - 20 in where else None
            if then is not None:  # the simulator's sensor takes 20 ms
                assert it.ahead + then == pytest.approx(2500, abs=4)


def test_nothing_is_told_unless_the_pi_asks() -> None:
    r = Robot().start()
    r.drive(200)
    r.run(1000)
    assert r.pi.ahead == {}


def test_it_stops_when_the_pi_goes_quiet() -> None:
    r = asking()
    r.run(400)
    r.pi_alive = False
    r.run(int(cfg("link_timeout")) + 200)
    last = dict(r.pi.ahead)
    r.run(1000)
    assert last and r.pi.ahead == last


@pytest.mark.parametrize("dead", [UP, DOWN])
def test_a_dead_sensor_says_nothing_and_the_other_goes_on(dead: Part) -> None:
    r = Robot()
    r.run(400)
    r.set("dead_depth", dead - UP)
    r.run(1000)  # its last picture was never told, and is old by now
    r.pi.tell_ahead = True
    r.run(500)
    assert list(r.pi.ahead) == [UP if dead is DOWN else DOWN]


def test_the_pictures_and_the_status_keep_coming_meanwhile() -> None:
    r = asking(depth_noise=20)
    r.show_depth = True
    r.run(1000)
    before = r.status.seq
    numbers: dict[Part, set[int]] = {UP: set(), DOWN: set()}
    for _ in range(50):
        r.run(20)
        for part in numbers:
            picture: Picture = r.pi.depth[part]
            assert picture.given == picture.used
            numbers[part].add(picture.number)
    assert r.status.seq - before == 50
    assert all(len(seen) >= 5 for seen in numbers.values())


def test_what_it_doesnt_know_is_ignored() -> None:
    r = asking()
    r.pi_alive = False
    r.run(300)
    r.feed(r.pi.command(enable=False))
    r.step(200)
    packets = [decode(p) or b"\0" for p in r.read().split(b"\0") if p]
    good = [p for p in packets if p[0] == 4][-1]
    for bad in (good[:-1], good + b"\0", bytes([4, VERSION + 1]) + good[2:]):
        r.pi.feed(encode(bad))
        assert r.pi.ahead == {}
    r.pi.feed(encode(good))
    assert len(r.pi.ahead) == 1 and not math.isnan(r.t)
