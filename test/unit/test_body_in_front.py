"""What his depth sensors see in front of him, all the way to the Mac, while he drives
in a made-up room. The lidar looks at 186 mm above the floor only, so it knows nothing
about the top of a low table."""

import math
from collections.abc import Iterator
from dataclasses import replace

import pytest
from body_sim import World
from mac_sim import Net
from room import Leg, Room, box
from room_sim import HEIGHT
from safety_sim import Robot

from robin.body.drive import Driver
from robin.body.reins import PicoClock, Reins, tell
from robin.body.wire import (
    Allow,
    Arm,
    Around,
    Eye,
    Eyes,
    Health,
    InFront,
    Permit,
    Sleep,
    Slice,
    Sound,
    Wheels,
)
from robin.head_link import Sign
from robin.interface.worst import BLIND, CELL, FACING, NEAR, within
from robin.safety_link import Ahead, Part

EDGE, UNDER = 1500.0, 350.0  # mm: how far off the table is, and how much is under it


def low_table() -> Room:
    """It's 1 m between its legs, so to the lidar the way under it is open. It has a
    drawer: a thin top can be missed by one look, and here none should be."""
    legs = [Leg(EDGE + 30, y, 20, 0, UNDER) for y in (-500, 500)]
    return Room(top=box(EDGE + 300, 0, 600, 1100, UNDER, UNDER + 160), legs=legs)


def ready(room: Room | None = None) -> World:
    w = World(pico=Robot(battery_mv=13_200), sensing=True)
    if room:
        assert w.pico
        w.lidar.room = w.pico.room = room
    w.wake()
    w.mac.say(Allow(True))
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(1500)
    return w


def looking() -> World:
    w = ready()
    w.mac.say(Arm(w.mac.seen))
    w.run(1000)
    assert w.got(InFront)
    return w


def edges(w: World) -> Iterator[tuple[InFront, int, int]]:
    """Each time that the table was seen: how far ahead, and how high."""
    for m in w.got(InFront):
        for c in m.columns[2:6]:
            if c.thing:
                yield m, c.thing.ahead, c.thing.up


def test_the_mac_hears_of_a_low_tables_edge_before_he_has_stopped_for_it() -> None:
    w = ready(low_table())
    assert not [p for p in low_table().at(HEIGHT) if abs(getattr(p, "y", 0)) < 400]
    w.mac.going = 200, 0
    were: list[tuple[float, float]] = []  # when, and where he really was
    assert w.pico
    while w.pico.speed > 50 or w.ms < 4000:
        w.run(10)
        were.append((w.clock(), w.pico.x))
    stopped = w.clock()
    w.run(200)
    seen = [x for x in edges(w) if x[0].at < stopped - 1]
    assert len(seen) > 20
    assert all(UNDER <= up <= UNDER + 160 for _, _, up in seen)
    # On the Pi's clock, so the Mac can tell where he was, and draw it in its place.
    for m, ahead, _ in seen:
        x = min(were, key=lambda t: abs(t[0] - m.at))[1]
        assert abs(x + ahead - EDGE) < 60
    assert not w.wrong


def test_a_place_is_open_only_where_both_say_so() -> None:
    """The one that looks down sees nothing under the table, and says so."""
    w = ready(low_table())
    w.mac.going = 200, 0
    assert w.pico
    while w.pico.x < 650:
        w.run(10)
    w.run(100)
    last = {m.upper: m for m in w.got(InFront)}
    assert w.pico.x + 1000 > EDGE + 100, "it's near enough by now"
    for upper, m in last.items():
        far = [w.pico.x + c.open[1].ahead for c in m.columns[2:6] if c.open]
        assert max(far) < EDGE + 60 if upper else min(far) > EDGE + 100


def test_each_picture_is_passed_on_once_and_neither_is_left_out() -> None:
    w = looking()
    w.mac.heard.clear()
    w.run(4000)
    for upper in (True, False):
        at = [m.at for m in w.got(InFront) if m.upper is upper]
        assert 45 <= len(at) <= 62
        assert all(b - a > 0.03 for a, b in zip(at, at[1:], strict=False))


def test_nobody_asks_until_he_may_drive() -> None:
    w = ready()
    w.run(2000)
    assert not w.got(InFront)
    driver = Driver(lambda: 1.0)
    driver.order()
    assert not driver.pico.tell_ahead
    driver.hear(Permit(1.2, Health.OK, Health.OK, None))
    driver.hear(Arm(1.0))
    driver.order()
    assert driver.pico.tell_ahead


