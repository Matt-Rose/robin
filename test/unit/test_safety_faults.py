"""Saying which part is at fault. None of this stops him: the hazards do."""

import pytest
from safety_sim import Robot

from robin.safety_link import Fault, Hazard, Part, State

NOTHING = Fault(0)
MOTORS = [(1, "LEFT"), (2, "RIGHT")]


def test_a_healthy_robot_has_no_faults_and_misses_nothing() -> None:
    r = Robot().start()
    for _ in range(4):  # there and back
        for speed in (200, -200):
            r.drive(speed)
            r.run(2000)
            assert r.status.faults == NOTHING
    assert r.state == State.RUN
    assert not any(r.pi.missed.values()), r.pi.missed


# ---------------------------------------------------------------- the part, by name


@pytest.mark.parametrize("which", range(8))
def test_a_silent_drop_sensor_is_named(which: int) -> None:
    r = Robot().cruise(200)
    r.set("dead_floor", which)
    r.run(1000)
    assert Hazard.FLOOR_SILENT in r.causes
    assert r.status.faults == Fault(1 << which)


@pytest.mark.parametrize(
    ("which", "name"), [(0, Fault.DEPTH_UP_SILENT), (1, Fault.DEPTH_DOWN_SILENT)]
)
def test_a_silent_depth_sensor_is_named(which: int, name: Fault) -> None:
    r = Robot().cruise(200)
    r.set("dead_depth", which)
    r.run(1500)
    assert r.status.faults == name


def test_restarting_a_sensor_does_not_put_the_blame_on_the_others() -> None:
    """The Pico restarts a dead depth sensor over and over, and can't read the drop
    sensors meanwhile."""
    r = Robot(depth_restarts=1).cruise(200)
    r.set("dead_depth", 1)
    seen = NOTHING
    for _ in range(100):
        r.run(100)
        seen |= r.status.faults
    assert Hazard.FLOOR_SILENT in r.causes  # they are silent, and still count
    assert seen == Fault.DEPTH_DOWN_SILENT


def test_a_silent_battery_sensor_is_named_and_does_not_stop_him() -> None:
    r = Robot().cruise(200)
    r.set("dead_battery", 1)
    r.drive(0)
    r.run(4000)
    assert r.status.faults == Fault.BATTERY_SILENT and r.state == State.RUN


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_silent_motor_is_named_after_its_power_has_gone(side: str) -> None:
    r = Robot().cruise(200)
    r.set(f"cut_rs485_{side}", 1)
    r.run(3000)
    assert r.state == State.STOPPED and not r.contact
    assert r.status.faults == Fault[f"MOTOR_{side.upper()}_SILENT"]


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_motor_that_never_answers_is_named(side: str) -> None:
    r = Robot(**{f"cut_rs485_{side}": 1})
    r.run(300)
    r.enable = True
    r.run(4000)
    assert Hazard.MOTOR_SILENT in r.causes
    assert r.status.faults == Fault[f"MOTOR_{side.upper()}_SILENT"]


@pytest.mark.parametrize(("only", "side"), MOTORS)
@pytest.mark.parametrize("knob", ["motor_error", "motor_mode"])
def test_a_motor_with_an_error_is_named(only: int, side: str, knob: str) -> None:
    r = Robot(only_motor=only).cruise(200)
    r.set(knob, 1)
    r.run(1000)
    assert Hazard.MOTOR_FAULT in r.causes
    assert r.status.faults == Fault[f"MOTOR_{side}_ERROR"]


@pytest.mark.parametrize("early", range(12))
def test_both_motors_silent_are_both_named(early: int) -> None:
    """A shared wire. The first to be missed stops him, whichever it is."""
    r = Robot().cruise(200)
    r.step(early)
    r.set("cut_rs485_left", 1)
    r.set("cut_rs485_right", 1)
    r.run(1000)
    assert r.status.faults == Fault.MOTOR_LEFT_SILENT | Fault.MOTOR_RIGHT_SILENT


@pytest.mark.parametrize("early", range(12))
def test_both_motors_with_an_error_are_both_named(early: int) -> None:
    r = Robot().cruise(200)
    r.step(early)
    r.set("motor_error", 1)
    r.run(1000)
    assert r.status.faults == Fault.MOTOR_LEFT_ERROR | Fault.MOTOR_RIGHT_ERROR


@pytest.mark.parametrize(("only", "side"), MOTORS)
def test_a_motor_that_runs_away_is_named(only: int, side: str) -> None:
    r = Robot(only_motor=only).cruise(250)
    r.set("motor_deaf", 1)
    r.drive(0)
    r.run(2000)
    assert Hazard.RUNAWAY in r.causes
    assert r.status.faults == Fault[f"MOTOR_{side}_RUNAWAY"]


# ---------------------------------------------------------------- when


