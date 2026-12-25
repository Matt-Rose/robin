"""One section per rule in safety-controller/README.md. Every stop is judged by the
wheels and the relay's contact in the simulated world, not by the controller's word."""

import math
import random

import pytest
from safety_sim import Robot, cfg

from robin.safety_link import Hazard, Limit, State


def assert_stops(r: Robot, cause: Hazard, within: int = 60, still: int = 450) -> None:
    """Brakes within `within` ms, and the relay opens only once the wheels are still."""
    took = r.run_to_stop(within, step=1)
    assert took is not None, f"still {r.state} after {within} ms"
    assert cause in r.causes
    r.run(12, step=1)
    assert r.braking, "both motors should have heard the brake"
    assert r.contact, "relay must not open before the brake has worked"
    r.run(still)
    assert r.speed == 0
    assert not r.contact, "relay should have opened"


# ---------------------------------------------------------------- normal running


def test_parks_with_motors_unpowered() -> None:
    r = Robot()
    r.run(1000)
    assert r.state == State.PARKED and not r.contact


def test_drives_when_asked_and_reports_it() -> None:
    r = Robot().cruise(200)
    assert r.state == State.RUN and r.contact
    assert r.speed == pytest.approx(200, abs=8)
    assert r.status.measured[0] == pytest.approx(200, abs=8)
    assert r.status.measured[1] == pytest.approx(200, abs=8)


def test_odometer_matches_distance() -> None:
    r = Robot().cruise(200, 100, ms=5000)
    assert min(r.status.odometer) > 0
    left, right = (t / 32768 * 2 * 3.14159 * 50.35 for t in r.status.odometer)
    assert (left + right) / 2 == pytest.approx(r.travel, rel=0.02)
    assert left > 1.8 * right


def test_disabling_brakes_and_parks() -> None:
    r = Robot().cruise(200)
    r.enable = False
    r.run(600)
    assert r.state == State.PARKED and r.speed == 0 and not r.contact


def test_never_starts_on_a_leftover_speed() -> None:
    r = Robot()
    r.run(300)
    r.drive(300)
    r.enable = True
    r.run(4000)
    assert r.distance == 0
    r.drive(0)
    r.run(100)
    r.drive(300)
    r.run(1000)
    assert r.speed > 100


# ---------------------------------------------------------------- drop


@pytest.mark.parametrize("angle", [-80, -60, -30, 0, 30, 60, 80])
def test_stops_at_an_edge_ahead(angle: float) -> None:
    a = math.radians(angle)
    r = Robot(edge_on=1, edge_nx=math.cos(a), edge_ny=math.sin(a), edge_d=700).cruise(
        1000, ms=0
    )
    assert r.run_to_stop(20000) is not None
    assert r.causes & Hazard(0xFF)
    r.run(1000)
    # At a glancing angle the outer sensor is only 8.5 mm further out than the wheel.
    assert r.speed == 0 and r.overrun < (-20 if abs(angle) < 45 else -5), r.overrun


@pytest.mark.parametrize("caster_angle", [3.14159, 2.0, -2.0, 0.1])
def test_stops_at_an_edge_behind(caster_angle: float) -> None:
    r = Robot(edge_on=1, edge_nx=-1, edge_d=700, caster_angle=caster_angle).cruise(
        -1000, ms=0
    )
    assert r.run_to_stop(20000) is not None
    r.run(1000)
    assert r.speed == 0 and r.overrun < 0


@pytest.mark.parametrize("drop", [180, 2000])
@pytest.mark.parametrize("near", [4, 12, 50, 100])
def test_stops_at_an_edge_just_behind(near: float, drop: float) -> None:
    """After driving forwards the caster still trails behind its swivel, which is as far
    back as it reaches. From further away it swings round first, and hides this."""
    r = Robot(edge_on=1, edge_nx=-1, edge_d=near - cfg("tail_x"), edge_drop=drop)
    r.cruise(-1000, ms=0)
    assert r.run_to_stop(3000) is not None
    r.run(700)
    assert r.speed == 0 and r.caster_overrun < 0, r.caster_overrun


