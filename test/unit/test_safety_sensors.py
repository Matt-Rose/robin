"""The Pico's sensor program, which never decides anything: it has to go on reading, and
to come back by itself from whatever the sensors do. Real code, pretend sensors."""

import pytest
from sensors_sim import PARTS, Sensors

from robin.safety_link import Part

DROPS, DEPTHS = PARTS[:8], PARTS[8:10]
ALL = {*PARTS}


def running(**knobs: float) -> Sensors:
    s = Sensors(**knobs)
    s.run(10_000)
    s.run(1000)
    return s


def starts(s: Sensors) -> list[int]:
    return [s.starts(p) for p in [*DROPS, *DEPTHS]]


def test_they_all_start_and_nothing_is_started_twice() -> None:
    s = running()
    assert s.reading() == ALL and s.battery_mv == 13200
    s.run(30_000)
    assert starts(s) == [1] * 10 and s.mux_resets == 1 and s.sees_floor()


# ---------------------------------------------------------------- their power


@pytest.mark.parametrize("lines_low", [0, 1])
@pytest.mark.parametrize("sleepy", [0, 1])
@pytest.mark.parametrize("ms", [20, 100, 300, 1000, 5000])
def test_after_a_dip_they_all_come_back(ms: int, sleepy: int, lines_low: int) -> None:
    """Even if it was too short for them to fall silent, and they only forgot their
    settings. Each is started once more, or the two depth sensors could keep each other
    waiting for ever."""
    s = running(sleepy=sleepy, lines_low=lines_low)
    s.dip(ms)
    assert s.until_all_read(9000)
    s.run(1000)
    assert starts(s) == [2] * 10 and s.battery_averages
    s.run(10_000)
    assert starts(s) == [2] * 10


@pytest.mark.parametrize("sleepy", [0, 1])
@pytest.mark.parametrize("dead", [*DROPS, *DEPTHS])
def test_one_that_never_comes_back_does_not_hold_up_the_rest(
    dead: Part, sleepy: int
) -> None:
    s = running(dead=dead, sleepy=sleepy)
    s.dip(300)
    s.run(12_000)
    assert s.reading() == ALL - {dead}
    assert all(s.starts(p) == 2 for p in ALL - {dead, Part.BATTERY})


def test_the_battery_sensor_averages_again_after_the_shortest_dip() -> None:
    """It's only asked five times a second, so it may never have been missed."""
    s = running(lines_low=0)
    for wait in range(0, 200, 20):
        s.run(12_000 + wait)
        assert s.battery_averages
        s.dip(20)
        assert not s.battery_averages
        s.run(1000)
        assert s.battery_averages


def test_a_minute_without_power_is_no_different() -> None:
    s = running()
    s.dip(60_000)
    s.until_all_read(9000)


@pytest.mark.parametrize("after", [500, 3000])
def test_power_that_goes_while_a_depth_sensor_is_set_up(after: int) -> None:
    """ST's code then waits for it for ever, so core 1 has to be started again."""
    s = Sensors()
    s.run(after)
    s.dip(300)
    s.until_all_read(35_000)


# ---------------------------------------------------------------- a stuck bus


@pytest.mark.parametrize("which", range(8))
def test_a_drop_sensor_that_holds_the_bus_down_is_made_to_let_go(which: int) -> None:
    s = running()
    s.set("stuck_floor", which)
    s.run(200)
    assert not s.reading(600) & {*DROPS, Part.BATTERY}, "they share the bus"
    assert s.until_all_read(3000) and s.clocks == 9


def test_a_depth_sensor_that_holds_the_bus_down_is_made_to_let_go() -> None:
    s = running()
    s.set("stuck_depth", 1)
    s.run(200)
    assert s.reading(600) == {*DROPS, Part.BATTERY}
    assert s.until_all_read(3000) is not None and s.clocks == 9


@pytest.mark.parametrize("knob", ["stuck_floor", "stuck_depth"])
def test_one_that_needs_more_is_tried_again(knob: str) -> None:
    s = running(stuck_clocks=25)
    s.set(knob, 1)
    s.until_all_read(9000)
    assert s.clocks == 25


@pytest.mark.parametrize("knob", ["stuck_floor", "stuck_depth"])
def test_nothing_is_freed_while_the_motors_are_on(knob: str) -> None:
    s = running(standing=0)
    s.set(knob, 1)
    s.run(5000)
    assert s.clocks == 0
    s.set("standing", 1)
    s.until_all_read(9000)


def test_a_bus_that_was_stuck_when_the_pico_crashed_is_freed_at_once() -> None:
    """The clocks only reach the sensor through the multiplexer's open channel, so they
    have to come before its reset."""
    s = running()
    s.set("stuck_floor", 5)
    s.run(300)
    s.restart()
    s.run(5)
    assert s.clocks == 9


# ---------------------------------------------------------------- ordinary trouble


def test_a_dark_floor_is_no_reason_to_start_a_sensor_again() -> None:
    s = running(dark=2)
    s.run(10_000)
    assert s.reading() == ALL
    assert starts(s) == [1] * 10


def test_one_that_is_unplugged_costs_the_others_nothing() -> None:
    s = running()
    s.set("dead", 4)
    s.run(10_000)
    assert s.reading() == ALL - {Part(4)}
    assert starts(s) == [1] * 10 and s.mux_resets == 1
