"""One section per promise in head-controller/README.md, judged by what the imaginary
servo did, not by what the program says."""

from dataclasses import replace
from math import cos, radians, sin

import pytest
from neck_sim import NOD, Bench

from robin.neck_test import JOINTS, Plan

STEP = 360 / 4096  # degrees


def steps(degrees: float) -> float:
    return 2048 + degrees / STEP


def assert_limp(b: Bench, why: str) -> None:
    assert b.end["why"] == why and b.end["limp"]
    assert b.get("torque") == 0
    asked = b.get("requests")
    b.write(b"keep\nkeep\n")
    b.step(5000)
    assert b.get("torque") == 0 and b.get("torque_ons") <= 1, "nothing restarts it"
    assert b.get("requests") == asked


# ---------------------------------------------------------------- an ordinary run


@pytest.mark.parametrize("joint", JOINTS)
def test_five_hundred_times_there_and_back(joint: str) -> None:
    low, high, seconds = JOINTS[joint]
    b = Bench()
    result = b.run(Plan(joint, low, high, times=500, seconds=seconds))
    assert result.ok and result.sweeps == 1000
    assert [s["n"] for s in b.sweeps] == list(range(1, 1001))
    assert b.end["lost_records"] == 0 and b.end["silent"] == 0
    assert b.get("low") == pytest.approx(steps(low), abs=25)
    assert b.get("high") == pytest.approx(steps(high), abs=25)
    assert_limp(b, "finished")


def test_by_default_the_head_itself_goes_from_end_to_end() -> None:
    """The rod's length has to come out right with the head at its limits. Formulas from
    HARDWARE.md, "Nod and roll", in mm: nod is + down there, and roll + left."""

    def nod_rod(head: float, servo: float) -> float:
        n, s = radians(head), radians(servo)
        across = 5.5 + 14.5 * cos(s) - 20 * cos(n)
        return (across**2 + (40.5 + 14.5 * sin(s) + 20 * sin(n)) ** 2) ** 0.5

    def roll_rod(head: float, servo: float) -> float:
        r, s = radians(head), radians(servo)
        across = 15.5 + 12.5 * cos(s) - 22 * cos(r)
        return (across**2 + (40.05 + 12.5 * sin(s) - 22 * sin(r)) ** 2) ** 0.5

    down, up, _ = JOINTS["nod"]
    right, left, _ = JOINTS["roll"]
    rods = [
        nod_rod(35, down),
        nod_rod(-35, up),
        roll_rod(-20, right),
        roll_rod(20, left),
    ]
    assert rods == pytest.approx([40.5] * 4, abs=0.02)


def test_centring_a_loose_servo_leaves_it_limp_in_the_middle() -> None:
    b = Bench(pos=steps(-100))
    low, high, seconds = JOINTS["centre"]
    assert b.run(Plan("centre", low, high, times=1, seconds=seconds)).ok
    assert b.get("pos") == pytest.approx(2048, abs=0.5 / STEP)  # half a degree
    assert_limp(b, "finished")


def test_the_record_says_what_was_asked_what_happened_and_why_it_ended() -> None:
    b = Bench()
    b.run()
    assert [r["kind"] for r in b.records] == ["start", "limits", *["sweep"] * 4, "end"]
    start, limits = b.records[:2]
    assert (start["low"], start["high"], start["times"]) == (-35, 35, 2)
    assert start["at"].endswith("+00:00"), "UTC: this repository is public"
    assert (limits["mode"], limits["current"], limits["pwm"]) == (5, 600, 360)
    first = b.sweeps[0]
    assert (first["start_deg"], first["end_deg"]) == pytest.approx((-35, 35), abs=0.1)
    assert 50 < first["peak_ma"] < 540 and 0 < first["peak_error_deg"] < 10


def test_starts_from_where_it_is_slowly() -> None:
    b = Bench(pos=steps(80))
    b.interrupt_at = b.clock() + 1.0
    b.run(Plan("nod", -35, 35, times=1, seconds=2.0))
    assert b.get("on_at") == pytest.approx(steps(80), abs=1)
    assert b.get("first_jump") <= 1, "its first goal is where it already was"