def test_edge_without_the_depth_sensors_help() -> None:
    """The drop sensors must be enough alone, at full speed."""
    r = Robot(cfg_depth_fitted=0, edge_on=1, edge_d=1200).cruise(1000, ms=0)
    assert r.run_to_stop(20000) is not None
    r.run(1000)
    assert r.overrun < 0


@pytest.mark.parametrize("direction,knob,at", [(1, "front_x", 75), (-1, "tail_x", 340)])
def test_the_simulator_reads_where_the_sensors_are(
    direction: int, knob: str, at: float
) -> None:
    """So that moving one in config.hpp moves it here (decisions.md 10)."""

    def stops_at(x: float) -> float:
        r = Robot(
            **{f"cfg_{knob}": direction * x},
            cfg_depth_fitted=0,
            edge_on=1,
            edge_nx=direction,
            edge_d=900,
        ).cruise(direction * 1000, ms=0)
        assert r.run_to_stop(20000) is not None
        r.run(1000)
        return direction * r.x

    # Within how far it goes between two readings.
    assert stops_at(at) - stops_at(at + 40) == pytest.approx(40, abs=9)


def test_floor_that_returns_nothing_is_a_drop() -> None:
    r = Robot(dark_from=900).cruise(1000, ms=0)
    assert r.run_to_stop(20000) is not None
    assert r.causes & Hazard(0xFF)


def test_one_missed_reading_is_not_a_drop() -> None:
    r = Robot().cruise(200)
    r.set("blind_floor", 0)
    r.run(20)
    r.set("blind_floor", -1)
    r.run(500)
    assert r.state == State.RUN


@pytest.mark.parametrize("height", [5, 10, 15])
def test_crosses_a_rug_both_ways(height: int) -> None:
    r = Robot(rug_on=1, rug_x0=500, rug_x1=1300, rug_h=height, noise=2.5).cruise(
        1000, ms=9000
    )
    assert r.state == State.RUN and r.x > 1900, (r.state, r.causes, r.x)
    r.drive(-1000)
    r.run(30000)
    assert r.state == State.RUN and r.x < 200, (r.state, r.causes, r.x)


# ---------------------------------------------------------------- bump, button, charger


@pytest.mark.parametrize(
    "knob,cause",
    [
        ("bump_left", Hazard.BUMP_LEFT),
        ("bump_right", Hazard.BUMP_RIGHT),
        ("button", Hazard.STOP_BUTTON),
        ("charger", Hazard.CHARGER),
    ],
)
def test_switches_stop_it(knob: str, cause: Hazard) -> None:
    r = Robot().cruise(1000)
    r.set(knob, 1)
    assert_stops(r, cause, within=10)


def test_running_into_something_the_depth_sensors_missed() -> None:
    r = Robot(wall_on=1, wall_x=900, wall_unseen=1).cruise(1000, ms=0)
    assert r.run_to_stop(9000) is not None
    r.run(600)
    assert r.speed == 0
    # The bumper only travels 5.5 mm, so the frame takes the rest. Known, see README.
    assert r.hit < 40


@pytest.mark.parametrize("knob", ["button", "charger"])
def test_relay_opens_for_button_and_charger_even_with_the_code_hung(knob: str) -> None:
    r = Robot(watchdog=0).cruise(1000)
    r.set("hang_main", 1)
    r.set(knob, 1)
    r.run(300)
    assert not r.contact


@pytest.mark.parametrize("knob", ["button", "charger"])
def test_cannot_be_cleared_while_still_pressed(knob: str) -> None:
    r = Robot().cruise(200)
    r.set(knob, 1)
    r.run(1000)
    assert not r.clear()
    r.set(knob, 0)
    r.run(100)
    assert r.state == State.STOPPED, "releasing it must not restart anything"
    assert r.clear()


@pytest.mark.parametrize("knob", ["button", "charger", "bump_left"])
def test_will_not_arm_with_a_hazard_present(knob: str) -> None:
    r = Robot(**{knob: 1})
    r.run(300)
    r.enable = True
    r.run(1500)
    assert r.state == State.STOPPED and not r.contact and r.distance == 0


# ---------------------------------------------------------------- link to the Pi


