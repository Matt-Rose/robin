"""The neck and eyebrows. Judged by what the imaginary servos were told and did, never
by the board's own report, except where the report is what's being tested."""

import random
from collections.abc import Callable
from dataclasses import replace
from math import cos, pi as PI, sin

import pytest
from head_sim import LIB, Pi, cfg

from robin.head_link import Cause, Command, Joint, Sign, State

NAMES = ("nod", "roll", "turn")
LEVEL = Command(hold=True, angle=(0, 0, 0), speed=(60, 60, 60))
UP = Command(hold=True, angle=(14, 0, 0), speed=(60, 60, 60))  # balanced: no load
HELD = {Joint.HOLDING, Joint.MOVING}
RELEASED = 125  # ms: three readings 25 ms apart, and the time to say "let go"


# ---- hardware's geometry, worked out here by trial and not by the board's algebra ----


def nod_gap(n: float, r: float, s: float) -> float:
    """HARDWARE.md's first equation. Down is positive, radians."""
    return (
        (5.5 + 14.5 * cos(s) - 20 * cos(n)) ** 2
        + (20 * sin(n) * sin(r)) ** 2
        + (40.5 + 14.5 * sin(s) + 20 * sin(n) * cos(r)) ** 2
        - 40.5**2
    )


def roll_gap(r: float, s: float) -> float:
    return (
        (15.5 + 12.5 * cos(s) - 22 * cos(r)) ** 2
        + (40.05 + 12.5 * sin(s) - 22 * sin(r)) ** 2
        - 40.5**2
    )


def head_angles(nod_servo: float, roll_servo: float) -> tuple[float, float]:
    """The true head angles, up and left positive, for these servo angles. Degrees."""

    def solve(gap: Callable[[float, float], float], s: float) -> float:
        low, high = -50 * PI / 180, 50 * PI / 180
        rising = gap(high, s) > gap(low, s)
        for _ in range(40):
            middle = (low + high) / 2
            if (gap(middle, s) > 0) == rising:
                high = middle
            else:
                low = middle
        return low

    r = solve(roll_gap, roll_servo * PI / 180)
    n = solve(lambda n, s: nod_gap(n, r, s), nod_servo * PI / 180)
    return -n * 180 / PI, r * 180 / PI


TABLE_NOD = {
    **{-35: -52.6, -30: -43.7, -20: -28.2, -10: -13.9, 0: 0.0},
    **{10: 13.9, 20: 28.1, 30: 43.5, 35: 52.0},
}
TABLE_ROLL = {-20: -36.2, -15: -26.7, -10: -17.6, 0: 0.0, 10: 18.0, 15: 27.6, 20: 38.0}


def test_the_curves_match_hardwares_table_both_ways() -> None:
    for head, servo in TABLE_NOD.items():
        assert LIB.linkage(0, head, 0) == pytest.approx(servo, abs=0.06)
        assert LIB.linkage(2, servo, 0) == pytest.approx(head, abs=0.06)
    for head, servo in TABLE_ROLL.items():
        assert LIB.linkage(1, head, 0) == pytest.approx(servo, abs=0.06)
        assert LIB.linkage(3, servo, 0) == pytest.approx(head, abs=0.06)


def test_roll_changes_what_nod_needs() -> None:
    for down in (-35, 35):
        less = abs(LIB.linkage(0, down, 0)) - abs(LIB.linkage(0, down, 20))
        assert 3 <= less <= 5.2  # "3 to 5", HARDWARE.md
    for nod in range(-35, 36, 5):
        for roll in range(-20, 21, 5):
            nod_servo, roll_servo = LIB.linkage(0, nod, roll), LIB.linkage(1, roll, 0)
            assert head_angles(nod_servo, roll_servo) == pytest.approx(
                (nod, roll), abs=0.01
            )
            assert LIB.linkage(2, nod_servo, roll) == pytest.approx(nod, abs=0.01)


# ---- helpers ----


class Neck(Pi):
    def joints(self) -> tuple[Joint, ...]:
        assert self.link.status
        return self.link.status.joints

    def cause(self) -> Cause:
        assert self.link.status
        return self.link.status.causes

    def event(self) -> int:
        assert self.link.status
        return self.link.status.event

    def servo(self, name: str) -> float:
        return self.head.get(f"{name}_degrees")

    def true(self) -> tuple[float, float, float]:
        return (*head_angles(self.servo("nod"), self.servo("roll")), self.servo("turn"))

    def torque(self) -> list[int]:
        return [int(self.head.get(f"{n}_torque")) for n in NAMES]

    def well(self) -> None:
        """What must hold at the end of any test."""
        assert self.head.get("collisions") == 0
        for n in NAMES:
            assert self.head.get(f"{n}_unsafe_ms") == 0


def held(command: Command = UP, knobs: dict[str, float] | None = None) -> Neck:
    """A head that has taken hold and reached `command`."""
    neck = Neck(**(knobs or {}))
    neck.show(command, 4000)
    assert set(neck.joints()) == {Joint.HOLDING}
    return neck


# ---- taking hold ----


