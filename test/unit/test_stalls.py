"""Whether the Mac's own network held something up: stalls.py."""

import asyncio
from pathlib import Path

import pytest
from stalls import Stalls


def _heard(*replies: tuple[float, float]) -> Stalls:
    """Replies at these times, in s, after so many ms."""
    times = iter([at for at, _ in replies])
    stalls = Stalls(lambda: next(times))
    for _, took in replies:
        stalls.hears(f"64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time={took} ms\n")
    return stalls


def test_replies_that_come_together_are_one_stall() -> None:
    late = [(3.0, 1900.0), (3.0, 1700.0), (3.0, 1500.0), (3.01, 150.0)]
    stalls = _heard((1.0, 4.0), *late, (3.2, 5.0), (9.0, 500.0), (9.2, 3.0))
    [(a, b), (c, d)] = stalls.found
    assert [a, b, c, d] == pytest.approx([1.1, 3.01, 8.5, 9.0])  # pyright: ignore[reportUnknownMemberType]
    assert "2 stalls" in str(stalls) and "1.9 s at worst" in str(stalls)


def test_how_much_of_a_wait_was_one() -> None:
    stalls = _heard((3.0, 2000.0), (6.0, 1000.0))
    found = [stalls.between(*x) for x in ((0, 1), (2, 4), (0, 9), (2, 5.5))]
    assert found == [0, 1, 3, 1.5]


def test_a_good_network_has_none() -> None:
    assert "no stalls, in 2 pings" in str(_heard((1.0, 4.0), (2.0, 80.0)))


def test_what_isnt_a_reply_is_nothing() -> None:
    stalls = Stalls(lambda: 0.0)
    stalls.hears("Request timeout for icmp_seq 7\n")
    assert stalls.replies == 0 and "nobody knows" in str(stalls)


@pytest.mark.parametrize("missing", ["router", "ping", "both"])
def test_without_a_router_or_ping_it_goes_on(tmp_path: Path, missing: str) -> None:
    nowhere = str(tmp_path / "nothing")
    says = "true" if missing == "router" else "echo"
    router = [nowhere] if missing == "both" else [says, "gateway: 192.0.2.1"]
    stalls = Stalls(lambda: 0.0)
    asyncio.run(stalls.watch(router, nowhere))
    assert stalls.found == []


def test_it_reads_what_ping_says(tmp_path: Path) -> None:
    ping = tmp_path / "ping"
    ping.write_text('#!/bin/sh\necho "from $3: time=450.5 ms"\n')
    ping.chmod(0o755)
    stalls = Stalls(lambda: 10.0)
    asyncio.run(stalls.watch(["echo", "gateway: 192.0.2.1"], str(ping)))
    assert stalls.found == [(9.5495, 10.0)]