def test_silence_from_the_pi_stops_it() -> None:
    r = Robot().cruise(1000)
    r.pi_alive = False
    assert_stops(r, Hazard.LINK_LOST, within=int(cfg("link_timeout")) + 30)


def test_same_message_over_and_over_counts_as_silence() -> None:
    r = Robot().cruise(200)
    frozen = r.pi.command(200, 200)
    r.pi_alive = False
    for _ in range(40):
        r.feed(frozen)
        r.run(10)
    assert r.state == State.STOPPED and Hazard.LINK_LOST in r.causes


def test_rubbish_on_the_link_counts_as_silence() -> None:
    rnd = random.Random(1)
    r = Robot().cruise(200)
    r.pi_alive = False
    for _ in range(40):
        good = bytearray(r.pi.command(200, 200))
        good[rnd.randrange(len(good) - 1)] ^= rnd.randrange(1, 256)
        r.feed(bytes(good) + rnd.randbytes(30))
        r.run(10)
    assert r.state == State.STOPPED and Hazard.LINK_LOST in r.causes


def test_does_not_resume_when_the_link_returns() -> None:
    r = Robot().cruise(200)
    r.pi_alive = False
    r.run(1000)
    r.pi_alive = True
    r.set("distance", 0)
    r.run(3000)
    assert r.state == State.STOPPED and r.distance == 0


# ---------------------------------------------------------------- sensors going silent


@pytest.mark.parametrize("which", range(8))
def test_each_drop_sensor_going_silent(which: int) -> None:
    r = Robot().cruise(200)
    r.set("dead_floor", which)
    assert_stops(r, Hazard.FLOOR_SILENT, within=170)


@pytest.mark.parametrize("which", range(2))
def test_each_depth_sensor_going_silent(which: int) -> None:
    r = Robot().cruise(200)
    r.set("dead_depth", which)
    assert_stops(r, Hazard.DEPTH_SILENT, within=350)


def test_sensor_core_crashing() -> None:
    r = Robot().cruise(1000)
    r.set("hang_sensors", 1)
    assert_stops(r, Hazard.FLOOR_SILENT, within=130)


def test_will_not_arm_before_the_sensors_have_spoken() -> None:
    r = Robot(hang_sensors=1)
    r.run(300)
    r.enable = True
    r.run(2000)
    assert not r.contact and Hazard.FLOOR_SILENT in r.causes


# ---------------------------------------------------------------- motors


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_motor_that_stops_answering(side: str) -> None:
    """The deaf one keeps its last speed until the relay opens, then coasts."""
    r = Robot().cruise(1000)
    r.set(f"cut_rs485_{side}", 1)
    r.set("distance", 0)
    assert r.run_to_stop(150, step=1) is not None
    assert Hazard.MOTOR_SILENT in r.causes
    r.run(300)
    assert not r.contact
    r.run(3000)
    assert r.speed == 0


def test_a_motor_that_never_answers() -> None:
    r = Robot(cut_rs485_right=1)
    r.run(300)
    r.enable = True
    r.run(3000)
    assert (
        r.state == State.STOPPED and Hazard.MOTOR_SILENT in r.causes and not r.contact
    )


@pytest.mark.parametrize("bit", range(5))
def test_a_motor_reporting_a_fault(bit: int) -> None:
    r = Robot().cruise(200)
    r.set("motor_error", 1 << bit)
    assert_stops(r, Hazard.MOTOR_FAULT)


def test_refuses_a_motor_not_in_speed_loop() -> None:
    """The brake command only works in speed loop."""
    r = Robot(motor_mode=1)
    r.run(300)
    r.enable = True
    r.run(2500)
    assert r.state == State.STOPPED and Hazard.MOTOR_FAULT in r.causes


def test_a_motor_that_answers_but_ignores_commands() -> None:
    r = Robot().cruise(1000)
    r.set("motor_deaf", 1)
    r.drive(0)
    assert r.run_to_stop(700) is not None
    assert Hazard.RUNAWAY in r.causes
    r.run(300)
    assert not r.contact


def test_occasional_rs485_errors_do_not_stop_it() -> None:
    r = Robot(rs485_noise=0.01).cruise(200, ms=20000)
    assert r.state == State.RUN


