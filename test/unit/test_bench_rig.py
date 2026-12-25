"""Switching on and off from the Mac."""

import pytest

from bench import BenchError, Refused
from bench.pico import Output
from bench.rig import Answers, Rig
from bench.simulated import PretendBench

ALONE = Answers(trip_volts=15.0, fuse_amps=2.0, attended=False)
THERE = Answers(trip_volts=15.0, fuse_amps=5.0, attended=True)


@pytest.fixture
def world() -> PretendBench:
    return PretendBench()


def off(world: PretendBench) -> bool:
    return not world.supply.output and world.get("power") == 0


def switch_on(rig: Rig, answers: Answers = ALONE, **change: object) -> None:
    asked = {"name": "safety_board", "volts": 13.2, "amps": 1.0} | change
    with rig.powered(**asked, answers=answers):  # pyright: ignore[reportArgumentType]
        rig.wait(0.5)


def test_it_is_on_inside_and_off_after(world: PretendBench) -> None:
    rig = world.rig()
    with rig.powered("safety_board", 13.2, 1.0, ALONE):
        assert world.supply.output and world.get("lead") == pytest.approx(
            13.2, abs=0.05
        )
        assert world.supply.trips == {"OVP": True, "OCP": True}
        assert world.supply.amps_set == 1.0
    assert off(world)
    assert world.guardians[0].told


@pytest.mark.parametrize(
    "change",
    [
        {"volts": 14.7},
        {"amps": 1.1},
        {"volts": 0},
        {"amps": -1},
        {"volts": float("nan")},
        {"name": "motor", "volts": 19.6, "amps": 3},
        {"name": "toaster"},
    ],
    ids=str,
)
def test_it_refuses_what_the_profile_does_not_allow(
    world: PretendBench, change: dict[str, object]
) -> None:
    with pytest.raises(Refused):
        switch_on(
            world.rig(), Answers(20.0 if "name" in change else 15.0, 2, True), **change
        )
    assert world.supply.log == [] and world.get("power") == 0


@pytest.mark.parametrize(
    ("answers", "why"),
    [
        (Answers(20.0, 2.0, False), "over-voltage level"),
        (Answers(15.0, 5.0, False), "fuse"),
    ],
)
def test_it_refuses_the_wrong_settings_by_hand(
    world: PretendBench, answers: Answers, why: str
) -> None:
    with pytest.raises(Refused, match=why):
        switch_on(world.rig(), answers)
    assert world.supply.log == []


def test_a_new_voltage_is_held_to_the_same_limits(world: PretendBench) -> None:
    rig = world.rig()
    with rig.powered("safety_board", 13.2, 1.0, ALONE):
        for volts, amps in ((15.0, 1.0), (14.0, 2.0)):
            with pytest.raises(Refused):
                rig.set_volts("safety_board", volts, amps)
        assert (world.supply.volts_set, world.supply.amps_set) == (13.2, 1.0)


def test_raising_the_voltage_does_not_trip_the_supply(world: PretendBench) -> None:
    """The board's capacitors draw more than the limit for a moment."""
    rig = world.rig()
    with rig.powered("safety_board", 12.0, 1.0, ALONE):
        rig.set_volts("safety_board", 14.4, 1.0)
        assert world.supply.output and world.supply.trips["OCP"]


def test_the_robots_port_may_come_and_go(world: PretendBench) -> None:
    """It's the safety Pico's own USB, so holding that in reset takes it away."""
    rig = world.rig()
    with rig.powered("safety_board", 13.2, 1.0, ALONE):
        for _ in range(2):
            rig.wait_for("his status", lambda: rig.robot.status is not None, 5)
            rig.pico.outputs &= ~Output.RUNNING
            rig.wait(0.5)
            rig.robot.status = None
            rig.pico.outputs |= Output.RUNNING


def test_moving_needs_somebody_there(world: PretendBench) -> None:
    with pytest.raises(Refused, match="somebody"):
        switch_on(world.rig(), ALONE, name="robot")
    assert world.said == []


def test_moving_is_announced_and_needs_a_press(world: PretendBench) -> None:
    world.somebody = False
    with pytest.raises(Refused, match="pressed"):
        switch_on(world.rig(), THERE, name="robot")
    assert len(world.said) == 1
    assert "OUT1" not in world.supply.log and off(world)


def test_a_press_before_the_warning_has_finished_does_not_count(
    world: PretendBench,
) -> None:
    world.presses_after = 0.4
    with pytest.raises(Refused, match="pressed"):
        switch_on(world.rig(), THERE, name="robot")


