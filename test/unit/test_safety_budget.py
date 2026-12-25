"""How far it is from the edge when it stops: by arithmetic, checked by driving at some.

test/integration/test_safety_edge_sweep.py drives at a lot more."""

import math

from safety_sim import Robot, cfg

LEAD = cfg("front_outer_x")  # outer front drop sensor ahead of the wheel's contact, mm
BEAM = cfg("front_baseline") * math.tan(math.radians(cfg("floor_beam_deg")))
BRAKE = 1500  # mm/s^2, an estimate: about 2 cm from 250 mm/s. MEASURE.
# One round of the sensor core at 100 kHz: 8 drop sensors at 2.7 ms and a depth frame at
# 7 ms. Only the bench can confirm it. At 400 kHz it would be about 13.
ROUND = 29
DELAY = (
    20  # one measurement
    + ROUND  # waiting its turn: the sensor core reads everything one after another
    + 5  # main loop
    + 5  # this motor's turn on the bus
    + 10  # motor acts (guess)
    + ROUND * (cfg("floor_misses") - 1)
)  # second look, when a dark floor returns nothing


def stopping(v: float, delay: float = DELAY, brake: float = BRAKE) -> float:
    return v * delay / 1000 + v * v / (2 * brake) + BEAM


def test_front_sensors_leave_room_to_stop() -> None:
    """20 mm to spare, because BRAKE is a guess. 300 mm/s would leave only 9."""
    assert stopping(cfg("v_forward")) + 20 < LEAD


def test_the_briefs_speed_does_not_fit() -> None:
    """350 mm/s was the first plan. If this fails after the bench tests, the limit
    can go up: see decisions.md 3."""
    assert stopping(350) > LEAD


def test_why_there_are_sensors_behind_the_wheels() -> None:
    """Reversing nearly alongside an edge, a wheel gets there before the tail does."""
    a = math.radians(180 - 80)
    knobs: dict[str, float] = dict(
        edge_on=1, edge_nx=math.cos(a), edge_ny=math.sin(a), edge_d=300
    )
    r = Robot(cfg_wheel_sensors=0, **knobs).cruise(-1000, ms=20000)
    assert r.wheel_overrun > 0
    r = Robot(**knobs).cruise(-1000, ms=20000)
    assert r.overrun < 0
