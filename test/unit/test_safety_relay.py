"""The relay's contact, seen through the motors' supply (work order 09). Each fault here
is one that the hardware side asked for."""

import pytest
from safety_sim import Robot

from robin.safety_link import Hazard, State

# Pump and capacitor, ms, across the design's range (HARDWARE.md, "The motor relay").
HEALTHY = [(13, 247), (28, 322), (42, 418)]


def arm(r: Robot, ms: int = 3000) -> bool:
    """Ask for the motors, and wait for a yes or a no."""
    r.run(300)
    r.drive(0)
    r.enable = True
    r.run(ms, lambda r: r.state in (State.RUN, State.STOPPED))
    return r.state == State.RUN


def bump(r: Robot, knob: str = "bump_left") -> None:
    r.set(knob, 1)
    r.run(700)
    r.set(knob, 0)
    r.run(50)


# ---------------------------------------------------------------- a healthy one


@pytest.mark.parametrize("pump,hold", HEALTHY)
@pytest.mark.parametrize("builds", [0, 500])
@pytest.mark.parametrize("knob", ["bump_left", "button", "charger"])
@pytest.mark.parametrize("falls", [15, 100, 5000])
def test_a_healthy_relay_is_never_refused(
    pump: int, hold: int, builds: int, knob: str, falls: float
) -> None:
    r = Robot(
        pump_hold=pump,
        pump_high=270,
        relay_hold=hold,
        hold_builds=builds,
        rail_falls=falls,  # slow if the motors draw little
    )
    for _ in range(3):
        assert arm(r), r.causes
        r.drive(1000)
        r.run(900)
        bump(r, knob)
        assert r.causes in (Hazard.BUMP_LEFT, Hazard.STOP_BUTTON, Hazard.CHARGER)
        expected = hold if knob != "bump_left" else pump + hold
        assert r.status.release_ms == pytest.approx(expected, abs=15)
        assert r.status.bad_releases == 0
        assert r.clear()


def test_it_tests_the_relay_before_every_run() -> None:
    """One long pulse: a healthy relay closes and lets go by itself. Then it closes to
    stay, for long enough that the hold is at its longest before anything moves."""
    r = Robot()
    for _ in range(2):
        r.run(600)
        r.enable = True
        changes: list[tuple[float, bool]] = []
        while r.state != State.RUN:
            r.run(1, step=1)
            if bool(r.contact) != (changes[-1][1] if changes else False):
                changes.append((r.t, bool(r.contact)))
            assert r.distance == 0 and len(changes) < 9
        assert [closed for _, closed in changes] == [True, False, True]
        assert r.t - changes[-1][0] >= 500
        r.enable = False


def test_a_stop_isnt_timed_until_the_hold_has_had_time_to_build() -> None:
    r = Robot()
    r.run(300)
    r.enable = True
    assert r.run(1500, lambda r: bool(r.contact), step=1)
    assert r.run(1500, lambda r: not r.contact, step=1)  # tested
    assert r.run(1500, lambda r: bool(r.contact), step=1)  # and closed to stay
    r.run(150)
    bump(r)
    assert r.causes == Hazard.BUMP_LEFT and r.status.release_ms == 0
    assert r.clear() and arm(r)


@pytest.mark.parametrize("closing,arms", [(20, True), (150, True), (300, False)])
def test_a_relay_too_slow_for_one_pulse_is_refused(closing: int, arms: bool) -> None:
    r = Robot(relay_close=closing)
    assert arm(r) == arms
    assert arms or Hazard.RELAY_UNSEEN in r.causes


def test_a_dead_battery_sensor_doesnt_strand_it() -> None:
    assert arm(Robot(dead_battery=1))


def test_a_bench_rig_without_the_relay_can_do_without() -> None:
    r = Robot(cfg_check_relay=0, sense=1)
    assert arm(r)
    r.set("bump_left", 1)
    r.run(20)
    r.set("bump_left", 0)
    at = r.t
    assert r.clear()
    assert r.t - at >= 450, "it can't see the contact, so it waits `stop_dwell`"