def test_welded_relay_is_noticed() -> None:
    r = Robot().cruise(200)
    r.set("relay_welded", 1)
    r.enable = False
    r.run(2500)
    assert r.speed == 0 and Hazard.RELAY_STUCK in r.hazards
    r.enable = True
    r.run(500)
    assert r.state == State.STOPPED and not r.clear()


# ---------------------------------------------------------------- crashes


@pytest.mark.parametrize("pin", [1, 2, 3], ids=["frozen", "stuck high", "stuck low"])
def test_crash_without_watchdog_still_opens_the_relay(pin: int) -> None:
    r = Robot(watchdog=0).cruise(1000)
    r.set("hang_main", pin)
    # Stuck high, the pump takes longer to let go: up to 270 ms (HARDWARE.md).
    r.run(600 if pin == 2 else 350)
    assert not r.contact
    r.run(3000)
    assert r.speed == 0


def test_crash_with_watchdog_brakes_before_the_relay_opens() -> None:
    r = Robot().cruise(1000)
    r.set("distance", 0)
    r.set("hang_main", 1)
    r.run(100)
    assert r.resets == 1 and r.braking and r.contact
    r.run(400)
    assert r.speed == 0 and not r.contact
    assert r.distance < 65
    assert r.state == State.STOPPED and Hazard.WATCHDOG in r.causes


def test_watchdog_reset_needs_acknowledging() -> None:
    r = Robot().cruise(200)
    r.set("hang_main", 1)
    r.run(3000)
    assert (
        r.distance > 0 and r.state == State.STOPPED and not r.clear()
    )  # sensors still starting
    r.run(5000)
    assert r.clear()


def test_a_late_loop_stops_it() -> None:
    r = Robot().cruise(200)
    r.set("stall_ms", 35)
    r.run(50)
    assert r.state == State.STOPPED and Hazard.LOOP_LATE in r.causes and r.resets == 0


# ---------------------------------------------------------------- speed limits


@pytest.mark.parametrize(
    "left,right", [(1000, 1000), (32000, 32000), (1000, 0), (300, 600), (-50, 900)]
)
def test_no_wheel_exceeds_the_forward_limit(left: int, right: int) -> None:
    r = Robot().cruise(left, right, ms=0)
    top = 0
    for _ in range(300):
        r.run(10)
        top = max(top, r.speed)
    assert 100 < top <= cfg("v_forward") + 3
    assert Limit.SPEED in r.status.limits


def test_reverse_and_turning_limits() -> None:
    r = Robot().cruise(-1000)
    assert r.speed <= cfg("v_reverse") + 3
    r.drive(-1000, 1000)
    r.run(1500)
    assert 190 < r.speed <= 206  # 1 rad/s


def test_limits_keep_the_shape_of_the_path() -> None:
    r = Robot().cruise(500, 1000)
    assert r.wheels[0] / r.wheels[1] == pytest.approx(0.5, abs=0.03)


def test_slows_before_an_edge_it_can_see() -> None:
    r = Robot(edge_on=1, edge_d=1500).cruise(1000, ms=0)
    r.run_to_stop(20000, step=1)
    assert r.speed <= cfg("v_creep") + 5


def test_stops_short_of_a_wall_and_can_leave() -> None:
    r = Robot(wall_on=1, wall_x=1000).cruise(1000, ms=8000)
    assert r.state == State.RUN and r.hit == 0
    assert 1000 - 88 - 90 < r.x < 1000 - 88 - 20
    r.drive(-100)  # the bumper's corners swing 164 mm further out than its face
    r.run(2500)
    before = r.heading
    r.drive(-200, 200)
    r.run(1500)
    assert r.state == State.RUN and r.heading - before > 0.3 and r.hit == 0


@pytest.mark.parametrize("width", [20, 60, 150])
@pytest.mark.parametrize("side", [-40, 0, 40])
def test_stops_short_of_a_post_in_the_middle(width: int, side: int) -> None:
    r = Robot(post_on=1, post_x=1000, post_y=side, post_w=width)
    r.cruise(1000, ms=8000)
    assert r.state == State.RUN and r.hit == 0
    assert 20 < 1000 - width / 2 - 88 - r.x < 90


