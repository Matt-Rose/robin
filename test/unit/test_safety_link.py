"""The Pi's own Link, unchanged, on the simulated Pico."""

import os

import pytest
import serial
from safety_sim import Robot

from robin.safety_link import Hazard, Link, State


class Pi:
    def __init__(self, **knobs: float) -> None:
        self.robot = Robot(**knobs)
        self.link = Link(self, lambda: self.robot.t / 1000, self.sleep)
        self.sleep(0.3)

    # ---- the port
    def read(self, size: int, /) -> bytes:
        return self.robot.read()

    def write(self, data: bytes, /) -> None:
        self.robot.feed(data)

    # ---- time, and whatever else happens meanwhile
    def sleep(self, seconds: float) -> None:
        self.robot.step(round(seconds * 1000))

    def drive(self, speed: int, seconds: float) -> None:
        for _ in range(round(seconds / 0.02)):
            self.link.drive(speed, speed)
            self.sleep(0.02)

    def bump(self) -> None:
        self.drive(0, 2)
        self.drive(200, 1)
        assert self.link.status and self.link.status.state == State.RUN
        self.robot.set("bump_left", 1)
        self.drive(200, 0.04)
        self.robot.set("bump_left", 0)
        self.drive(200, 0.04)
        assert self.link.status.causes == Hazard.BUMP_LEFT


def test_clearing_a_stop() -> None:
    pi = Pi()
    pi.bump()
    assert pi.link.clear()
    assert pi.link.status and pi.link.status.state == State.PARKED
    pi.drive(0, 2)
    pi.drive(200, 1)
    assert pi.robot.speed > 150


def test_clearing_one_stop_doesnt_clear_the_next() -> None:
    """The relay lets go too soon while clear() waits for it, which is a new stop. The
    program that called it decided about a bump, and hasn't heard of the relay yet."""
    pi = Pi(relay_hold=100)
    pi.bump()
    assert not pi.link.clear()
    s = pi.link.status
    assert s and s.state == State.STOPPED and Hazard.RELAY_TIMING in s.causes
    assert pi.link.clear(), "now it has, and can decide about that"


def test_overruling_a_bump_doesnt_overrule_a_drop_that_comes_after() -> None:
    pi = Pi()
    pi.bump()
    pi.robot.set("edge_on", 1)
    pi.robot.set("edge_d", pi.robot.x + 40)
    assert not pi.link.clear(overrule=True)
    s = pi.link.status
    assert s and s.state == State.STOPPED and s.causes & ~Hazard.BUMP_LEFT


def test_a_second_program_cant_open_the_port() -> None:
    ours, theirs = os.openpty()
    try:
        first = Link.open(os.ttyname(theirs))
        with pytest.raises(serial.SerialException, match="exclusively"):
            Link.open(os.ttyname(theirs))
        first.drive(0, 0)  # and the first is none the worse
        assert os.read(ours, 200)
    finally:
        os.close(ours)
        os.close(theirs)