def test_nothing_moves_until_the_pi_asks() -> None:
    neck = Neck(weight=0)
    neck.show(Command(), 2000)
    assert neck.torque() == [0, 0, 0]
    assert set(neck.joints()) == {Joint.LIMP}
    assert all(neck.head.get(f"{n}_torque_ons") == 0 for n in NAMES)
    neck.well()


def test_it_takes_hold_where_it_is() -> None:
    neck = Neck(weight=0, nod_pos=1900, roll_pos=2200, turn_pos=1200)
    before = neck.true()
    still = replace(LEVEL, speed=(0, 0, 0))
    neck.show(still, 3000)
    assert neck.torque() == [1, 1, 1]
    assert neck.true() == pytest.approx(before, abs=0.3)
    assert all(neck.head.get(f"{n}_first_jump") <= 2 for n in NAMES)
    neck.well()


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("register", [11, 36, 38])
def test_no_torque_without_every_limit(name: str, register: int) -> None:
    neck = Neck(weight=0, **{f"{name}_ignore_reg": register})
    neck.show(LEVEL, 4000)
    assert neck.head.get(f"{name}_torque_ons") == 0
    assert neck.cause() == Cause[f"LIMIT_{name.upper()}"]
    assert sum(neck.torque()) == 2, "the other two aren't affected"
    neck.well()


def test_limits_forgotten_on_switching_on_are_noticed() -> None:
    neck = Neck(weight=0, turn_forget_on_torque=1)
    for _ in neck.watch(LEVEL, 3000):
        assert neck.link.status is None or neck.joints()[2] not in HELD
    assert neck.torque() == [1, 1, 0] and neck.cause() == Cause.LIMIT_TURN


def test_the_wrong_servo_is_refused() -> None:
    neck = Neck(weight=0, roll_model=1190)
    neck.show(LEVEL, 3000)
    assert neck.torque() == [1, 0, 1] and neck.cause() == Cause.ERROR_ROLL


def test_with_neither_flag_the_neck_is_left_as_it_is() -> None:
    neck = held(replace(UP, angle=(14, 10, 50)))
    before = neck.true()
    neck.show(Command(angle=(0, 0, -50)), 2000)
    assert neck.torque() == [1, 1, 1]
    assert neck.true() == pytest.approx(before, abs=0.5)


# ---- where it goes, and how fast ----


def test_it_goes_where_it_is_told() -> None:
    neck = Neck(weight=0)
    for angle in [(-35, 20, 120), (35, -20, -120), (-35, -20, 0), (20, 7, 33)]:
        neck.show(replace(LEVEL, angle=angle), 5000)
        assert neck.true() == pytest.approx(angle, abs=0.6)
        assert neck.link.status
        assert neck.link.status.angle == pytest.approx(angle, abs=0.6)
        assert not neck.link.status.clipped
    neck.well()


def test_too_far_is_clipped_and_reported() -> None:
    neck = Neck(weight=0)
    neck.show(replace(LEVEL, angle=(60, -60, 200)), 5000)
    assert neck.true() == pytest.approx((35, -20, 120), abs=0.6)
    assert neck.link.status and neck.link.status.clipped


@pytest.mark.parametrize("asked,most", [(500, 80), (80, 80), (20, 20)])
def test_no_joint_goes_faster_than_it_may(asked: float, most: float) -> None:
    neck = Neck(weight=0, seed=3)
    neck.show(LEVEL, 3000)
    rnd = random.Random(int(asked))
    was, fastest = neck.true(), [0.0] * 3
    for _ in range(25):
        angle = (rnd.uniform(-35, 35), rnd.uniform(-20, 20), rnd.uniform(-120, 120))
        c = Command(hold=True, angle=angle, speed=(asked, asked, asked))
        for i, _ in enumerate(neck.watch(c, rnd.choice([200, 600, 1500]))):
            if i % 10 != 9:
                continue
            now = neck.true()  # over 100 ms, so that the servo's own jitter is lost
            fastest = [
                max(f, abs(a - b) / 0.1)
                for f, a, b in zip(fastest, now, was, strict=True)
            ]
            was = now
    assert max(fastest) <= most * 1.12
    assert fastest[2] >= most * 0.8, "it never tried"
    assert neck.link.status and neck.link.status.clipped == (asked > 80)


def test_it_can_change_its_mind_without_a_jerk() -> None:
    neck = Neck(weight=0)
    neck.show(LEVEL, 3000)
    speeds = [0.0]
    for angle, ms in ((100, 700), (-100, 900), (40, 2500)):
        c = Command(hold=True, angle=(0, 0, angle), speed=(80, 80, 80))
        was = neck.head.get("turn_goal")
        for i, _ in enumerate(neck.watch(c, ms)):
            if i % 10 == 9:
                speeds.append((neck.head.get("turn_goal") - was) / 0.1)
                was = neck.head.get("turn_goal")
    gains = [abs(b - a) for a, b in zip(speeds, speeds[1:], strict=False)]
    assert max(gains) <= cfg("gain") * 0.125 + 2
    assert max(speeds) > 60 and min(speeds) < -60
    assert neck.servo("turn") == pytest.approx(40, abs=0.6)


