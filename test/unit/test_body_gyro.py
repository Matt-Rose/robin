"""The gyro's reader, with a pretend one."""

import math
import random

import pytest
from room_sim import PretendGyro

from robin.body.gyro import Turning
from robin.body.wire import Gyro


class Table:
    def __init__(self, left: int = 1, **knobs: float) -> None:
        self.ms = 0
        self.heading = 0.3
        self.turns = 0.0  # radians a second
        self.its = PretendGyro(lambda: (0, 0, self.heading), left=left)
        for name, value in knobs.items():
            setattr(self.its, name, value)
        self.ours = Turning(self.its, lambda: self.ms / 1000, left)
        self.pulled = False
        self.true: list[float] = [self.heading]

    def run(self, ms: int) -> list[Gyro]:
        found: list[Gyro] = []
        for _ in range(ms):
            self.ms += 1
            self.heading += self.turns / 1000
            self.true.append(self.heading)
            self.its.step()
            if self.ms % 19 == 0:
                came = self.its.read()
                found += self.ours.tick(b"" if self.pulled else came)
        return found


def test_it_is_told_to_use_its_serial_mode_and_then_left_alone() -> None:
    t = Table()
    t.run(1500)
    assert t.its.resets == 1
    assert 98 <= len(t.run(1000)) <= 102
    assert t.its.resets == 1 and not t.ours.fault


def test_one_that_speaks_already_isnt_reset_because_its_heading_would_jump() -> None:
    t = Table()
    t.its.set(True)
    t.its.set(False)
    t.run(1500)
    assert t.its.resets == 1


@pytest.mark.parametrize("left", [1, -1])
def test_left_is_positive_whichever_way_it_counts(left: int) -> None:
    t = Table(left)
    t.run(1500)
    t.turns = 1.0
    t.run(100)
    found = t.run(1000)
    turned = (found[-1].yaw - found[0].yaw) % 360
    assert turned == pytest.approx(math.degrees(found[-1].at - found[0].at), abs=0.5)
    assert found[-1].z == pytest.approx(1, abs=0.05)


def test_its_times_are_true_to_a_few_ms() -> None:
    t = Table()
    t.run(3000)
    t.turns = 2.0
    found = t.run(1000)
    first, start = found[0], t.true[round(found[0].at * 1000)]
    for g in found:
        turned = math.radians(g.yaw - first.yaw)
        off = math.remainder(turned - (t.true[round(g.at * 1000)] - start), math.tau)
        assert abs(off) < 0.004  # 2 ms, at that speed
        assert round(g.at * 1000) % 10 in (0, 1, 2)  # it sends when that's 0


def test_lost_and_damaged_ones_leave_gaps_and_the_times_stay_true() -> None:
    t = Table()
    t.run(1500)
    t.its.lost = 0.2
    found = t.run(2000)
    assert 140 < len(found) < 180
    assert all(round(g.at * 1000) % 10 in (0, 1, 2) for g in found)


def test_nonsense_is_never_a_reading() -> None:
    r = random.Random(5)
    t = Table()
    for _ in range(2000):
        t.ms += 19
        assert not t.ours.tick(r.randbytes(r.randrange(60)))


@pytest.mark.parametrize("how", ["dumb", "pulled"])
def test_silence_is_a_fault_until_it_speaks_again(how: str) -> None:
    t = Table()
    t.run(1500)
    setattr(t.its if how == "dumb" else t, how, True)
    t.run(400)
    assert not t.ours.fault
    t.run(3000)
    assert t.ours.fault == "silent"
    setattr(t.its if how == "dumb" else t, how, False)
    assert t.run(3000) and not t.ours.fault


def test_one_that_was_never_there_is_a_fault_too() -> None:
    t = Table(dumb=True)
    t.run(6000)
    assert t.ours.fault == "silent"