def test_every_batch_is_announced_and_pressed_for(world: PretendBench) -> None:
    rig = world.rig()
    switch_on(rig, THERE, name="robot")
    world.somebody = False
    with pytest.raises(Refused, match="pressed"):
        switch_on(rig, THERE, name="robot")
    assert len(world.said) == 2


@pytest.mark.parametrize("ignored", ["OVP1", "OCP0", "OUT0", "OUT1"])
def test_a_supply_that_ignores_a_command_is_not_used(
    world: PretendBench, ignored: str
) -> None:
    world.supply.stuck = {ignored}
    world.supply.trips["OCP"] = True
    with pytest.raises(BenchError):
        switch_on(world.rig())
    assert world.get("power") == 0


@pytest.mark.parametrize(("trips", "always"), [(0x80, 0x20), (0x80, 0), (0x20, 0)])
def test_either_version_of_the_supply_will_do(
    world: PretendBench, trips: int, always: int
) -> None:
    world.supply.trip_bit, world.supply.always_on = trips, always
    switch_on(world.rig())
    assert "OUT1" in world.supply.log


def test_a_supply_that_sets_something_else_is_not_used(world: PretendBench) -> None:
    world.supply.slip = 0.02
    with pytest.raises(BenchError, match="was told"):
        switch_on(world.rig())
    assert "OUT1" not in world.supply.log and off(world)


def test_a_short_circuit_stops_it(world: PretendBench) -> None:
    world.supply.idle = 1.5
    with pytest.raises(BenchError, match="settle"):
        switch_on(world.rig())
    assert off(world)


@pytest.mark.parametrize("why", [RuntimeError, KeyboardInterrupt, SystemExit])
def test_it_is_off_however_the_test_ends(
    world: PretendBench, why: type[BaseException]
) -> None:
    rig = world.rig()
    with pytest.raises(why):
        with rig.powered("safety_board", 13.2, 1.0, ALONE):
            raise why
    assert off(world)


def test_a_killed_tool_loses_the_power_without_the_guardian(
    world: PretendBench,
) -> None:
    rig = world.rig()
    with rig.powered("safety_board", 13.2, 1.0, ALONE):
        world.sleep(1.1)  # nobody is talking
        assert world.get("lead") == 0


def test_the_supply_goes_off_when_the_bench_pico_is_unplugged(
    world: PretendBench,
) -> None:
    rig = world.rig()
    with pytest.raises(BenchError, match="gone quiet"):
        with rig.powered("safety_board", 13.2, 1.0, ALONE):
            world.pico.unplugged = True
            world.set("pico_alive", 0)
            rig.wait(3)
    assert not world.supply.output


def test_the_supply_goes_off_when_a_port_vanishes(world: PretendBench) -> None:
    """A pulled USB lead is an OSError from then on, and must not skip switching off."""
    rig = world.rig()
    with pytest.raises(OSError):
        with rig.powered("safety_board", 13.2, 1.0, ALONE):
            world.pico.gone = True
            rig.wait(1)
    assert not world.supply.output


@pytest.mark.parametrize("how", ["silent", "unplugged"])
def test_a_supply_that_will_not_go_off_is_shouted_about(
    world: PretendBench, how: str
) -> None:
    rig = world.rig()
    with pytest.raises(BenchError, match="hand switch"):
        with rig.powered("safety_board", 13.2, 1.0, ALONE):
            if how == "silent":
                world.supply.dead = True
            else:
                world.supply.gone = True
    assert world.get("lead") == 0  # the bench Pico has cut it all the same
    assert not world.guardians[0].told  # so the guardian goes on trying


def test_it_will_not_start_without_its_guardian(world: PretendBench) -> None:
    rig = world.rig()
    world.guardian_alive = False
    with pytest.raises(BenchError, match="guardian"):
        switch_on(rig)
    assert off(world)


def test_a_recording_with_a_hole_is_thrown_away(world: PretendBench) -> None:
    rig = world.rig()
    with rig.powered("safety_board", 13.2, 1.0, ALONE):
        with pytest.raises(BenchError, match="lost"):
            with rig.record():
                rig.wait(0.1)
                world.set("lose", 1)
                rig.wait(0.1)
        with rig.record() as good:
            rig.wait(0.2)
    assert len(good.samples) > 2000


def test_the_outputs_go_back_to_stopping_him(world: PretendBench) -> None:
    rig = world.rig()
    with rig.powered("safety_board", 13.2, 1.0, ALONE):
        assert Output(int(world.get("outputs"))) == rig.pico.outputs
    assert world.get("outputs") == 0