@pytest.mark.parametrize(
    "start,plan",
    [
        (80, Plan("nod", -35, 35, times=1, seconds=2.0)),
        (-120, Plan("turn", 110, 120, times=1, seconds=0.5)),
    ],
)
def test_first_movement_is_at_half_speed_however_far_it_has_to_go(
    start: float, plan: Plan
) -> None:
    b = Bench(pos=steps(start))
    half = (plan.high - plan.low) / plan.seconds / 2
    b.interrupt_at = b.clock() + 0.5 * (abs(start - plan.low) / half) + 0.3
    b.run(plan)
    assert b.sweeps == [] and b.get("pos") != pytest.approx(steps(start), abs=2)
    peak = 1.875 * half / STEP  # easing in and out makes the middle faster
    assert b.get("fastest") < 1.25 * peak


# ---------------------------------------------------------------- limits first


@pytest.mark.parametrize("mode", [0, 1, 3, 4, 5, 16])
def test_sets_the_limits_before_the_torque_whatever_the_servo_was_set_to(
    mode: int,
) -> None:
    """Changing the mode resets the PWM limit, so the order matters."""
    b = Bench(reg11=mode, reg36=885, reg38=1750, reg10=1, reg20=300)
    assert b.run().ok
    assert b.get("unsafe_ms") == 0
    assert b.get("worst_ma") <= 600
    kept = {r: b.get(f"reg{r}") for r in (10, 11, 20, 36, 38)}
    assert kept == {10: 0, 11: 5, 20: 0, 36: 360, 38: 600}


@pytest.mark.parametrize("register", [11, 36, 38, 100, 102])
@pytest.mark.parametrize("how", ["refuse_reg", "ignore_reg"])
def test_never_moves_if_a_limit_does_not_take(register: int, how: str) -> None:
    """Refused aloud, or accepted and quietly not kept."""
    right = {"reg11": 5, "reg36": 360, "reg38": 600, "reg100": 360, "reg102": 600}
    b = Bench(**right)
    b.set(f"reg{register}", 1)
    b.set(how, register)
    b.run()
    assert b.get("torque_ons") == 0
    assert_limp(b, "limits_not_kept")


def test_notices_one_limit_undoing_another_before_switching_on() -> None:
    b = Bench(undo=1)
    assert b.run().ok
    assert b.get("unsafe_ms") == 0


def test_goes_limp_if_switching_on_resets_a_limit() -> None:
    b = Bench(forget_on_torque=1)
    b.run()
    assert abs(b.get("pos") - 2048) < 2
    assert_limp(b, "limits_not_kept")


@pytest.mark.parametrize(
    "knobs,why",
    [
        ({"model": 1190}, "wrong_servo"),
        ({"deaf": 1}, "no_answer"),
        ({"reg70": 0x20}, "servo_error"),
        ({"pos": 2048 + 1600}, "out_of_range"),
        ({"ignore_reg": 116}, "servo_refused"),
    ],
)
def test_will_not_start(knobs: dict[str, float], why: str) -> None:
    b = Bench(**knobs)
    b.run()
    assert b.get("torque_ons") == 0 and b.end["why"] == why and b.sweeps == []


@pytest.mark.parametrize(
    "plan,why",
    [
        (Plan("turn", -131, 120, 1, 4.0), "too_far"),
        (Plan("turn", -120, 131, 1, 4.0), "too_far"),
        (Plan("turn", -120, 120, 1, 2.9), "too_fast"),
        (Plan("nod", 35, -35, 1, 2.0), "bad_angles"),
        (Plan("nod", -35, 35, 0, 2.0), "bad_times"),
        (Plan("nod", -35, 35, 1, 2.0, zero=5000), "bad_id_or_zero"),
    ],
)
def test_refuses_a_plan_outside_its_bounds(plan: Plan, why: str) -> None:
    b = Bench()
    assert b.run(plan).why == f"refused: {why}"
    assert b.get("requests") == 5, "nothing was sent but the first 'go limp'"


@pytest.mark.parametrize(
    "line", ["run 1 -3500 3500 1 2000", "run 1 -3500 3500 1 2000 2048 9", "go", ""]
)
def test_refuses_what_it_does_not_understand(line: str) -> None:
    b = Bench()
    b.write(f"{line}\n".encode())
    b.step(500)
    assert b.read() == b"refused not_understood\n" and b.get("torque_ons") == 0


# ---------------------------------------------------------------- stops, and goes limp


def test_held_at_the_current_limit_for_a_second() -> None:
    """NOD's movements are so quick that each pushes for less than a second. The next
    one must not rescue it."""
    b = Bench(wall_high=steps(10))
    b.run()
    assert b.get("worst_ma") <= 600 and b.sweeps == []
    assert_limp(b, "held")