@pytest.mark.parametrize("boot", [300, 900])
def test_it_waits_for_the_motors_as_well_as_the_hold(boot: int) -> None:
    r = Robot(motor_boot=boot)
    r.run(300)
    r.enable = True
    closed_at = 0.0
    while r.state != State.RUN:
        r.run(1, step=1)
        closed_at = closed_at if r.contact else r.t
        assert r.t < 5000
    assert max(500, boot) <= r.t - closed_at < max(500, boot) + 60


# ---------------------------------------------------------------- faults


def test_a_contact_welded_from_the_start() -> None:
    r = Robot(relay_welded=1)
    r.run(100)
    r.enable = True
    for _ in range(300):
        r.run(10)
        assert r.state in (State.PARKED, State.STOPPED) and not r.pin
    assert Hazard.RELAY_STUCK in r.causes and not r.clear()


def test_a_stop_cant_be_cleared_with_the_contact_welded() -> None:
    r = Robot().cruise(200)
    r.set("relay_welded", 1)
    bump(r)
    assert r.speed == 0 and not r.clear(ms=3000)
    assert Hazard.RELAY_STUCK in r.causes


def test_nor_while_a_slow_one_is_still_closed() -> None:
    """Past `stop_dwell`, which is all there was to go by before."""
    r = Robot(relay_hold=900).cruise(200)
    r.set("bump_left", 1)
    r.run(30)
    r.set("bump_left", 0)
    r.enable = False
    r.drive(0)
    while r.state == State.STOPPED:
        r.ack = r.status.stop_id
        r.run(10)
        assert r.state == State.STOPPED or not r.contact
        assert r.t < 10_000
    assert r.status.bad_releases == 1


@pytest.mark.parametrize(
    "fault",
    [{"pump_shorted": 1}, {"pump_hold": 2000, "pump_high": 2000}],
    ids=["pump capacitor shorted", "bleed resistor open"],
)
def test_a_pump_that_doesnt_let_go_is_refused(fault: dict[str, float]) -> None:
    r = Robot(**fault)
    assert not arm(r)
    assert Hazard.RELAY_STUCK in r.causes and r.distance == 0
    r.run(3500)
    assert not r.contact, "and the pin has been let go"


@pytest.mark.parametrize("knob", ["bump_left", "button"])
def test_an_open_hold_capacitor_shows_at_the_first_release(knob: str) -> None:
    r = Robot(relay_hold=15)
    assert arm(r)
    bump(r, knob)
    assert Hazard.RELAY_TIMING in r.causes
    assert 0 < r.status.release_ms < 100


def test_a_release_that_takes_too_long() -> None:
    r = Robot(relay_hold=520)
    assert arm(r)
    r.enable = False  # just parking, nothing wrong
    r.run(1000)
    assert r.state == State.STOPPED and r.causes == Hazard.RELAY_TIMING
    assert r.clear(), "once"


def test_the_button_is_allowed_a_shorter_release() -> None:
    """It skips the pump, and its two contacts don't act at the same instant."""
    for knob, bad in (("button", False), ("charger", False), ("bump_left", True)):
        r = Robot(relay_hold=200, pump_hold=13)
        assert arm(r)
        bump(r, knob)
        assert (Hazard.RELAY_TIMING in r.causes) == bad, knob


def test_a_late_press_doesnt_excuse_a_short_release() -> None:
    r = Robot(relay_hold=150, pump_hold=13)
    assert arm(r)
    r.set("bump_left", 1)
    r.run(100)
    bump(r, "button")
    assert Hazard.RELAY_TIMING in r.causes


def three_bad_releases() -> Robot:
    r = Robot(relay_hold=15)
    for i in range(3):
        assert arm(r), (i, r.causes)
        bump(r)
        r.set("bump_left", 0)
        r.run(50)
        assert r.status.bad_releases == i + 1
        assert not r.clear(overrule=True) if i == 2 else r.clear()
    return r


