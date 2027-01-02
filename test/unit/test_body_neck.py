"""The Pi's side of the neck, on the board's real decisions. Judged by where the
simulated servos really are."""

import random
from collections.abc import Callable
from dataclasses import replace
from math import inf

import pytest
from head_sim import Pi, cfg

from robin.body.neck import AWAY, HOLD, STILL, TRIES, Neck
from robin.body.wire import Three
from robin.head_link import Cause, Command, Joint

NAMES = ("nod", "roll", "turn")
FAST: Three = (60, 60, 60)
UP: Three = (14, 0, 0)  # balanced


class Held(Pi):
    """The program's neck on the simulated head."""

    def __init__(self, **knobs: float) -> None:
        super().__init__(**knobs)
        self.skipped = 0.0
        self.neck = Neck(self.clock)
        self.awake = self.mac = True
        self.acks: list[tuple[int, int]] = []  # when, ms, and which

    def run(self, ms: int, each: Callable[[], None] = lambda: None) -> None:
        step = 10 if ms < 9000 else 40  # nothing happens fast in a long wait
        for i in range(ms // step):
            self.link.poll()
            o = self.neck.tick(self.link.status, self.awake, self.mac)
            if o.ack != (self.acks[-1][1] if self.acks else 0):
                self.acks.append((round(self.head.clock() * 1000), o.ack))
            if i * step % 40 == 0:
                hold, rest = o.hold, o.rest
                c = Command(hold=hold, rest=rest, ack=o.ack, angle=o.angle)
                self.link.send(replace(c, speed=o.speed))
            self.head.step(step)
            each()

    def clock(self) -> float:
        return self.head.clock() + self.skipped

    def wait(self, seconds: float) -> None:
        """A long time in which nothing happens. Only its last 3 s are simulated."""
        self.skipped += seconds - 3
        self.run(3000)

    def go(self, *angle: float) -> None:
        nod, roll, turn = angle
        self.neck.move((nod, roll, turn), FAST)

    def at(self, name: str) -> float:
        return self.head.get(f"{name}_degrees")

    def torque(self) -> list[int]:
        return [int(self.head.get(f"{n}_torque")) for n in NAMES]

    def joints(self) -> tuple[Joint, ...]:
        assert self.link.status
        return self.link.status.joints

    def ms(self) -> int:
        return round(self.head.clock() * 1000)


def up(angle: Three = UP, **knobs: float) -> Held:
    h = Held(**knobs)
    h.run(100)
    h.go(*angle)
    h.run(5000)
    assert h.torque() == [1, 1, 1]
    return h


def test_he_takes_hold_where_his_head_is_and_moves_only_when_told() -> None:
    h = Held(weight=0, nod_pos=1900, turn_pos=1200)
    before = [h.at(n) for n in NAMES]
    h.awake = False
    h.run(1000)
    assert h.torque() == [0, 0, 0]
    h.awake = True
    h.run(4000)
    assert h.torque() == [1, 1, 1]
    assert [h.at(n) for n in NAMES] == pytest.approx(before, abs=0.5)
    h.go(0, 0, 40)
    h.run(4000)
    assert h.at("turn") == pytest.approx(40, abs=1)


def test_a_move_sent_while_he_still_takes_hold_isnt_lost() -> None:
    h = Held(weight=0)
    h.run(50)
    assert Joint.HOLDING not in h.joints()
    h.go(0, 0, 40)
    h.run(5000)
    assert h.at("turn") == pytest.approx(40, abs=1)


def test_he_follows_again_once_his_head_has_been_left_alone() -> None:
    h = up()
    h.go(14, 0, -60)
    h.run(300)  # on his way there
    h.head.set("turn_hand", 900)
    h.run(400)
    assert h.neck.moved
    h.go(14, 0, -90)  # the Mac doesn't know yet
    h.head.set("turn_hand", 0)
    h.run(300)
    left, since = h.at("turn"), h.ms()
    h.run(1200)
    assert not h.acks and h.neck.moved
    h.run(4000)
    [(when, _)] = h.acks
    assert when - since >= 1000 * STILL - 400
    assert not h.neck.moved and h.torque() == [1, 1, 1]
    assert h.at("turn") == pytest.approx(left, abs=1)
    h.go(14, 0, 0)
    h.run(4000)
    assert h.at("turn") == pytest.approx(0, abs=1)


def test_as_long_as_it_keeps_moving_he_waits() -> None:
    h = up()
    for i in range(12):
        h.head.set("turn_hand", 700 if i % 2 else -700)
        h.run(500)
        assert not h.acks
    h.head.set("turn_hand", 0)
    h.run(4000)
    assert len(h.acks) >= 1 and h.torque() == [1, 1, 1]


@pytest.mark.parametrize("seed", range(6))
def test_he_never_pushes_back_after_being_moved(seed: int) -> None:
    """Grabbed at any moment, in any joint, while the Mac goes on asking for things.
    From when he's let go of until the Mac asks for something new, he stays put."""
    rnd = random.Random(seed)
    h = up()

    def anywhere() -> Three:
        return rnd.uniform(-30, 30), rnd.uniform(-15, 15), rnd.uniform(-100, 100)

    grabs = ignored = 0
    for _ in range(12):
        h.go(*anywhere())
        h.run(rnd.randrange(100, 2500, 10))
        name = rnd.choice(["turn", "turn", "nod", "roll"])
        h.head.set(f"{name}_hand", rnd.choice([-1, 1]) * rnd.uniform(700, 1800))
        h.run(rnd.randrange(100, 1900, 10))
        h.go(*anywhere())  # sent before the Mac could know
        h.head.set(f"{name}_hand", 0)
        if not h.neck.moved:
            h.run(3000)  # too short to count, or the board hadn't given up yet
            if not h.neck.moved:
                continue
        grabs += 1
        h.run(1200)  # nod and roll may fall, once they're limp
        left = [h.at(n) for n in NAMES]
        if h.neck.moved:
            h.go(*anywhere())
            ignored += 1
        h.run(6000)
        assert not h.neck.moved and h.torque() == [1, 1, 1]
        assert [h.at(n) for n in NAMES] == pytest.approx(left, abs=1.5)
    assert grabs >= 6 and ignored >= 3
    h.go(*UP)
    h.run(5000)
    assert h.at("turn") == pytest.approx(0, abs=1), "and then he obeys again"
    assert h.head.get("collisions") == 0


@pytest.mark.parametrize("how", ["power_cycle", "watchdog_restart"])
def test_after_a_restart_he_doesnt_go_back_either(how: str) -> None:
    h = up((14, 0, 60), weight=0)
    h.go(14, 0, -60)
    h.run(300)
    h.head.set(how)
    h.run(6000)
    assert h.torque() == [1, 1, 1]
    assert h.at("turn") > 20
    h.go(14, 0, -60)
    h.run(4000)
    assert h.at("turn") == pytest.approx(-60, abs=1)


def test_nor_after_a_restart_that_nobody_saw() -> None:
    """The head was off for longer than it had been on, so its uptime gives no clue."""
    h = up((14, 0, 60), weight=0)
    h.go(14, 0, -60)
    h.run(300)
    h.head.set("power_cycle")
    status, h.link.status = h.link.status, None
    assert status
    for _ in range(status.uptime_ms // 100 + 10):
        h.neck.tick(None, True, True)
        h.head.step(100)
        h.head.discard()
    h.run(6000)
    assert h.link.status and h.link.status.uptime_ms > status.uptime_ms
    assert h.torque() == [1, 1, 1]
    assert h.at("turn") > 20


# ---- faults ----


def test_a_dead_joint_doesnt_stop_him_from_being_moved_or_from_following() -> None:
    h = up()
    h.head.set("roll_deaf", 1)
    h.run(int(1000 * (sum(TRIES) + 5)))
    tried = len(h.acks)
    h.head.set("turn_hand", 900)
    h.run(400)
    h.head.set("turn_hand", 0)
    h.run(4000)
    assert not h.neck.moved and len(h.acks) == tried + 1
    h.go(14, 0, -30)
    h.run(4000)
    assert h.at("turn") == pytest.approx(-30, abs=1)


def test_a_fault_is_first_tried_after_five_seconds() -> None:
    h = up()
    h.head.set("roll_deaf", 1)  # for good
    h.run(500)
    start = h.ms()
    assert Cause.SILENT_ROLL in (h.link.status or pytest.fail()).causes
    h.run(4000)
    assert not h.acks
    h.run(2000)
    assert h.acks[0][0] - start == pytest.approx(1000 * TRIES[0], abs=600)


def test_each_new_fault_waits_longer_and_after_the_third_he_stops() -> None:
    h = up(weight=0)
    faults: list[int] = []
    for _ in range(4):
        h.head.set("roll_reg70", 0x20)  # overloaded: the servo switches itself off
        before = len(h.acks)
        faults.append(h.ms())
        for _ in range(200):
            h.run(1000)
            if len(h.acks) > before:
                break
        h.head.set("roll_reg70", 0)
        h.run(3000)
    waits = [(at - f) / 1000 for (at, _), f in zip(h.acks, faults, strict=False)]
    assert waits == pytest.approx(TRIES, abs=1.5)
    acks = len(h.acks)
    assert acks == len(TRIES)
    h.wait(200)
    assert len(h.acks) == acks
    h.neck.woken()  # somebody wants him, so it's worth another try
    h.run(9000)
    assert len(h.acks) == acks + 1 and h.torque() == [1, 1, 1]


def test_a_servo_that_goes_silent_whenever_it_takes_hold_is_given_up_on() -> None:
    h = up(weight=0)
    for _ in range(2400):  # 20 minutes
        h.head.set("roll_deaf", h.torque()[1] and not h.head.get("roll_deaf"))
        h.run(500)
    assert len(TRIES) <= len(h.acks) <= len(TRIES) + 1
    h.neck.woken()
    before = len(h.acks)
    h.run(8000)
    assert len(h.acks) > before


def test_a_fault_that_clears_is_forgotten() -> None:
    h = up(weight=0)
    for _ in range(4):
        h.head.set("roll_deaf", 1)
        h.run(1000)
        h.head.set("roll_deaf", 0)
        h.run(10_000)
        assert h.torque() == [1, 1, 1]
        h.wait(61)
    assert len(h.acks) >= 4


# ---- holding it up ----


def test_he_holds_his_head_up_for_a_while_and_then_rests_it() -> None:
    h = up((-20, 5, 30))
    h.awake = False
    h.wait(HOLD - 1)
    assert h.torque() == [1, 1, 1]
    assert h.at("turn") == pytest.approx(30, abs=1)
    h.run(6000)
    assert h.torque() == [0, 0, 0]
    h.go(0, 0, 0)
    h.run(3000)
    assert h.torque() == [0, 0, 0], "a move can't end his rest"
    left = h.at("turn")
    h.awake = True
    h.run(4000)
    assert h.torque() == [1, 1, 1]
    assert h.at("turn") == pytest.approx(left, abs=1), "the old target is forgotten"
    assert h.link.status and h.link.status.angle[0] == pytest.approx(
        cfg("rest_nod"), abs=2
    )


def test_turned_off_he_rests_until_hes_called_or_sent_off() -> None:
    h = up((-20, 5, 30))
    h.awake = False
    h.neck.turned_off()
    h.run(4000)
    assert h.torque() == [0, 0, 0]
    h.awake = True  # as he also is when he's sent for a drive, without a call
    h.run(4000)
    assert h.torque() == [1, 1, 1]
    h.awake = False
    h.run(4000)
    assert h.torque() == [1, 1, 1], "it ended when he got up"


def test_without_the_mac_he_rests_sooner() -> None:
    h = up()
    h.awake = h.mac = False
    h.wait(AWAY - 1)
    assert h.torque() == [1, 1, 1]
    h.run(6000)
    assert h.torque() == [0, 0, 0]


def test_a_head_left_up_by_the_last_program_is_rested_in_the_end() -> None:
    h = up()
    h.neck, h.awake = Neck(h.clock), False
    h.wait(HOLD - 1)
    assert h.torque() == [1, 1, 1]
    h.run(6000)
    assert h.torque() == [0, 0, 0]


def test_no_news_moves_nothing() -> None:
    neck = Neck(lambda: 0)
    neck.move((inf, 0, 0), FAST)
    o = neck.tick(None, awake=False, mac=False)
    assert not o.hold and not o.rest and o.speed == (0, 0, 0)