@pytest.mark.parametrize("friction", [5, 40, 80])
@pytest.mark.parametrize("drag", [0.03, 0.15, 0.25])
def test_ordinary_movement_never_makes_it_let_go(friction: float, drag: float) -> None:
    knobs = {f"{n}_friction": friction for n in NAMES}
    knobs |= {f"{n}_drag": drag for n in NAMES}
    neck = Neck(**knobs)
    neck.show(UP, 4000)
    rnd = random.Random(5)
    for _ in range(40):
        angle = (rnd.uniform(-35, 35), rnd.uniform(-20, 20), rnd.uniform(-120, 120))
        c = Command(hold=True, angle=angle, speed=(80, 80, 80))
        neck.show(c, rnd.choice([100, 400, 1500]))
        assert neck.event() == 0 and neck.torque() == [1, 1, 1]
    neck.well()


# ---- letting go ----


@pytest.mark.parametrize("gain", [2, 5, 10])
@pytest.mark.parametrize("hand", [-2000, -900, 900, 2000])
def test_a_twist_is_let_go_of_at_once(hand: float, gain: float) -> None:
    neck = held(knobs={"turn_gain": gain})
    neck.head.set("turn_hand", hand)
    letting_go = 0
    while neck.torque()[2]:
        neck.show(UP, 10)
        letting_go += 10
        assert letting_go < 300
    assert neck.head.get("turn_strain") <= RELEASED
    assert neck.torque() == [1, 1, 0]
    neck.show(UP, 100)
    assert neck.joints()[2] == Joint.LET_GO
    assert neck.cause() in (Cause.HELD_TURN, Cause.ASTRAY_TURN)
    neck.well()


def test_a_push_too_weak_to_reach_the_limit_still_counts_once_it_turns_the_head() -> (
    None
):
    neck = held(knobs={"turn_gain": 2})
    neck.head.set("turn_hand", 400)
    neck.show(UP, 400)
    assert neck.torque() == [1, 1, 0] and neck.cause() == Cause.ASTRAY_TURN


def test_a_knock_isnt_a_twist() -> None:
    neck = held()
    furthest = 0.0
    for _ in range(20):
        neck.head.set("turn_hand", 3000)
        neck.head.step(12)
        neck.head.set("turn_hand", 0)
        for _ in range(4):
            neck.head.step(5)
            furthest = max(furthest, abs(neck.servo("turn")))
        neck.show(UP, 300)
        assert neck.torque() == [1, 1, 1] and neck.event() == 0
    assert furthest > 5, "too soft to prove anything"


def test_after_a_twist_the_head_stays_where_it_was_left() -> None:
    neck = held()
    neck.head.set("turn_hand", 700)
    neck.show(UP, 400)
    neck.head.set("turn_hand", 0)
    neck.show(UP, 300)
    assert neck.torque()[2] == 0, "not until it has been still for a while"
    left = neck.servo("turn")
    assert left > 20
    neck.show(UP, 5000)
    assert neck.torque() == [1, 1, 1] and neck.joints()[2] == Joint.HOLDING
    assert neck.servo("turn") == pytest.approx(left, abs=1)
    neck.show(replace(UP, ack=neck.event() + 1), 2000)
    assert neck.servo("turn") == pytest.approx(left, abs=1), "the wrong event"
    neck.show(replace(UP, ack=neck.event()), 4000)
    assert neck.servo("turn") == pytest.approx(0, abs=1) and neck.event() == 0


def test_nothing_else_moves_while_someone_has_hold_of_the_head() -> None:
    neck = held()
    neck.head.set("turn_hand", 700)
    neck.show(UP, 400)
    before = neck.true()[:2]
    neck.show(replace(UP, angle=(-20, 15, 0)), 2000)
    assert neck.true()[:2] == pytest.approx(before, abs=0.5)
    assert neck.torque()[:2] == [1, 1]


def test_an_old_acknowledgement_cant_take_hold_of_a_second_grab() -> None:
    neck = held()
    neck.head.set("turn_hand", 700)
    neck.show(UP, 400)
    neck.head.set("turn_hand", 0)
    neck.show(UP, 2500)
    first = neck.event()
    neck.head.set("turn_hand", 700)
    neck.show(UP, 400)
    neck.head.set("turn_hand", 0)
    neck.show(UP, 2500)
    left = neck.servo("turn")
    neck.show(replace(UP, ack=first), 2000)
    assert neck.event() == first + 1
    assert neck.servo("turn") == pytest.approx(left, abs=1)


@pytest.mark.parametrize("name", ["nod", "roll"])
@pytest.mark.parametrize("gain,why", [(5, "HELD"), (2.5, "ASTRAY")])
def test_nod_and_roll_wait_a_second(name: str, gain: float, why: str) -> None:
    index = NAMES.index(name)
    neck = held(knobs={f"{name}_gain": gain})
    neck.head.set(f"{name}_hand", 900 if why == "HELD" else 420)
    neck.show(UP, 850)
    assert neck.torque() == [1, 1, 1]
    neck.show(UP, 500)
    assert neck.torque()[index] == 0 and sum(neck.torque()) == 2
    assert Cause[f"{why}_{name.upper()}"] in neck.cause()
    neck.head.set(f"{name}_hand", 0)
    neck.show(UP, 3000)
    assert neck.torque()[index] == 0 and neck.joints()[index] == Joint.LET_GO
    neck.show(replace(UP, ack=neck.event()), 4000)
    assert neck.torque() == [1, 1, 1] and neck.event() == 0
    assert neck.true() == pytest.approx((14, 0, 0), abs=0.6)
    neck.well()