def test_after_three_only_switching_it_off_and_on_will_do() -> None:
    r = three_bad_releases()
    assert Hazard.RELAY_LOCKED in r.status.blocking
    r.set("hang_main", 1)  # a crash doesn't wipe it either
    r.run(8000)
    assert r.resets == 1 and Hazard.RELAY_LOCKED in r.hazards and not r.clear()
    r.set("relay_hold", 250)  # mended, and switched off and on
    r.set("power_cycle", 1)
    r.run(500)
    assert not r.hazards & Hazard.RELAY_LOCKED and arm(r)


def test_a_good_release_starts_the_count_again() -> None:
    r = Robot()
    for hold, bad in ((15, 1), (15, 2), (250, 0), (15, 1), (15, 2)):
        r.set("relay_hold", hold)
        assert arm(r)
        bump(r)
        assert r.status.bad_releases == bad
        assert r.clear()


# ---------------------------------------------------------------- the wire that sees it


@pytest.mark.parametrize("sense", [1, 2], ids=["0 V", "full scale"])
def test_a_broken_sense_wire_is_refused_before_anything_moves(sense: int) -> None:
    r = Robot(sense=sense)
    assert not arm(r, 5000)
    cause = Hazard.RELAY_UNSEEN if sense == 1 else Hazard.RELAY_STUCK
    assert cause in r.causes and r.distance == 0


@pytest.mark.parametrize("sense", [0, 1, 2], ids=["good", "0 V", "full scale"])
@pytest.mark.parametrize("knob", ["bump_left", "button", "hang_main"])
def test_the_wire_never_changes_how_it_brakes(sense: int, knob: str) -> None:
    def stop(sense: int) -> tuple[float, float]:
        r = Robot().cruise(1000)
        r.set("sense", sense)
        r.run(300)
        assert r.state == State.RUN, "nor does it stop a run by itself"
        at = r.travel
        r.set(knob, 1)
        r.run(400)
        return r.travel - at, r.speed

    # The wire's noise isn't drawn when it's broken, so the last digits may differ.
    assert stop(sense) == pytest.approx(stop(0), abs=0.5)
    assert stop(sense)[1] == 0


@pytest.mark.parametrize("sense", [1, 2], ids=["0 V", "full scale"])
def test_a_wire_that_breaks_while_driving_stops_the_next_arming(sense: int) -> None:
    r = Robot().cruise(200)
    r.set("sense", sense)
    r.run(100)
    bump(r)
    r.clear(ms=2500)
    assert not arm(r, 4000)
    assert r.causes & (Hazard.RELAY_UNSEEN | Hazard.RELAY_STUCK)
    at = r.travel
    r.run(2000)
    assert r.travel == at


def test_one_bad_reading_means_nothing() -> None:
    r = Robot().cruise(200)
    r.set("bump_left", 1)
    r.run(100, step=5)
    r.set("sense", 1)
    r.run(5, step=5)
    r.set("sense", 0)
    r.run(600)
    assert r.causes == Hazard.BUMP_LEFT


@pytest.mark.parametrize("at", range(-10, 60, 5))
def test_one_high_reading_doesnt_look_like_a_release(at: int) -> None:
    """The level it falls away from mustn't come from a single reading."""
    r = Robot().cruise(200)
    for ms in range(-20, 100, 5):
        if ms == 0:
            r.set("bump_left", 1)
        r.set("sense", 2 if ms == at else 0)
        r.run(5, step=5)
    r.run(600)
    assert r.causes == Hazard.BUMP_LEFT and r.status.bad_releases == 0
    assert r.status.release_ms > 240


@pytest.mark.parametrize("at", range(0, 300, 20))
def test_nor_does_one_spoil_the_arming_test(at: int) -> None:
    r = Robot()
    r.run(300)
    r.enable = True
    r.run(at + 20, step=5)
    r.set("sense", 2)
    r.run(5, step=5)
    r.set("sense", 0)
    assert r.run(3000, lambda r: r.state in (State.RUN, State.STOPPED))
    assert r.state == State.RUN, r.causes
