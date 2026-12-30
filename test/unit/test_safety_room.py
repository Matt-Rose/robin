"""One room for all his senses. What he does in it is the controller's own. What's
tested here is that the bumper, the depth sensors, the drop sensors and the lidar all
meet the same things, where they are."""

import math
from collections.abc import Callable

import pytest
from room import Leg, Room, Step, Wall, box, first, table
from room_sim import HEIGHT, PretendLidar, ray_to_legs
from safety_sim import Robot, cfg

from robin.body.lidar import Lidar
from robin.safety_link import Hazard, Picture, State

FRONT = cfg("bumper_front")
BUMPER = Hazard.BUMP_LEFT | Hazard.BUMP_RIGHT
DROPS = Hazard(0xFF)
ROUND = [math.radians(a) for a in range(0, 360, 45)]


def square() -> Room:
    """Four walls, a table, and a step down across one corner of the floor."""
    return Room(
        walls=box(0, 0, 6000, 5000, 0, 2400),
        table=table(-1200, 900, 900, 700),
        step=[Step(1500, -2500, 3000, -1000)],
    )


def put(room: Room, x: float, y: float, heading: float = 0) -> Robot:
    r = Robot()
    r.room = room
    for name, value in (("x", x), ("y", y), ("heading", heading)):
        r.set(name, value)
    return r.start()


def drive_at(room: Room, x: float, y: float, heading: float, away: float) -> Robot:
    """At that place, from so far away, until he has stood still for a while."""
    dx, dy = math.cos(heading), math.sin(heading)
    r = put(room, x - away * dx, y - away * dy, heading)
    r.drive(1000)
    r.run(1000)
    r.run(15_000, lambda r: r.speed < 1)
    r.run(500)
    assert r.speed < 1
    return r


def nearest(room: Room, r: Robot, height: float) -> float:
    """mm from the middle of his bumper's face, worked out without the simulator."""
    x = r.x + FRONT * math.cos(r.heading)
    y = r.y + FRONT * math.sin(r.heading)
    return min(p.off(x, y) for p in room.at(height))


@pytest.mark.parametrize("heading", ROUND)
def test_he_stops_short_of_a_leg_from_every_side(heading: float) -> None:
    room = Room(leg=[Leg(300, -200, 20)])
    r = drive_at(room, 300, -200, heading, away=900)
    assert r.hit == 0 and 20 < nearest(room, r, 200) < 80
    assert not r.causes and not r.touched


@pytest.mark.parametrize("ends", [(-500, 500), (500, -500), (-100, 900)])
def test_he_sees_a_wall_before_he_touches_it(ends: tuple[int, int]) -> None:
    room = Room(wall=[Wall(1000, ends[0], 1000, ends[1])])
    r = drive_at(room, 1000, 0, 0, away=1000)
    assert r.hit == 0 and 20 < nearest(room, r, 200) < 80 and not r.causes


def test_he_drives_under_what_is_high_enough() -> None:
    r = put(Room(top=[Wall(600, -500, 600, 500, 520, 550)]), 0, 0)
    r.drive(1000)
    r.run(6000)
    assert r.x > 1000 and not r.causes and not r.touched


@pytest.mark.parametrize("heading", ROUND)
def test_and_of_a_box_and_a_table(heading: float) -> None:
    for what in (box(0, 0, 400, 400), table(0, 0, 500, 500)):
        r = drive_at(Room(it=what), 0, 0, heading, away=1200)
        assert r.hit == 0 and not r.touched


@pytest.mark.parametrize("heading", ROUND)
def test_and_of_a_wall_that_he_meets_at_any_angle(heading: float) -> None:
    room = square()
    r = put(room, 0, -500, heading)
    r.drive(1000)
    r.run(1000)
    r.run(30_000, lambda r: r.speed < 1)
    r.run(500)
    assert r.speed < 1 and r.overrun < 0
    assert (
        r.hit < 30
    )  # a bump at worst: a corner of the bumper can come in from outside