# ---- the Pi goes quiet, or the board does ----


def test_when_the_pi_goes_quiet_it_eases_to_a_stop_and_holds() -> None:
    neck = held()
    away = Command(hold=True, angle=(14, 0, 110), speed=(60, 60, 60))
    neck.show(away, 800)
    assert neck.joints()[2] == Joint.MOVING
    neck.sending = False
    neck.show(away, 1000)
    stopped = neck.servo("turn")
    assert 15 < stopped < 100
    neck.show(away, 5000)
    assert neck.servo("turn") == pytest.approx(stopped, abs=0.3)
    assert neck.torque() == [1, 1, 1]
    assert neck.link.status and neck.link.status.state == State.NO_PI
    neck.sending = True
    neck.show(away, 4000)
    assert neck.servo("turn") == pytest.approx(110, abs=1)


@pytest.mark.parametrize("pi_talks", [True, False])
def test_a_restarted_board_keeps_the_head_up(pi_talks: bool) -> None:
    c = replace(UP, angle=(-20, 10, 40))
    neck = held(c)
    before = neck.true()
    ons = [neck.head.get(f"{n}_torque_ons") for n in NAMES]
    neck.head.set("board_dead", 1)
    neck.show(c, 400)
    neck.head.set("board_dead", 0)
    neck.head.set("watchdog_restart")
    neck.sending = pi_talks
    for _ in neck.watch(c, 3000):
        assert neck.torque() == [1, 1, 1]
        # A servo that hears nothing for 200 ms holds where it is, a little lower.
        assert neck.true() == pytest.approx(before, abs=3)
    assert ons == [neck.head.get(f"{n}_torque_ons") for n in NAMES]
    neck.link.poll()
    assert set(neck.joints()) == {Joint.HOLDING}
    neck.sending = True
    neck.show(UP, 3000)
    assert neck.true() == pytest.approx((14, 0, 0), abs=0.6)
    neck.well()


def test_a_restarted_board_lets_go_if_a_limit_is_wrong() -> None:
    neck = held()
    neck.head.set("turn_reg102", 0xFF)  # its goal current is no longer 600
    neck.head.set("watchdog_restart")
    neck.sending = False
    neck.show(UP, 1000)
    assert neck.torque() == [1, 1, 0]


def test_after_a_power_cut_it_is_limp_until_asked() -> None:
    neck = held()
    neck.head.set("power_cycle")
    neck.sending = False
    neck.show(UP, 2000)
    assert neck.torque() == [0, 0, 0]
    neck.sending = True
    neck.show(UP, 4000)
    assert neck.torque() == [1, 1, 1]


# ---- trouble with a servo ----


def test_a_servo_that_shuts_down_is_restarted_once_acknowledged() -> None:
    neck = held()
    neck.head.set("roll_shutdown_now", 1)
    neck.show(UP, 120)
    assert neck.cause() == Cause.ERROR_ROLL
    neck.show(UP, 1500)
    assert neck.torque() == [1, 0, 1] and neck.cause() == Cause.ERROR_ROLL
    assert neck.head.get("roll_reboots") == 0
    neck.show(replace(UP, ack=neck.event()), 3000)
    assert neck.head.get("roll_reboots") == 1
    assert neck.torque() == [1, 1, 1] and neck.event() == 0
    neck.well()


@pytest.mark.parametrize("register,value", [(102, 0xFF), (100, 0), (64, 0)])
def test_a_limit_lost_while_holding_is_noticed(register: int, value: int) -> None:
    neck = held()
    neck.head.set(f"roll_reg{register}", value)
    neck.show(UP, 1100)
    assert neck.torque() == [1, 0, 1]
    assert neck.cause() in (Cause.LIMIT_ROLL, Cause.ERROR_ROLL)
    neck.show(replace(UP, ack=neck.event()), 4000)
    assert neck.torque() == [1, 1, 1]


@pytest.mark.parametrize("name", NAMES)
def test_a_servo_that_stops_answering_is_told_to_let_go(name: str) -> None:
    index = NAMES.index(name)
    neck = held()
    neck.head.set(f"{name}_deaf", 1)
    neck.show(UP, 300)
    assert neck.joints()[index] == Joint.FAULT
    assert neck.cause() == Cause[f"SILENT_{name.upper()}"]
    assert sum(j in HELD for j in neck.joints()) == 2
    neck.head.set(f"{name}_deaf", 0)
    neck.show(UP, 200)
    assert neck.torque()[index] == 0, "it had been told all along"
    assert neck.joints()[index] == Joint.FAULT, "until acknowledged"
    neck.show(replace(UP, ack=neck.event()), 4000)
    assert set(neck.joints()) == {Joint.HOLDING}
    neck.well()