@pytest.mark.parametrize(
    "side,switch", [(200, Hazard.BUMP_LEFT), (-200, Hazard.BUMP_RIGHT)]
)
def test_known_gap_a_post_near_the_bumpers_end_is_only_felt(
    side: int, switch: Hazard
) -> None:
    """The depth sensors see it from further back, and forget it once it leaves their
    view. Known gap 5 in the README; the proposal is in work order 03."""
    r = Robot(post_on=1, post_x=1000, post_y=side).cruise(1000, ms=0)
    assert r.run_to_stop() and r.causes == switch
    assert 0 < r.hit < 30


def test_a_post_beside_the_bumper_is_missed() -> None:
    r = Robot(post_on=1, post_x=1000, post_y=275).cruise(1000, ms=8000)
    assert r.x > 1100 and r.hit == 0 and r.state == State.RUN


# ---------------------------------------------------------------- getting away


def edge_stop() -> Robot:
    r = Robot(edge_on=1, edge_d=700).cruise(1000, ms=0)
    assert r.run_to_stop(20000) is not None
    r.run(700)
    return r


def test_retreat_from_an_edge() -> None:
    r = edge_stop()
    at = r.x
    assert r.clear()
    r.start()
    assert r.tolerated & Hazard(0xF)
    r.drive(300)  # forwards: refused
    r.run(1000)
    assert abs(r.x - at) < 1
    r.drive(-300, 300)  # turning: refused
    r.run(1000)
    assert abs(r.heading) < 0.01
    r.drive(-300)  # back: slowly
    r.run(300, step=1)
    assert 0 < r.speed <= cfg("v_recover") + 3
    r.run(2500)
    assert not r.tolerated and r.x < at - 60
    r.drive(-300, 300)  # free again
    r.run(1000)
    assert abs(r.heading) > 0.2 and r.overrun < 0


def test_cannot_go_back_over_the_edge_after_retreating() -> None:
    r = edge_stop()
    for _ in range(5):
        assert r.clear()
        r.start()
        r.drive(-300)
        r.run(2500)
        r.drive(1000)
        assert r.run_to_stop(9000) is not None
        r.run(700)
    assert r.overrun < 0


@pytest.mark.parametrize("wrong", ["nothing", "number", "enabled", "moving"])
def test_clearing_needs_the_right_number_with_everything_at_rest(wrong: str) -> None:
    r = edge_stop()
    r.drive(100 if wrong == "moving" else 0)
    r.enable = wrong == "enabled"
    r.ack = r.status.stop_id + (wrong == "number")
    r.run(1000)
    assert (r.state == State.STOPPED) == (wrong != "nothing")


def test_clearing_waits_for_the_relay_to_open() -> None:
    r = Robot().cruise(200)
    r.set("bump_left", 1)
    r.run(30)
    r.set("bump_left", 0)
    r.enable = False
    r.drive(0)
    r.ack = r.status.stop_id
    while r.state == State.STOPPED:
        r.run(10)
    assert not r.contact


def test_a_new_reason_cancels_an_old_acknowledgement() -> None:
    r = edge_stop()
    old = r.status.stop_id
    r.set("button", 1)
    r.run(100)
    r.set("button", 0)
    r.run(100)
    r.drive(0)
    r.enable, r.ack = False, old
    r.run(1000)
    assert r.state == State.STOPPED and Hazard.STOP_BUTTON in r.causes
    r.ack = r.status.stop_id
    r.run(100)
    assert r.state == State.PARKED


def test_a_jammed_bumper_only_buys_300_mm() -> None:
    r = Robot().cruise(200)
    r.set("bump_left", 1)
    r.run(1000)
    assert r.clear()
    r.start()
    at = r.x
    r.drive(-300)
    assert r.run_to_stop(10000) is not None
    assert Hazard.RECOVERY_SPENT in r.causes
    r.run(500)
    assert at - r.x == pytest.approx(cfg("recover_mm"), abs=20)


