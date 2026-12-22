"""Frames against the worked examples on waveshare.com/wiki/DDSM115, and the Pi link."""

import ctypes as C
import random

import pytest
from safety_sim import LIB, Robot

from robin.safety_link import State, crc16, decode, encode

EXAMPLES = {
    0: "01 64 00 00 00 00 00 00 00 50",
    50: "01 64 00 32 00 00 00 00 00 D3",
    -50: "01 64 FF CE 00 00 00 00 00 DA",
}


@pytest.mark.parametrize("rpm", EXAMPLES)
def test_speed_frames(rpm: int) -> None:
    out = C.create_string_buffer(10)
    LIB.t_motor_speed(out, 1, rpm)
    assert out.raw == bytes.fromhex(EXAMPLES[rpm])


def test_brake_frame() -> None:
    out = C.create_string_buffer(10)
    LIB.t_motor_brake(out, 1)
    assert out.raw == bytes.fromhex("01 64 00 00 00 00 00 FF 00 D1")


@pytest.mark.parametrize(
    "frame", ["01 74 00 00 00 00 00 00 00 04", "C8 64 00 00 00 00 00 00 00 DE"]
)
def test_checksum_on_other_published_frames(frame: str) -> None:
    b = bytes.fromhex(frame)
    assert LIB.t_crc8(b[:9], 9) == b[9]


def test_crc16_known_value() -> None:
    assert crc16(b"123456789") == 0x29B1


def test_packets_survive_any_payload() -> None:
    rnd = random.Random(0)
    for n in range(97):
        p = bytes(rnd.choice([0, 0, 1, 255, rnd.randrange(256)]) for _ in range(n))
        packet = encode(p)
        assert packet.count(0) == 1 and packet[-1] == 0
        if n:
            assert decode(packet[:-1]) == p


def test_fuzzing_the_link_never_starts_the_motors() -> None:
    rnd = random.Random(2)
    r = Robot()
    r.pi_alive = False
    for _ in range(400):
        r.feed(bytes(rnd.choice([0, 1, 2, 12, rnd.randrange(256)]) for _ in range(200)))
        r.run(10)
    assert r.state == State.PARKED and not r.contact


def test_random_commands_from_the_pi_are_survivable() -> None:
    """A Pi gone mad: valid messages, random content. The limits hold regardless."""
    rnd = random.Random(3)
    r = Robot(edge_on=1, edge_d=600)
    top = 0
    for _ in range(3000):
        r.feed(
            r.pi.command(
                rnd.randint(-32000, 32000) * rnd.randint(0, 1),
                rnd.randint(-32000, 32000) * rnd.randint(0, 1),
                rnd.random() < 0.9,
                rnd.randrange(8),
            )
        )
        r.pi_alive = False
        r.run(20)
        top = max(top, r.speed)
    assert r.overrun < 0 and top <= 303