def test_a_fault_is_named_until_the_stop_is_acknowledged() -> None:
    r = Robot().cruise(200)
    r.set("dead_floor", 3)
    r.run(1000)
    r.set("dead_floor", 6)  # 3 is mended, and now 6 fails
    r.run(1000)
    both = Fault.DROP_FR_OUTER_SILENT | Fault.DROP_WHEEL_LEFT_SILENT
    assert r.status.faults == both
    r.set("dead_floor", -1)
    r.run(1000)
    assert r.status.faults == both
    assert r.clear()
    r.run(100)
    assert r.status.faults == NOTHING
    r.start()
    r.set("bump_left", 1)
    r.run(500)
    assert r.state == State.STOPPED and r.status.faults == NOTHING


@pytest.mark.parametrize("knob", ["bump_left", "bump_right", "button", "charger"])
def test_what_a_person_does_is_not_a_fault(knob: str) -> None:
    r = Robot().cruise(200)
    r.set(knob, 1)
    for _ in range(20):
        r.run(100)
        assert r.status.faults == NOTHING
    assert r.state == State.STOPPED


def test_an_edge_is_not_a_fault() -> None:
    r = Robot(edge_on=1, edge_d=700, cfg_depth_fitted=0).cruise(200, ms=5000)
    assert r.causes & Hazard(0xFF)
    assert r.status.faults == NOTHING


def test_sensors_are_not_blamed_for_starting_up() -> None:
    """After a crash they need about 6 s."""
    r = Robot().cruise(200)
    r.set("hang_main", 1)
    for _ in range(80):
        r.run(100)
        assert r.status.faults == NOTHING
    assert r.resets == 1


def test_a_sensor_that_never_starts_is_named_in_the_end() -> None:
    r = Robot(dead_floor=5)
    r.run(9500)
    assert r.status.faults == NOTHING
    r.run(1000)
    assert r.status.faults == Fault.DROP_REAR_RIGHT_SILENT


@pytest.mark.parametrize("which", [0, 1])
def test_a_sensor_that_hangs_as_it_starts_is_the_only_one_named(which: int) -> None:
    """ST's start-up code can loop for ever, and nothing else is read until it's cut
    off, after 20 s. Then it hangs again."""
    r = Robot(dead_depth=which, depth_restarts=2)
    seen = NOTHING
    for _ in range(500):
        r.run(100)
        seen |= r.status.faults
    assert seen == Fault(1 << (Part.DEPTH_UP + which)) == r.status.faults


# ---------------------------------------------------------------- a failing part


@pytest.mark.parametrize("part", Part)
def test_one_missed_reading_in_ten_shows_and_does_not_stop_him(part: Part) -> None:
    r = Robot(miss_part=part).start()
    r.drive(100)
    before = r.pi.missed[part]
    r.run(20000)
    every = 10 if part >= Part.MOTOR_LEFT else 200
    if part < Part.BATTERY:
        every = 67 if part >= Part.DEPTH_UP else 29
    assert r.pi.missed[part] - before == pytest.approx(2000 / every, rel=0.1, abs=1)
    others = {p: n for p, n in r.pi.missed.items() if p != part and n}
    assert not others
    assert r.state == State.RUN and r.status.faults == NOTHING


def test_the_count_goes_on_past_what_the_message_can_hold() -> None:
    """Even if the Pi wasn't listening when it wrapped."""
    r = Robot(miss_part=Part.DROP_FL_OUTER)
    r.run(1000)
    for _ in range(3):
        r.step(50000)
        while r.read():  # lost
            pass
        r.run(100)
    assert r.pi.missed[Part.DROP_FL_OUTER] == pytest.approx(151300 / 290, abs=5)


def test_a_dead_sensor_goes_on_missing_readings() -> None:
    r = Robot(dead_floor=2)
    r.set("dead_floor", -1)
    r.run(1000)
    r.set("dead_floor", 2)
    r.run(2900)
    assert r.pi.missed[Part.DROP_FR_INNER] == pytest.approx(100, abs=3)


def test_nothing_is_missed_while_the_motors_are_off() -> None:
    r = Robot().start()
    r.enable = False
    r.run(5000)
    assert not any(r.pi.missed.values())


def test_the_count_survives_a_restart_of_the_pico() -> None:
    r = Robot(miss_part=Part.MOTOR_RIGHT).start()
    r.run(5000)
    before = r.pi.missed[Part.MOTOR_RIGHT]
    assert before > 40
    r.set("hang_main", 1)
    r.run(8000)
    assert r.resets == 1
    assert before <= r.pi.missed[Part.MOTOR_RIGHT] <= before + 2


def test_a_restart_that_the_pi_did_not_see_is_still_a_restart() -> None:
    r = Robot(miss_part=Part.MOTOR_LEFT).start()
    r.run(1000)
    before = r.pi.missed[Part.MOTOR_LEFT]
    r.set("miss_part", -1)
    r.set("hang_main", 1)
    r.step(12000)  # longer than it had been up
    while r.read():
        pass
    r.run(100)
    assert r.resets == 1
    assert r.pi.missed[Part.MOTOR_LEFT] == before


def test_the_clock_wrapping_adds_nothing() -> None:
    """After 49.7 days."""
    r = Robot(clock0=2**32 - 5000, miss_part=Part.MOTOR_LEFT).start()
    r.run(5000)
    assert r.status.uptime_ms < 10000
    assert r.pi.missed[Part.MOTOR_LEFT] < 100
