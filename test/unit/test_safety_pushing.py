"""He stops when he pushes on what he can't move, with any part of him: order 79.

The motors' current says it. The room pushes back with 5 N for each mm that he's in
something, and a person would be about as soft."""

import pytest
from room import Leg, Room, Wall
from safety_sim import Robot, cfg

from robin.safety_link import Hazard, State

TAIL, TAIL_SIDE = cfg("tail_back"), cfg("tail_half_width")
SIDE, ARM = cfg("bumper_half_width"), cfg("sides_back")
LIMIT = cfg("push_amps") * 1000
GRIP = (
    19 / (cfg("mass_kg") / 2) * 1000
)  # mm/s^2 at each wheel, if it could hold its own weight

BEHIND = Wall(-TAIL - 60, -900, -TAIL - 60, 900)
CASES = {
    "tail to a wall": (BEHIND, -100, -100),
    "tail to a leg": (Leg(-TAIL - 60, 40, 20), -100, -100),
    "tail round to the left": (Leg(-300, TAIL_SIDE + 60, 20), 100, -100),
    "tail round to the right": (Leg(-300, -TAIL_SIDE - 60, 20), -100, 100),
    "left side": (Leg(-ARM, SIDE + 25, 20), 100, -100),
    "right side": (Leg(-ARM, -SIDE - 25, 20), -100, 100),
    "left wheel on a block": (Leg(140, 200, 20, 0, 30), 100, 100),
    "right wheel on a block": (Leg(140, -200, 20, 0, 30), 100, 100),
}


@pytest.mark.parametrize("case", CASES)
def test_he_stops_whatever_part_of_him_pushes(case: str) -> None:
    it, left, right = CASES[case]
    r = Robot()
    r.room = Room(it=[it])
    r.start().drive(left, right)
    r.run(5000, lambda r: bool(r.touched))
    assert r.touched and r.state is State.RUN
    assert r.run_to_stop(700) is not None
    assert r.causes == Hazard.PUSHING
    r.run(1000)
    assert r.touched["it"] < 25


@pytest.mark.parametrize("side", [1, -1])
def test_a_slanting_edge_above_his_bumper_holds_him_back(side: int) -> None:
    """It's under the depth sensors' view when he starts. It pushes square to itself, so
    back as well as sideways. It once only pushed sideways, and he went 36 mm in."""
    front, top = cfg("bumper_front") + 5, dict(bottom=435, top=450)
    r = Robot()
    edge = Wall(front + 400, side * (SIDE - 300), front - 80, side * (SIDE + 60), **top)
    r.room = Room(it=[edge])
    r.start().drive(100)
    r.run(5000, lambda r: bool(r.touched))
    assert r.run_to_stop(700) is not None and r.causes == Hazard.PUSHING
    r.run(500)
    assert 10 < r.touched["it"] < 25


@pytest.mark.parametrize("radius", [5, 10, 20])
def test_a_leg_holds_him_back_however_thin_it_is(radius: float) -> None:
    """Thin ones once pushed no harder when he was right over them: he went 84 mm in."""
    r = Robot()
    r.room = Room(it=[Leg(-139, -254, radius)])
    r.start().drive(-193, 109)
    r.run(5000, lambda r: bool(r.touched))
    met = r.heading
    r.run_to_stop(2000)
    r.run(500)
    assert r.causes == Hazard.PUSHING
    assert abs(r.heading - met) * 254 < 40  # mm, at the leg


def test_somebody_leaning_on_him_as_he_stands_stops_him_too() -> None:
    r, room = Robot(), Room()
    r.room = room
    r.start().run(500)
    room.put("person", Leg(-TAIL + 10, TAIL_SIDE + 40, 50))
    assert r.run_to_stop(1000) is not None and r.causes == Hazard.PUSHING


@pytest.mark.parametrize(
    ("left", "right"), [(250, 250), (-100, -100), (-200, 200), (200, -200), (0, 200)]
)
def test_ordinary_driving_is_far_from_the_limit(left: float, right: float) -> None:
    r = Robot().start()
    most = 0
    for told in ((left, right), (0, 0), (right, left)):
        r.drive(*told)
        for _ in range(100):
            r.run(15)
            most = max(most, *map(abs, r.status.motor_ma))
    assert not r.causes and 100 < most < 0.9 * LIMIT


@pytest.mark.parametrize(("high", "speed"), [(8, 60), (10, 80), (15, 80), (15, 250)])
def test_a_strip_in_a_doorway_doesnt_stop_him(high: float, speed: float) -> None:
    r = Robot(strip_x=300, strip_h=high).start()
    r.drive(speed)
    most = 0
    while r.x < 320 and not r.causes:
        r.run(20)
        most = max(most, *r.status.motor_ma)
    assert not r.causes and most > LIMIT  # more, but not for long


def test_a_reading_now_and_then_that_is_too_low_doesnt_hide_it() -> None:
    grip = 0.35 * GRIP  # a smooth floor: he can't push hard on it
    r = Robot(amps_noise=0.5, grip_left=grip, grip_right=grip)
    r.room = Room(it=[BEHIND])
    r.start().drive(-100)
    r.run(5000, lambda r: bool(r.touched))
    assert r.run_to_stop(2500) is not None and r.causes == Hazard.PUSHING


@pytest.mark.parametrize("grip", [0.3, 0.4, 0.8])
def test_he_notices_a_wall_on_a_slippery_floor_too(grip: float) -> None:
    r = Robot(drag=0.1, grip_left=grip * GRIP, grip_right=grip * GRIP)
    r.room = Room(it=[BEHIND])
    r.start().drive(-100)
    r.run(5000, lambda r: bool(r.touched))
    assert r.run_to_stop(700) is not None and r.causes == Hazard.PUSHING


def test_on_a_very_slippery_floor_his_wheels_slide_and_nothing_notices() -> None:
    """A known gap. He pushes with about 1 kg there."""
    grip = 0.2 * GRIP
    r = Robot(drag=0.1, grip_left=grip, grip_right=grip)
    r.room = Room(it=[BEHIND])
    r.start().drive(-100)
    r.run(8000)
    assert 0 < r.touched["it"] < 6 and abs(r.heading) < 0.02, "flat against it"
    assert not r.causes


def test_he_can_be_sent_away_from_it_afterwards() -> None:
    r = Robot()
    r.room = Room(it=[BEHIND])
    r.start().drive(-100)
    assert r.run_to_stop(3000) is not None
    r.run(100)
    assert not r.hazards & Hazard.PUSHING and not r.hazards
    assert r.clear()
    x = r.x
    r.start().drive(200)
    r.run(1500)
    assert r.state is State.RUN and r.x > x + 100


def test_he_says_what_each_motor_works_with() -> None:
    r = Robot(drag=0.3, amps_noise=0).start()
    r.drive(200)
    r.run(2000)
    assert r.status.motor_ma == pytest.approx((300, 300), abs=20)
    r.drive(-60, 60)
    r.run(2000)
    assert r.status.motor_ma == pytest.approx((-300, 300), abs=20)