def test_drops_in_front_and_behind_leave_no_way_out() -> None:
    r = Robot().cruise(200)
    r.set("blind_floor", 0)
    r.run(1000)
    assert r.clear()
    r.start()
    r.set("edge_on", 1)
    r.set("edge_nx", -1)
    r.set("edge_d", 250 - r.x)
    r.run(1500)
    assert r.clear()
    r.start()
    at = r.x
    for speed in (-300, 300):
        r.drive(speed)
        r.run(1000)
    assert abs(r.x - at) < 1


# ---------------------------------------------------------------- the Pi overruling


def test_overruling_a_bump_allows_any_direction_slowly() -> None:
    r = Robot().cruise(200)
    r.set("bump_left", 1)
    r.run(1000)
    assert r.clear(overrule=True)
    r.start()
    at, before = r.x, r.heading
    r.drive(1000)
    r.run(1000)
    assert r.x - at > 50 and r.speed <= cfg("v_recover") + 3
    r.drive(-1000, 1000)
    r.run(1000)
    assert r.heading - before > 0.2 and r.speed <= cfg("v_recover") + 3
    assert Limit.OVERRULED in r.status.limits


def test_overruling_a_false_drop_crosses_a_dark_patch() -> None:
    """The case it's for: a front sensor can't read the floor, and nothing is wrong."""
    r = Robot().cruise(200)
    r.set("blind_floor", 0)
    r.run(1000)
    assert r.clear(overrule=True)
    r.start()
    at = r.x
    r.drive(1000)
    r.run(2000)
    assert r.x - at > 100
    r.set("blind_floor", -1)
    r.run(1000)
    assert not r.tolerated and r.speed > 200, (
        "back to normal once the sensor reads again"
    )


def test_overruling_one_sensor_leaves_the_others_working() -> None:
    r = Robot(cfg_depth_fitted=0, edge_on=1, edge_d=1500).cruise(200)
    r.set("blind_floor", 0)
    r.run(1000)
    r.set("edge_d", r.x + 200)
    assert r.clear(overrule=True)
    r.start()
    r.drive(1000)
    assert r.run_to_stop(4000) is not None
    r.run(700)
    assert r.causes & Hazard(0b1110) and r.overrun < -40


@pytest.mark.parametrize("knob", ["button", "charger"])
def test_button_and_charger_cannot_be_overruled(knob: str) -> None:
    r = Robot().cruise(200)
    r.set(knob, 1)
    r.run(1000)
    assert not r.clear(overrule=True)


def test_overruling_does_not_outlive_its_acknowledgement() -> None:
    r = Robot().cruise(200)
    r.set("bump_left", 1)
    r.run(1000)
    assert r.clear(overrule=True)
    r.start()
    r.drive(1000)
    assert r.run_to_stop(9000) is not None
    assert Hazard.RECOVERY_SPENT in r.causes
    r.run(700)
    assert r.clear()  # an ordinary acknowledgement this time
    r.start()
    at = r.x
    r.drive(1000)
    r.run(1000)
    assert abs(r.x - at) < 1


def test_overruling_a_real_edge_goes_over_it() -> None:
    """KNOWN AND DELIBERATE (owner's decision, 22 Dec 2026): the Pi has the last word on
    drops. So nobody should take the edge tests above as an absolute promise."""
    r = edge_stop()
    assert r.clear(overrule=True)
    r.start()
    r.drive(1000)
    r.run(3000)
    assert r.wheel_overrun > 0


# ---------------------------------------------------------------- odds and ends


def test_clock_wrapping_after_49_days() -> None:
    r = Robot(clock0=2**32 - 3000).cruise(200, ms=8000)
    assert r.state == State.RUN and r.speed > 150


def test_a_dead_sensor_never_looks_fresh_again() -> None:
    """Ages must saturate rather than wrap, for a robot that's left on for months."""
    r = Robot().cruise(200)
    r.set("dead_floor", 1)
    r.run(500)
    for _ in range(3):
        r.set("clock0", 2**31)  # jump the clock by 24 days at a time
        r.run(200)
        r.set("clock0", 0)
        r.run(200)
    assert Hazard.FLOOR_SILENT in r.hazards