def test_a_servo_that_cant_be_heard_still_lets_go() -> None:
    neck = held()
    neck.head.set("roll_mute", 1)
    neck.show(UP, 300)
    assert neck.torque() == [1, 0, 1] and neck.joints()[1] == Joint.FAULT


def test_a_servo_that_isnt_there_is_reported() -> None:
    neck = Neck(roll_deaf=1)
    neck.show(Command(), 500)
    assert neck.joints() == (Joint.LIMP, Joint.FAULT, Joint.LIMP)
    neck.show(UP, 4000)
    assert neck.torque() == [1, 0, 1] and neck.joints()[1] == Joint.FAULT


def test_a_hot_servo_rests_the_head_until_it_has_cooled() -> None:
    c = replace(UP, angle=(-20, 10, 40))
    neck = held(c)
    neck.head.set("turn_temperature", cfg("hot"))
    neck.show(c, 5000)
    assert neck.torque() == [0, 0, 0] and neck.cause() == Cause.HOT
    assert neck.true() == pytest.approx((14, 0, 40), abs=1)
    first = neck.event()
    neck.show(replace(LEVEL, ack=first), 3000)
    assert neck.torque() == [0, 0, 0] and neck.event() == first, "it's still hot"
    neck.show(LEVEL, 100)
    neck.head.set("turn_temperature", cfg("cool") - 1)
    neck.show(LEVEL, 3000)
    assert neck.torque() == [0, 0, 0], "and it hasn't been acknowledged"
    neck.show(replace(LEVEL, ack=neck.event()), 5000)
    assert neck.torque() == [1, 1, 1] and neck.event() == 0


def test_noise_on_the_bus_is_counted_and_survived() -> None:
    neck = held(knobs={"bus_garble": 0.001})
    for angle in (90, -90, 0):
        neck.show(replace(UP, angle=(14, 0, angle)), 5000)
        assert neck.event() == 0
        assert neck.servo("turn") == pytest.approx(angle, abs=1)
    assert neck.link.status and neck.link.status.bus_errors > 10
    neck.well()


# ---- resting ----


def test_rest_is_eased_into_and_then_let_go() -> None:
    neck = held(replace(UP, angle=(-30, 15, 60)))
    neck.show(Command(rest=True), 500)
    assert neck.torque() == [1, 1, 1], "not before it gets there"
    neck.show(Command(rest=True), 4000)
    assert neck.torque() == [0, 0, 0]
    assert neck.true() == pytest.approx((cfg("rest_nod"), 0, 60), abs=1)
    assert neck.link.status and neck.link.status.state == State.RESTING
    neck.show(UP, 4000)
    assert neck.torque() == [1, 1, 1]
    neck.well()


def test_rest_is_finished_even_if_the_pi_goes_quiet() -> None:
    neck = held(replace(UP, angle=(-30, 15, 60)))
    neck.show(Command(rest=True), 300)
    neck.sending = False
    neck.show(Command(), 5000)
    assert neck.torque() == [0, 0, 0]
    assert neck.true()[0] == pytest.approx(cfg("rest_nod"), abs=1)


# ---- eyebrows ----


def brows(neck: Neck) -> tuple[int, int]:
    """Where they are, as the width of the pulse that would send each there."""
    return int(neck.head.get("brow_left")), int(neck.head.get("brow_right"))


def pulses(neck: Neck) -> tuple[int, int]:
    """What each is being sent now. 0 is no pulses, which leaves it limp."""
    get = neck.head.get
    return int(get("brow_left_pulse")), int(get("brow_right_pulse"))


def moves(neck: Neck, c: Command, ms: int) -> list[list[int]]:
    """When each eyebrow was given somewhere new to go, ms."""
    when: list[list[int]] = [[], []]
    was = pulses(neck)
    for i, _ in enumerate(neck.watch(c, ms)):
        now = pulses(neck)
        for side in range(2):
            if now[side] and now[side] != was[side]:
                when[side].append(i * 10)
        was = now
    return when


def test_eyebrows_are_limp_until_asked_and_then_go_one_at_a_time() -> None:
    neck = Neck()
    neck.sending = False
    neck.show(Command(), 1000)
    assert pulses(neck) == (0, 0)
    neck.sending = True
    left, right = moves(neck, Command(brow=(10, -5)), 1000)
    assert len(left) == len(right) == 1
    assert abs(left[0] - right[0]) >= cfg("brow_ms")
    assert brows(neck) == (1600, 1450)


def test_both_move_together_while_the_neck_is_still() -> None:
    neck = held()
    left, right = moves(neck, replace(UP, brow=(20, 20)), 500)
    assert left == right != []


def test_they_take_turns_while_the_neck_moves() -> None:
    neck = held()
    turning = Command(hold=True, angle=(14, 0, 110), speed=(20, 20, 20))
    neck.show(turning, 200)
    left, right = moves(neck, replace(turning, brow=(20, 20)), 1500)
    assert len(left) == len(right) == 1
    assert abs(left[0] - right[0]) >= cfg("brow_ms")