@pytest.mark.parametrize("slant", [-40, -20, 0, 20, 40])
def test_he_stops_at_a_step_at_any_angle(slant: float) -> None:
    turn = math.radians(30)
    x, y = 900 * math.sin(turn), -900 * math.cos(turn)
    room = Room(step=[Step(x, y, -x, -y)])  # lower on the side that he's going to
    r = drive_at(room, 0, 0, turn + math.radians(slant), away=600)
    assert r.state == State.STOPPED and r.causes & DROPS
    assert not r.causes & BUMPER
    assert -150 < r.overrun < 0


def test_a_step_goes_down_on_its_right_and_only_between_its_ends() -> None:
    def causes(step: Step) -> Hazard:
        r = Robot()
        r.room = Room(step=[step])
        r.run(500)
        return r.hazards & DROPS

    assert not causes(Step(500, -900, 500, 900))
    assert causes(Step(500, 900, 500, -900)) == DROPS
    assert not causes(Step(500, 900, 500, 700))


@pytest.mark.parametrize(
    ("y", "pressed"),
    [(200, Hazard.BUMP_LEFT), (-200, Hazard.BUMP_RIGHT), (0, BUMPER)]
    + [(100, Hazard.BUMP_LEFT), (-100, Hazard.BUMP_RIGHT)],
)
def test_somebody_who_steps_in_his_way_is_felt_on_the_right_side(
    y: float, pressed: Hazard
) -> None:
    room = Room()
    r = put(room, 0, 0)
    r.drive(1000)
    r.run(2000)
    assert r.speed > 200
    room.put("person", Leg(r.x + FRONT + 55, y, 50))
    assert r.run(300, lambda r: bool(r.causes)) is not None
    assert r.causes & BUMPER == pressed
    r.run(1000)
    assert 0 < r.hit < 40


def test_he_goes_on_feeling_somebody_who_moves_while_he_is_pushed_into_them() -> None:
    room = Room()
    r = put(room, 0, 0)
    r.set("push_back", 0)  # as deep as that, it would throw him back
    room.put("person", Leg(FRONT + 45, 150, 50))
    r.run(100)
    room.put("person", Leg(10, 150, 50))
    r.run(100)
    assert r.hazards & BUMPER
    room.put("person", Leg(500, 150, 50))
    r.run(100)
    assert not r.hazards & BUMPER


def test_out_of_the_room_there_is_nothing() -> None:
    r = put(Room(), 0, 0)
    r.room = Room(it=[Leg(FRONT + 45, 0, 50)])
    r.run(100)
    assert r.hazards & BUMPER
    r.room = None
    r.run(100)
    assert not r.hazards & BUMPER


def test_brushing_along_a_wall_is_no_crash() -> None:
    side = cfg("bumper_half_width") - 0.5
    r = Robot()
    r.room = Room(wall=[Wall(-900, side, 900, side)])
    r.run(100)
    assert r.hazards & BUMPER == Hazard.BUMP_LEFT and 0 < r.hit < 1


@pytest.mark.parametrize("deeper_first", [True, False])
def test_of_two_steps_down_the_deeper_one_counts(deeper_first: bool) -> None:
    steps = [Step(65, 900, 65, -900, 900), Step(60, 900, 60, -900, 30)]
    r = Robot()
    r.room = Room(stairs=steps if deeper_first else steps[::-1])
    r.run(500)
    assert r.hazards & DROPS


def test_beside_a_steps_ends_he_is_nowhere_near_it() -> None:
    r = Robot()
    r.room = Room(step=[Step(500, 900, 500, 700)])
    r.run(100)
    assert r.overrun < -1e6


def test_a_wall_behind_does_not_hide_what_a_depth_sensor_is_unsure_of() -> None:
    """Too close to trust. He can't be told that the way is clear as far as the wall."""

    def unsure(room: Room) -> set[tuple[int, int, int]]:
        r = Robot(post_on=1, post_x=240, post_w=100, post_fades=900)
        r.room = room
        r.show_depth = True
        r.run(1500)
        return {
            (part, row, column)
            for part, picture in r.pi.depth.items()
            for row, zones in enumerate(picture.used)
            for column, mm in enumerate(zones)
            if mm == Picture.UNSURE
        }

    alone = unsure(Room())
    assert alone and alone == unsure(Room(wall=[Wall(1000, -2000, 1000, 2000)]))


