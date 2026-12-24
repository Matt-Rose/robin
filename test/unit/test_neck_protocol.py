"""The servo's messages, against the worked examples in Robotis' protocol 2.0 manual
(emanual.robotis.com/docs/en/dxl/protocol2/). Neither of our two versions made those."""

import ctypes as C

import pytest
from neck_sim import LIB

PING = "FF FF FD 00 01 03 00 01 19 4E"
PING_ANSWER = "FF FF FD 00 01 07 00 55 00 06 04 26 65 5D"
READ = "FF FF FD 00 01 07 00 02 84 00 04 00 1D 15"
READ_ANSWER = "FF FF FD 00 01 08 00 55 00 A6 00 00 00 8C C0"
WRITE = "FF FF FD 00 01 09 00 03 74 00 00 02 00 00 CA 89"
WRITE_ANSWER = "FF FF FD 00 01 04 00 55 00 A1 0C"


def built(function: str, *numbers: int) -> bytes:
    out = C.create_string_buffer(64)
    n = getattr(LIB, function)(out, *numbers)
    return out.raw[:n]


def parsed(data: bytes) -> tuple[list[tuple[int, int, int, bytes]], int]:
    """(id, error, alert, data) for each answer, and how many had a bad checksum."""
    out, bad = C.create_string_buffer(4096), C.c_int()
    n = LIB.dxl_parse(data, len(data), out, C.byref(bad))
    found: list[tuple[int, int, int, bytes]] = []
    rest = out.raw[:n]
    while rest:
        size = rest[3]
        found.append((rest[0], rest[1], rest[2], rest[4 : 4 + size]))
        rest = rest[4 + size :]
    return found, bad.value


def test_requests_match_the_makers_examples() -> None:
    assert built("dxl_ping", 1) == bytes.fromhex(PING)
    assert built("dxl_read", 1, 132, 4) == bytes.fromhex(READ)
    assert built("dxl_write", 1, 116, 4, 512) == bytes.fromhex(WRITE)


@pytest.mark.parametrize(
    "packet,data",
    [(PING_ANSWER, "06 04 26"), (READ_ANSWER, "A6 00 00 00"), (WRITE_ANSWER, "")],
)
def test_reads_the_makers_answers(packet: str, data: str) -> None:
    assert parsed(bytes.fromhex(packet)) == ([(1, 0, 0, bytes.fromhex(data))], 0)


def test_skips_its_own_words_coming_back() -> None:
    """One wire carries both directions, so every request is heard before its answer."""
    both = bytes.fromhex(READ + READ_ANSWER)
    assert parsed(both) == ([(1, 0, 0, b"\xa6\0\0\0")], 0)


@pytest.mark.parametrize("byte", range(4, 15))
def test_a_damaged_answer_is_refused_and_the_next_one_heard(byte: int) -> None:
    damaged = bytearray.fromhex(READ_ANSWER)
    damaged[byte] ^= 0x10
    found, _ = parsed(bytes(damaged) + bytes(60) + bytes.fromhex(READ_ANSWER))
    assert found == [(1, 0, 0, b"\xa6\0\0\0")]


def test_a_value_that_looks_like_a_header_is_escaped() -> None:
    packet = built("dxl_write", 1, 116, 4, 0x01FDFFFF)
    assert packet[10:15] == bytes.fromhex("FF FF FD FD 01")
    assert packet[5] == 10, "and the extra byte is counted"
    as_answer = bytearray(packet[:-2])
    as_answer[7:10] = b"\x55\x00\x74"  # the same data, as if a servo had sent it
    crc = 0
    for b in as_answer:
        crc ^= b << 8
        for _ in range(8):
            crc = (crc << 1 ^ (0x8005 if crc & 0x8000 else 0)) & 0xFFFF
    found, bad = parsed(bytes(as_answer) + crc.to_bytes(2, "little"))
    assert found == [(1, 0, 0, bytes.fromhex("74 FF FF FD 01"))] and bad == 0