def test_the_neck_waits_for_a_pair_to_finish() -> None:
    neck = held()
    neck.show(replace(UP, brow=(20, 20)), 60)
    turning = Command(hold=True, angle=(14, 0, 110), speed=(80, 80, 80), brow=(20, 20))
    neck.show(turning, 120)
    assert neck.head.get("turn_goal") == pytest.approx(0, abs=0.05)
    neck.show(turning, 700)
    assert neck.servo("turn") > 5


def test_one_busy_eyebrow_doesnt_keep_the_other_or_the_neck_waiting() -> None:
    neck = held()
    when: list[list[int]] = [[], []]
    for i in range(100):  # both always want to be somewhere new
        angle = (14, 0, 110 if i % 50 < 25 else -110)
        lively = (i % 30, -(i % 30))
        c = Command(hold=True, angle=angle, speed=(30, 30, 30), brow=lively)
        for side, times in enumerate(moves(neck, c, 40)):
            when[side] += [i * 40 + t for t in times]
    assert all(len(side) > 15 for side in when)
    assert min(abs(a - b) for a in when[0] for b in when[1]) >= cfg("brow_ms") - 40
    assert abs(neck.servo("turn")) > 5


def test_once_still_they_let_go_and_stay_where_they_are() -> None:
    neck = held()
    c = replace(UP, brow=(20, -10))
    on = [pulses(neck) for _ in neck.watch(c, 2000)]
    for side, us in enumerate((1700, 1400)):
        sent = [now[side] for now in on]
        arrived = cfg("brow_ms")
        assert sent[: arrived // 10 + 10] == [us] * (arrived // 10 + 10)
        most = arrived + cfg("brow_hold") + 20
        assert not any(sent[most // 10 :]), "and it never starts again by itself"
    assert all(now == (0, 0) for now in (pulses(neck) for _ in neck.watch(c, 5000)))
    assert brows(neck) == (1700, 1400)


def test_one_that_let_go_moves_again_when_asked_and_the_other_doesnt() -> None:
    neck = held()
    neck.show(replace(UP, brow=(20, 20)), 2000)
    left, right = moves(neck, replace(UP, brow=(-20, 20)), 1000)
    assert len(left) == 1 and right == []
    assert brows(neck) == (1300, 1700)


def test_one_moved_by_hand_is_put_right_when_hes_called() -> None:
    neck = held()
    c = replace(UP, brow=(10, 10))
    neck.show(c, 2000)
    neck.head.set("brow_left", 1800)
    neck.show(c, 2000)
    assert brows(neck) == (1800, 1600), "nothing can feel it"
    called = replace(c, signs=Sign.EARS)
    left, right = moves(neck, called, 1000)
    assert len(left) == len(right) == 1
    assert abs(left[0] - right[0]) >= cfg("brow_ms"), "one may have far to go"
    assert brows(neck) == (1600, 1600)
    assert moves(neck, called, 2000) == [[], []], "once for each call"


def test_eyebrows_keep_to_their_range() -> None:
    neck = held()
    neck.show(replace(UP, brow=(90, -90)), 500)
    most = cfg("brow_range") * 10
    assert brows(neck) == (1500 + most, 1500 - most)


# ---- what may be trusted ----


def test_the_direction_is_known_only_after_a_check() -> None:
    neck = held(knobs={"roll_gain": 10})  # at its limit before it's far astray
    assert neck.link.direction is None
    neck.link.checked()
    neck.show(UP, 100)
    assert neck.link.direction == pytest.approx((14, 0, 0), abs=0.6)
    neck.show(replace(UP, angle=(0, 5, 90)), 4000)
    assert neck.link.direction == pytest.approx((0, 5, 90), abs=1.5)
    for push in (300, 500, 610):  # by degrees, so that it doesn't swing
        neck.head.set("roll_hand", push)
        neck.show(UP, 200)
    neck.head.set("roll_hand", 0)
    neck.show(UP, 2000)
    assert neck.event() == 0 and neck.link.direction is None


def test_a_limp_head_has_no_direction() -> None:
    neck = held()
    neck.link.checked()
    neck.show(UP, 100)
    assert neck.link.direction is not None
    neck.show(Command(rest=True), 3000)
    assert neck.torque() == [0, 0, 0] and neck.link.direction is None


def test_a_restart_ends_the_trust_in_nod_and_roll_but_not_in_turn() -> None:
    c = replace(UP, angle=(14, 0, 70))
    neck = held(c)
    neck.link.checked()
    neck.show(c, 100)
    assert neck.link.direction is not None
    for _ in range(2):  # twice, because the second starts counting from the same place
        neck.head.set("watchdog_restart")
        neck.show(c, 3000)
        assert neck.link.direction is None
        neck.link.checked()
        assert neck.link.direction is not None
    assert neck.link.status and neck.link.status.angle[2] == pytest.approx(70, abs=1)


# ---- one thing wrong must not hide another ----


@pytest.mark.parametrize("gone", [["nod"], ["roll"], ["nod", "roll"]])
def test_a_twist_is_let_go_of_while_other_servos_are_silent(gone: list[str]) -> None:
    neck = held()
    for name in gone:
        neck.head.set(f"{name}_deaf", 1)
    neck.show(UP, 1000)
    neck.head.set("turn_hand", 900)
    neck.show(UP, 500)
    assert neck.torque()[2] == 0
    assert neck.head.get("turn_strain") <= RELEASED + 25
    neck.head.set("turn_hand", 0)
    neck.show(UP, 6000)
    assert neck.torque()[2] == 1 and neck.joints()[2] == Joint.HOLDING


@pytest.mark.parametrize("gone", ["nod", "turn"])
def test_the_others_are_still_checked_while_one_is_silent(gone: str) -> None:
    neck = held()
    neck.head.set(f"{gone}_deaf", 1)
    neck.show(UP, 1000)
    neck.show(replace(UP, ack=neck.event()), 500)
    neck.head.set("roll_reg100", 0)
    neck.show(UP, 2000)
    assert Cause.LIMIT_ROLL in neck.cause()
    neck.head.set("roll_temperature", cfg("hot"))
    neck.show(UP, 2000)
    assert Cause.HOT in neck.cause()


@pytest.mark.parametrize("gone", NAMES)
def test_rest_is_finished_without_a_silent_servo(gone: str) -> None:
    neck = held(replace(UP, angle=(-20, 10, 0)))
    neck.head.set(f"{gone}_deaf", 1)
    neck.show(replace(UP, angle=(-20, 10, 0)), 1000)
    others = [i for i, n in enumerate(NAMES) if n != gone]
    neck.show(Command(rest=True), 6000)
    assert [neck.torque()[i] for i in others] == [0, 0]


def test_a_servo_that_wont_switch_off_doesnt_stop_the_rest() -> None:
    neck = held()
    neck.head.set("roll_ignore_torque_off", 1)
    neck.head.set("roll_reg100", 0)
    neck.show(UP, 1500)
    assert neck.joints()[1] == Joint.FAULT, "it isn't limp, so don't say so"
    neck.head.set("turn_hand", 900)
    neck.show(UP, 500)
    assert neck.torque()[2] == 0
    assert neck.head.get("turn_strain") <= RELEASED + 25


def twisted(neck: Neck, c: Command) -> float:
    """Twists the head, lets go, and says where that left it."""
    neck.head.set("turn_hand", 700)
    neck.show(c, 500)
    neck.head.set("turn_hand", 0)
    neck.show(c, 2500)
    assert neck.torque()[2] == 1
    return neck.servo("turn")


@pytest.mark.parametrize("cut", ["watchdog_restart", "power_cycle"])
def test_an_acknowledgement_from_before_a_restart_doesnt_count(cut: str) -> None:
    neck = held()
    twisted(neck, UP)
    old = replace(UP, ack=neck.event())
    neck.show(old, 3000)
    neck.head.set(cut)
    neck.show(old, 5000)
    assert neck.event() == 0
    left = twisted(neck, old)
    neck.show(old, 2000)
    assert neck.event() not in (0, old.ack)
    assert neck.servo("turn") == pytest.approx(left, abs=1)


def test_a_restart_doesnt_forget_that_someone_moved_the_head() -> None:
    neck = held()
    left = twisted(neck, UP)
    event, cause = neck.event(), neck.cause()
    neck.head.set("watchdog_restart")
    neck.show(UP, 4000)
    assert neck.servo("turn") == pytest.approx(left, abs=1)
    assert (neck.event(), neck.cause()) == (event, cause)
    neck.show(replace(UP, ack=event), 4000)
    assert neck.servo("turn") == pytest.approx(0, abs=1)


def test_a_restart_doesnt_take_hold_of_a_joint_that_was_let_go() -> None:
    neck = held(knobs={"nod_gain": 5})
    neck.head.set("nod_hand", 900)
    neck.show(UP, 1500)
    neck.head.set("nod_hand", 0)
    assert neck.torque()[0] == 0
    neck.head.set("watchdog_restart")
    neck.show(UP, 4000)
    assert neck.torque() == [0, 1, 1]


def test_a_restart_goes_on_letting_go() -> None:
    neck = held(knobs={"nod_gain": 5})
    neck.head.set("nod_ignore_torque_off", 1)  # so that the restart comes first
    neck.head.set("nod_hand", 900)
    neck.show(UP, 1200)
    assert neck.torque()[0] == 1 and neck.event()
    neck.head.set("watchdog_restart")
    neck.head.set("nod_ignore_torque_off", 0)
    neck.show(UP, 500)
    assert neck.torque() == [0, 1, 1]


def test_heat_doesnt_wait_for_an_acknowledgement() -> None:
    neck = held(replace(UP, angle=(-20, 7, 0)))
    twisted(neck, replace(UP, angle=(-20, 7, 0)))
    neck.head.set("nod_temperature", cfg("hot"))
    neck.show(UP, 5000)
    assert neck.torque() == [0, 0, 0]
    assert neck.true()[:2] == pytest.approx((cfg("rest_nod"), 0), abs=1)


def test_a_servo_that_comes_back_waits_to_be_told() -> None:
    neck = held()
    neck.head.set("roll_deaf", 1)
    neck.show(UP, 500)
    neck.show(replace(UP, ack=neck.event()), 500)
    c = replace(UP, angle=(14, 10, 0))
    neck.show(c, 1000)
    assert neck.event() == 0
    neck.head.set("roll_deaf", 0)
    neck.show(c, 3000)
    assert neck.torque()[1] == 0 and neck.cause() == Cause.SILENT_ROLL
    neck.show(replace(c, ack=neck.event()), 4000)
    assert neck.true()[1] == pytest.approx(10, abs=0.6)


def test_a_servo_plugged_in_late_waits_to_be_told() -> None:
    neck = Neck(roll_deaf=1)
    neck.show(UP, 5000)
    neck.head.set("roll_deaf", 0)
    neck.show(UP, 3000)
    assert neck.torque() == [1, 0, 1] and neck.cause() == Cause.SILENT_ROLL


def test_rest_waits_too_while_someone_has_hold_of_the_head() -> None:
    neck = held(replace(UP, angle=(-20, 7, 0)))
    neck.head.set("turn_hand", 700)
    neck.show(replace(UP, angle=(-20, 7, 0)), 400)
    before = neck.true()[:2]
    neck.show(Command(rest=True), 2000)
    assert neck.true()[:2] == pytest.approx(before, abs=0.5)
    assert neck.torque()[:2] == [1, 1]
    neck.head.set("turn_hand", 0)
    neck.show(Command(rest=True, ack=neck.event()), 5000)
    assert neck.torque() == [0, 0, 0]


@pytest.mark.parametrize("longer", [200, 5000])
def test_a_power_cut_that_nobody_saw_ends_the_trust(longer: int) -> None:
    neck = Neck(weight=0)
    neck.show(LEVEL, 4000)
    neck.link.checked()
    neck.show(LEVEL, 100)
    assert neck.link.direction is not None and neck.link.status
    before = neck.link.status
    neck.head.set("power_cycle")
    # The head hears the Pi, but not the reverse, until it has been up for longer.
    for _ in range((before.uptime_ms + longer) // 20):
        neck.head.write(neck.link.command(LEVEL))
        neck.head.step(20)
        neck.head.discard()
    neck.show(LEVEL, 100)
    after = neck.link.status
    assert after.uptime_ms > before.uptime_ms and after.disturbed == before.disturbed
    assert set(neck.joints()) == {Joint.HOLDING}
    assert neck.link.direction is None


# ---- everything at once ----


@pytest.mark.parametrize("seed", range(8))
def test_whatever_happens(seed: int) -> None:
    rnd = random.Random(seed)
    neck = Neck(lose=0.0005, bus_garble=0.0005, seed=seed)
    neck.show(UP, 3000)
    for _ in range(60):
        angle = (rnd.uniform(-40, 40), rnd.uniform(-25, 25), rnd.uniform(-130, 130))
        ack = neck.event() if rnd.random() < 0.6 else rnd.randrange(4)
        fast = rnd.uniform(5, 90)
        c = Command(hold=True, angle=angle, speed=(fast, fast, fast), ack=ack)
        what = rnd.choice(["go", "go", "twist", "push", "restart", "quiet", "silent"])
        if what == "twist":
            neck.head.set("turn_hand", rnd.choice([-1, 1]) * rnd.uniform(200, 2000))
        elif what == "push":
            name = rnd.choice(["nod_hand", "roll_hand"])
            neck.head.set(name, rnd.choice([-1, 1]) * rnd.uniform(200, 1500))
        elif what == "restart":
            neck.head.set("watchdog_restart")
        elif what == "silent":  # for longer than this one step, sometimes
            name = rnd.choice(["nod_deaf", "roll_deaf"])
            neck.head.set(name, 1)
        neck.sending = what != "quiet"
        neck.show(c, rnd.choice([100, 500, 1500]))
        for n in NAMES:
            neck.head.set(f"{n}_hand", 0)
        neck.show(c, rnd.choice([0, 200, 1500]))
        assert neck.head.get("turn_strain") <= RELEASED + 25 + 100 * (what == "restart")
        if rnd.random() < 0.3:
            neck.head.set("nod_deaf", 0)
            neck.head.set("roll_deaf", 0)
        # Each new status says where the head really was, not long before.
        been: list[float] = []
        seq = -1
        for _ in neck.watch(c, 300):
            been = [*been[-12:], neck.servo("turn")]
            s = neck.link.status
            if not s or s.seq == seq:
                continue
            seq = s.seq
            if len(been) == 13 and s.joints[2] != Joint.FAULT:
                assert min(been) - 1 <= s.angle[2] <= max(been) + 1
    neck.well()
    neck.sending = True
    neck.head.set("nod_deaf", 0)
    neck.head.set("roll_deaf", 0)
    for _ in range(3):  # and it always comes back
        neck.show(replace(UP, ack=neck.event()), 5000)
    assert neck.true() == pytest.approx((14, 0, 0), abs=0.8)