def test_when_they_have_gone_he_can_be_driven_on() -> None:
    room = Room(person=[Leg(700, 0, 50)], wall=[Wall(2500, -900, 2500, 900)])
    r = put(room, 0, 0)
    r.drive(1000)
    r.run(5000)
    assert r.speed < 1 and r.x < 700 - FRONT
    room.take("person")
    r.drive(-100)  # he has to back away to see that: forward-depth.md
    r.run(2500)
    r.drive(1000)
    r.run(8000)
    assert r.x > 1000


@pytest.mark.parametrize(
    ("bottom", "top", "felt"),
    [(0, 30, False), (0, 45, True), (50, 90, True), (65, 400, False)],
)
def test_the_bumper_only_meets_what_is_as_high_as_it_is(
    bottom: float, top: float, felt: bool
) -> None:
    room = Room()
    r = put(room, 0, 0)
    room.put("it", Wall(FRONT - 5, -300, FRONT - 5, 300, bottom, top))
    r.run(100)
    assert (r.hazards & BUMPER == BUMPER) == felt
    assert not r.hazards & BUMPER or felt


def test_a_wall_beside_him_presses_nothing() -> None:
    side = cfg("bumper_half_width") + 5
    r = put(
        Room(a=[Wall(-900, side, 900, side)], b=[Wall(-900, -side, 900, -side)]), 0, 0
    )
    r.run(200)
    assert not r.hazards & BUMPER


def test_he_goes_on_feeling_a_wall_that_he_has_pushed_into() -> None:
    """It's as thin as paper, so it could slip through the bar."""
    room = Room()
    r = put(room, 0, 0)
    r.set("push_back", 0)
    room.put("wall", Wall(FRONT - 1, -300, FRONT - 1, 300))
    r.run(100)
    room.put("something else", Leg(2000, 0, 50))
    r.set("x", 40)
    r.run(100)
    assert r.hazards & BUMPER == BUMPER


# ---- the rest of him: test_safety_pushing.py has what he does when it pushes ----

HALF = cfg("bumper_half_width")
OUTLINE = [  # how far each part goes behind the axle, and to each side
    (cfg("sides_back"), HALF),
    (cfg("body_back"), cfg("body_half_width")),
    (cfg("tail_back"), cfg("tail_half_width")),
]


@pytest.mark.parametrize("pose", [(0, 0, 0), (700, -400, 2.2)])
def test_every_part_of_him_is_solid_and_nothing_else_is(
    pose: tuple[float, float, float],
) -> None:
    x, y, heading = pose
    c, s = math.cos(heading), math.sin(heading)
    room = Room()
    solid: set[str] = set()
    for a in range(-390, 150, 17):
        for b in range(-290, 300, 17):
            room.put(f"{a} {b}", Leg(x + a * c - b * s, y + a * s + b * c, 0.2))
            if any(-back <= a <= FRONT and abs(b) <= half for back, half in OUTLINE):
                solid.add(f"{a} {b}")
    r = Robot(x=x, y=y, heading=heading)
    r.room = room
    r.run(10)
    assert 300 < len(solid) < 700 and set(r.touched) == solid


def test_how_deep_something_is_in_him() -> None:
    back, half = OUTLINE[2]
    r = Robot()
    r.room = Room(
        tail=[Wall(-back + 12, -900, -back + 12, 900)],
        side=[Wall(-900, half - 9, -back + 60, half - 9)],
        person=[Leg(-OUTLINE[1][0] - 40, half + 30, 50)],
        far=[Wall(-back - 1, -900, -back - 1, 900)],
    )
    r.run(10)
    assert r.touched == pytest.approx({"tail": 12, "side": 9, "person": 20})


def test_a_thin_leg_goes_on_getting_deeper_once_all_of_it_is_in_him() -> None:
    r = Robot()
    r.room = Room(leg=[Leg(-OUTLINE[2][0] + 30, 0, 5)])
    r.run(10)
    assert r.touched == pytest.approx({"leg": 35})