def test_a_joint_that_binds_near_the_end_shows_in_the_record() -> None:
    b = Bench(wall_high=steps(30))
    b.run()
    assert [round(s["short_by_deg"]) for s in b.sweeps] == [5, 0, 5, 0]


def test_a_short_hold_is_forgiven() -> None:
    b = Bench()
    b.later(3.3, load=500)  # halfway through the first movement up
    b.later(4.0, load=0)
    assert b.run(Plan("nod", -35, 35, times=2, seconds=2.0)).ok
    assert max(s["peak_ma"] for s in b.sweeps) >= 540, "it did reach the limit"


def test_astray_for_a_second_without_reaching_the_current_limit() -> None:
    b = Bench(gain=1, load=250)
    b.run()
    assert b.get("worst_ma") < 540
    assert_limp(b, "astray")


def test_an_error_from_the_servo() -> None:
    b = Bench()
    b.later(2.0, shutdown_now=1)
    b.run()
    assert b.end["hardware"] == 0x20, "and it says which"
    assert_limp(b, "servo_error")


def test_ctrl_c() -> None:
    b = Bench()
    start = b.clock()
    b.interrupt_at = start + 2.0
    b.run()
    assert b.clock() < start + 2.2, "at once"
    assert_limp(b, "asked")


def test_the_mac_going_quiet() -> None:
    """A crash, a closed laptop or a pulled lead: no 'stop' ever arrives."""
    b = Bench()
    b.write(NOD.command())
    for _ in range(20):
        b.write(b"keep\n")
        b.step(100)
    assert b.get("torque") == 1
    b.step(560)
    assert b.get("torque") == 0
    assert b"end host_silent" in b.read()


def test_losing_touch_with_the_servo() -> None:
    """It can't be told to go limp, so its own watchdog has to stop it. That only holds:
    the person is told to cut the power, and it goes limp if it's ever heard again."""
    b = Bench()
    b.later(2.0, deaf=1)
    b.later(6.0, deaf=0)
    result = b.run()
    assert result.why == "lost_contact"
    assert not b.end["limp"] and any("CUT ITS POWER" in s for s in b.said)
    assert result.limp and b.get("torque") == 0


def test_never_drives_blind() -> None:
    """Short answers get through but readings don't, so nothing can be judged."""
    b = Bench()
    b.later(2.0, mumbles=1)
    b.run()
    assert b.clock() < 2.6
    assert_limp(b, "lost_contact")


def test_the_wrong_id_does_not_lock_the_board() -> None:
    b = Bench()
    assert b.run(replace(NOD, servo=2)).why == "no_answer"
    assert any("--servo" in s for s in b.said)
    b.step(200)
    assert b.run().ok


def test_a_servo_that_will_not_let_go_is_never_called_limp() -> None:
    b = Bench(ignore_torque_off=1)
    b.interrupt_at = b.clock() + 2.0
    result = b.run()
    assert b.get("torque") == 1 and not result.limp and not result.ok
    b.write(NOD.command())
    b.step(500)
    assert b"refused busy" in b.read()


def test_the_board_crashing() -> None:
    """The servo's watchdog stops it within a quarter of a second, still holding. When
    the board comes back, the first thing it says is 'go limp'."""
    b = Bench()
    b.later(2.0, board_dead=1)
    assert b.run().why == "lost_board"
    assert any("CUT THE SERVO'S POWER" in s for s in b.said), "it's still holding"
    where = b.get("pos")
    b.step(1000)
    assert b.get("torque") == 1 and b.get("pos") == pytest.approx(where, abs=2)
    assert b.get("reg98") == 0xFF, "the servo's watchdog tripped"
    b.set("restart_board", 1)
    b.step(150)
    assert b.get("torque") == 0
    b.step(100)
    assert b.run().ok, "and a person can start it again"


# ---------------------------------------------------------------- the one-wire bus


def test_counts_garbled_answers_and_carries_on() -> None:
    b = Bench(garble=0.0005)
    result = b.run(Plan("nod", -35, 35, times=50, seconds=2.0))
    assert result.ok
    assert b.end["garbled"] > 10 and b.end["silent"] > 10
    assert b.sweeps[-1]["failed_requests"] == pytest.approx(b.end["silent"], abs=5)


@pytest.mark.parametrize("echo", [0, 1])
def test_says_whether_it_can_hear_itself(echo: int) -> None:
    """If it can't, and no servo answers either, suspect the wiring first."""
    b = Bench(echo=echo, deaf=1)
    b.run()
    assert b.end["why"] == "no_answer" and b.end["heard_self"] == echo
