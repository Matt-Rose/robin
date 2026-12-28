"""How good the connection between the Mac and a body is: what's counted, and kept."""

import stat
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from robin.body import wifi
from robin.body.wire import Ping, Pong
from robin.interface.link import EVERY, FILE, LATE, Hour, Link, read
from robin.interface.measure_link import report

START = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
AHEAD = 5000.0  # s that his clock is ahead


class World:
    """A body that answers after `takes` s, or not at all while that's None."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.t = folder, 100.0
        self.takes: Callable[[int], float | None] = lambda n: 0.01
        self.signal: int | None = -60
        self.coming: list[tuple[float, Pong]] = []
        self.link = Link("robin-1", folder, lambda: self.t, self.now)

    def now(self) -> datetime:
        return START + timedelta(seconds=self.t - 100)

    def say(self, m: Ping) -> None:
        if (takes := self.takes(m.number)) is not None:
            at = self.t + takes / 2 + AHEAD
            self.coming.append((self.t + takes, Pong(m.number, at, self.signal)))

    def run(self, seconds: float) -> None:
        end = self.t + seconds
        while self.t < end - 1e-6:
            self.t = round(self.t + 0.01, 6)
            for due, pong in [x for x in self.coming if x[0] <= self.t + 1e-6]:
                self.coming.remove((due, pong))
                self.link.hear(pong)
            self.link.tick()

    def kept(self) -> list[Hour]:
        self.link.close()
        return read(self.folder)[0]


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path / "link")


def test_an_ordinary_time(world: World) -> None:
    world.link.here(world.say)
    world.run(100)
    [h] = world.kept()
    assert (h.hour, h.body) == ("2026-12-28T10:00+00:00", "robin-1")
    assert h.sent == pytest.approx(100 / EVERY, abs=3)
    assert (h.lost, h.late, h.breaks, h.away) == (0, 0, 0, None)
    assert h.middle == h.p99 == h.worst == pytest.approx(0.01, abs=1e-3)
    assert (h.weakest, h.signal) == (-60, -60)
    assert h.silence and h.silence.seconds < 2 * EVERY


def test_a_few_slow_answers_dont_hide_in_the_middle(world: World) -> None:
    world.takes = lambda n: 0.4 if n % 20 == 0 else 0.01
    world.link.here(world.say)
    world.run(100)
    [h] = world.kept()
    assert h.middle == pytest.approx(0.01, abs=1e-3)
    assert h.p99 == h.worst == pytest.approx(0.4, abs=1e-3)
    assert h.late == h.sent // 20


def test_what_hadnt_come_back_when_it_broke_was_lost(world: World) -> None:
    world.link.here(world.say)
    world.run(10)
    world.takes = lambda n: None
    world.run(2)
    world.link.gone()
    world.run(30)
    world.takes = lambda n: 0.01
    world.link.here(world.say)
    world.run(10)
    [h] = world.kept()
    assert h.lost == pytest.approx(2 / EVERY, abs=1) and h.breaks == 1
    assert h.silence and h.silence.seconds == pytest.approx(2, abs=0.3)
    assert h.silence.began in ("2026-12-28T10:00:09+00:00", "2026-12-28T10:00:10+00:00")
    assert h.away and h.away.seconds == pytest.approx(30, abs=0.1)
    assert h.away.began == "2026-12-28T10:00:12+00:00"


def test_an_answer_from_before_it_broke_counts_for_nothing(world: World) -> None:
    world.link.here(world.say)
    world.link.tick()
    [(_, old)] = world.coming
    world.link.gone()
    world.link.here(world.say)
    world.link.hear(old)
    assert world.link.difference() is None
    [h] = world.kept()
    assert (h.sent, h.lost) == (1, 1)


def test_each_hour_has_its_own_line(world: World) -> None:
    world.t += 3590
    world.link.here(world.say)
    world.run(5)
    world.signal = -80
    world.run(15)
    a, b = world.kept()
    assert (a.hour[11:13], b.hour[11:13]) == ("10", "11")
    assert (a.weakest, a.signal, b.signal) == (-80, -70, -80)


def test_an_hour_without_him_leaves_no_line(world: World) -> None:
    world.link.here(world.say)
    world.run(1)
    world.link.gone()
    world.t += 3 * 3600
    world.link.tick()
    world.link.here(world.say)
    a, b = world.kept()
    assert (a.hour[11:13], b.hour[11:13]) == ("10", "13")
    assert b.away and b.away.seconds == pytest.approx(3 * 3600, abs=1)


def test_a_mac_that_was_held_up_says_so(world: World) -> None:
    """Or its own pause would look like the network's."""
    world.link.here(world.say)
    world.run(5)
    world.t += 3
    world.run(5)
    [h] = world.kept()
    assert h.stalled == pytest.approx(3 - EVERY, abs=0.1)


def test_how_far_apart_the_clocks_are(world: World) -> None:
    """From a quick answer. A slow one may have been slow on one way only."""
    world.takes = lambda n: 0.01 if n == 30 else 0.5
    world.link.here(world.say)
    world.run(10)
    found = world.link.difference()
    assert found
    ahead, wrong = found
    assert ahead == pytest.approx(AHEAD, abs=0.006) and wrong < 0.01


def test_only_its_owner_can_read_it(world: World) -> None:
    assert stat.S_IMODE((world.folder / FILE).stat().st_mode) == 0o600
    assert stat.S_IMODE(world.folder.stat().st_mode) == 0o700


def test_a_line_that_was_cut_off_spoils_no_other(world: World) -> None:
    world.link.here(world.say)
    world.run(2)
    world.link.close()
    with (world.folder / FILE).open("a") as f:
        f.write('{"hour": "2026-12\n[]\n')
    hours, bad = read(world.folder)
    assert (len(hours), bad) == (1, 2)
    assert "2 lines couldn't be read" in report(world.folder)


def test_the_report(world: World, tmp_path: Path) -> None:
    assert report(tmp_path) == "Nothing has been measured yet."
    world.takes = lambda n: 0.4 if n % 20 == 0 else 0.01
    world.link.here(world.say)
    world.run(60)
    world.link.gone()
    world.run(90)
    world.link.here(world.say)
    world.run(5)
    world.link.close()
    text = report(world.folder)
    assert "28 December 2026, robin-1" in text
    assert "10 ms to 10 ms there and back, 400 ms at worst" in text
    assert "ended once, and he was gone for 90 s at most" in text
    assert "weakest signal -60 dBm" in text and "held up" not in text


def test_late_means_the_same_as_when_somebody_carries_him_round() -> None:
    assert LATE == wifi.LATE