@pytest.mark.parametrize("side", [1, -1])
def test_an_edge_across_a_corner_of_his_is_as_deep_as_the_corner_is_past_it(
    side: int,
) -> None:
    """The shortest way out is square to the edge, and not straight back or sideways."""
    half, off = OUTLINE[0][1], 10 * math.sqrt(2)  # along each side of the corner
    x, y = FRONT - off / 2, side * (half - off / 2)
    r = Robot()
    r.room = Room(it=[Wall(x - 400, y + side * 400, x + 400, y - side * 400)])
    r.run(10)
    assert r.touched == pytest.approx({"it": 10})


def test_what_he_bumps_into_is_touched_too_and_not_forgotten() -> None:
    room = Room()
    r = put(room, 0, 0)
    room.put("person", Leg(FRONT + 45, 0, 50))
    r.run(50)
    room.take("person")
    r.run(50)
    assert r.hit == pytest.approx(5) and r.touched == {"person": pytest.approx(5)}


@pytest.mark.parametrize(("bottom", "top"), [(0, 5), (200, 210), (470, 900)])
def test_he_is_solid_from_the_floor_up(bottom: float, top: float) -> None:
    r = Robot()
    over = cfg("obstacle_high") + 1
    r.room = Room(it=[Leg(-250, 0, 9, bottom, top)], over=[Leg(-250, 0, 9, over, 900)])
    r.run(10)
    assert set(r.touched) == {"it"}


# ---- the lidar ----


def around(room: Room, x: float, y: float, heading: float) -> list[tuple[float, float]]:
    """Where the pretend lidar says that things are, read by the Pi's own program."""
    now = [0]
    its = PretendLidar(lambda: (x, y, heading), room=room)
    ours = Lidar(lambda: now[0] / 1000)
    found: list[tuple[float, float]] = []
    for ms in range(4000):
        now[0] = ms
        its.step()
        if ms % 19 == 0:
            say, slices = ours.tick(its.read(), True)
            its.write(say)
            for s in slices if ms > 3000 else ():
                found += [
                    (heading + math.radians(s.start + i * s.step), mm)
                    for i, mm in enumerate(s.mm)
                    if 100 < mm < 12_000
                ]
    return found


@pytest.mark.parametrize("make", [first, square])
@pytest.mark.parametrize("pose", [(0, 0, 0), (-600, -700, 2), (1200, 300, -1)])
def test_what_the_lidar_reports_is_where_the_room_has_it(
    make: Callable[[], Room], pose: tuple[float, float, float]
) -> None:
    room = make()
    x, y, heading = pose
    lx, ly = x - 92 * math.cos(heading), y - 92 * math.sin(heading)
    seen = around(room, x, y, heading)
    assert len(seen) > 2000
    ends = [(lx + mm * math.cos(a), ly + mm * math.sin(a)) for a, mm in seen]
    assert max(min(p.off(*end) for p in room.at(HEIGHT)) for end in ends) < 40
    # And the nearest thing of all is as near as the room says.
    truly = min(p.off(lx, ly) for p in room.at(HEIGHT))
    assert min(mm for _, mm in seen) == pytest.approx(truly, abs=30)


def test_the_lidar_goes_on_when_somebody_is_where_it_is() -> None:
    assert around(Room(p=[Leg(-92, 30, 100)], w=box(0, 0, 4000, 4000)), 0, 0, 0) == []


def test_the_lidar_sees_a_tables_legs_and_not_its_top() -> None:
    legs = [p for p in table(0, 0, 800, 800) if isinstance(p, Leg)]
    assert Room(t=table(0, 0, 800, 800)).at(HEIGHT) == legs and len(legs) == 4
    assert ray_to_legs(legs, 0, 360, 0) == pytest.approx(340)
    assert ray_to_legs(legs, 0, 0, 0) == math.inf
    assert ray_to_legs(legs, 1000, 360, 0) == math.inf  # they're behind it