@pytest.mark.parametrize("why", ["asleep", "dark", "forbidden", "head", "main"])
def test_it_ends_as_soon_as_he_may_not(why: str) -> None:
    w = looking()
    match why:
        case "asleep":
            w.mac.say(Sleep())
        case "dark":
            w.mac.say(Eyes(None))
        case "forbidden":
            w.mac.say(Allow(False))
        case "head":
            w.unplugged = True
        case _:
            w.stuck = True
    w.run(1500)
    w.mac.heard.clear()
    w.run(1000)
    assert not w.got(InFront) and not w.wrong


def test_the_gate_asks_about_each_itself() -> None:
    w = looking()
    gate = w.body.gate
    w.driver_stuck = True  # nothing comes from there
    w.run(200)
    w.mac.heard.clear()
    m = InFront(w.clock(), True, ())
    gate.sense(m)
    gate.sense(replace(m, at=w.body.attention.since - 0.1))
    w.run(50)
    assert len(w.got(InFront)) == 1
    w.mac.say(Eyes(None))
    w.run(1000)
    assert Sign.EARS in w.visible
    gate.sense(replace(m, at=w.clock()))
    w.run(50)
    assert len(w.got(InFront)) == 1, "his ears' light says nothing about this"
    with pytest.raises(TypeError):
        gate.tell(m)


def test_on_a_slow_link_its_the_first_to_go() -> None:
    w = looking()
    w.net = Net(up=48)  # bytes a ms. His sound takes 32
    w.run(1000)
    w.mac.heard.clear()
    w.run(4000)
    assert sum(len(s.data) for s in w.got(Sound)) >= 0.98 * 4 * 32_000
    fewer, turns = len(w.got(InFront)) / 120, len(w.got(Slice)) / 480
    assert fewer < turns / 2 and w.got(Wheels) and not w.wrong


def test_an_ordinary_delay_costs_none_of_it() -> None:
    w = looking()
    w.net = Net(delay=20)
    w.run(1000)
    w.mac.heard.clear()
    w.run(3000)
    assert len(w.got(InFront)) > 80 and not w.wrong


def test_the_picos_times_become_the_pis_however_late_its_read() -> None:
    clock = PicoClock()
    began, late = 1000.0, [0.019, 0.004, 0.012, 0.001, 0.017, 0.009]
    for i, wait in enumerate(late):
        clock.at(began + i / 50 + wait, i * 20)
    assert math.isclose(clock.at(began + 1 + 0.018, 1000), began + 1.001)


def test_after_a_restart_of_the_pico_its_old_times_are_given_up() -> None:
    clock = PicoClock()
    for i in range(100):
        clock.at(1000 + i / 50, i * 20)
    assert clock.at(1003, 20) < 1001, "so it's thrown away, as too late"
    for i in range(60):
        clock.at(1003 + i / 50, 20 + i * 20)
    assert math.isclose(clock.at(1005, 2020), 1005)


class Letterbox:
    def __init__(self) -> None:
        self.packets: list[bytes] = []

    def send(self, packet: bytes, /) -> None:
        self.packets.append(packet)

    def read(self) -> list[bytes]:
        found, self.packets = self.packets, []
        return found


def test_a_look_whose_time_makes_no_sense_is_thrown_away() -> None:
    post = Letterbox()
    reins = Reins(post, lambda: 0)

    def look(came: float, uptime_ms: int) -> list[Around]:
        reins.ahead[Part.DEPTH_UP] = Ahead(Part.DEPTH_UP, 1, uptime_ms, ())
        tell(post, came, b"")
        reins.poll()
        return reins.around

    assert look(1000, 60_000) == [InFront(1000, True, ())]
    assert look(1000.1, 60_066) == [InFront(1000.066, True, ())]
    assert look(1003, 20) == [], "it has restarted, and 20 ms is long ago"


def test_nothing_in_front_of_him_is_lost_for_long_when_the_pico_restarts() -> None:
    w = looking()
    w.pico_unplugged = True
    w.run(500)
    w.pico_unplugged = False
    w.run(3000)
    w.mac.heard.clear()
    w.mac.say(Arm(w.mac.seen))
    w.run(1500)
    now = w.clock()
    assert len(w.got(InFront)) > 20
    assert all(0 <= now - m.at < 2 for m in w.got(InFront))


def test_both_look_at_everything_close_by_that_his_way_depends_on() -> None:
    """What he stands in front of and can't see open, the program on the Mac takes for
    shut. So on an empty floor nothing there may be left out by either."""
    last = {m.upper: m for m in looking().got(InFront)}
    assert len(last) == 2
    cells = range(round(NEAR / CELL) + 1)
    for x, y in ((i * CELL, j * CELL) for i in cells for j in range(-i, i + 1)):
        if BLIND < math.hypot(x, y) < NEAR and abs(math.atan2(y, x)) < FACING:
            for upper, m in last.items():
                assert any(c.open and within(*c.open, x, y) for c in m.columns), (
                    (x, y),
                    upper,
                )
