"""How good is the connection between the Mac and a body, hour after hour? He'll be
steered from the Mac, so weeks of these figures say whether that can work. The Pi keeps
nothing, so they're kept here. Numbers and times only: nothing that was said or seen.

A small numbered message goes to him a few times a second, and he sends it straight
back. It waits in the same queue as his voice, so it takes as long as a word would.

**Whoever has the connection must** call `here` when he calls in, `tick` at least every
EVERY, `hear` for each Pong, `gone` when he goes, and `close` at the end.
"""

import json
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import median
from typing import Any

from robin.body.wire import Ping, Pong
from robin.shared.times import percentile

FOLDER = Path("~/Library/Application Support/robin/link")
FILE = "hours.jsonl"
EVERY = 0.25  # s between two
LATE = 0.15  # s. As `pixi run wifi` counts it, so that the two can be compared
RECENT = 80  # answers that the clocks are compared by. 20 s: they drift apart


@dataclass(frozen=True)
class Worst:
    seconds: float
    began: str  # when, in UTC


@dataclass(frozen=True)
class Hour:
    """One body's, or the part of one in which this program ran. All times are in s."""

    hour: str  # when it began, in UTC
    body: str
    sent: int  # that came back, or were lost
    lost: int  # the connection broke before they came back
    late: int  # of those that came back
    middle: float | None  # half of them took this or less. None: none came back
    p99: float | None
    worst: float | None
    weakest: int | None  # dBm. None: the Pi couldn't tell
    signal: float | None  # the middle one
    breaks: int  # times that the connection ended
    silence: Worst | None  # the longest between two answers, while he was connected
    away: Worst | None  # the longest without him. He may only have been switched off
    stalled: float  # the longest that this program itself was held up


@dataclass
class _Now:
    hour: str
    took: list[float] = field(default_factory=list[float])
    signals: list[int] = field(default_factory=list[int])
    lost: int = 0
    breaks: int = 0
    silence: Worst | None = None
    away: Worst | None = None
    stalled: float = 0


def _longer(a: Worst | None, b: Worst | None) -> Worst | None:
    return max((x for x in (a, b) if x), key=lambda x: x.seconds, default=None)


class Link:
    """One body's connection, through all the times that it breaks."""

    def __init__(
        self,
        body: str,
        folder: Path,
        clock: Callable[[], float],
        now: Callable[[], datetime],
    ) -> None:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._file = folder / FILE
        self._file.touch(mode=0o600)
        self._body, self._clock, self._now = body, clock, now
        self._say: Callable[[Ping], None] | None = None
        self._number = 0  # never used again, so an old answer can't pass for a new one
        self._asked: dict[int, float] = {}
        self._due = self._ticked = 0.0
        self._heard = self._left = (0.0, "")  # when, by both clocks
        self._been = False
        self._recent: deque[tuple[float, float]] = deque(maxlen=RECENT)
        self._in = _Now(self._this_hour())

    def here(self, say: Callable[[Ping], None]) -> None:
        self._turn()
        t, at = self._clock(), self._at()
        if self._been:
            self._in.away = _longer(self._in.away, self._since(self._left))
        self._been, self._say = True, say
        self._heard, self._due, self._ticked = (t, at), t, t
        self._recent.clear()  # he may have started again, and his clock with him

    def tick(self) -> None:
        self._turn()
        if self._say is None:
            return
        t = self._clock()
        self._in.stalled = max(self._in.stalled, t - self._ticked - EVERY)
        self._ticked = t
        if t >= self._due:
            self._number += 1
            self._asked[self._number] = t
            self._due = t + EVERY
            self._say(Ping(self._number))

    def hear(self, m: Pong) -> None:
        self._turn()
        asked = self._asked.pop(m.number, None)
        if asked is None:
            return  # somebody else's
        t = self._clock()
        took = t - asked
        self._in.took.append(took)
        if m.signal is not None:
            self._in.signals.append(m.signal)
        self._recent.append((took, m.at - (asked + t) / 2))
        self._in.silence = _longer(self._in.silence, self._since(self._heard))
        self._heard = t, self._at()

    def gone(self) -> None:
        if self._say is None:
            return
        self._turn()
        self._say = None
        self._in.lost += len(self._asked)
        self._in.breaks += 1
        self._asked.clear()
        self._in.silence = _longer(self._in.silence, self._since(self._heard))
        self._left = self._clock(), self._at()

    def difference(self) -> tuple[float, float] | None:
        """How far his clock is ahead of this one, and by how much that may be wrong, in
        s. From the quickest of the last answers: a slow one can't say which way was
        slow."""
        if not self._recent:
            return None
        took, ahead = min(self._recent)
        return ahead, took / 2

    def close(self) -> None:
        """What's still on its way wasn't lost, so it isn't counted."""
        self._write()
        self._in = _Now(self._this_hour())

    def _this_hour(self) -> str:
        return f"{self._now().astimezone(UTC):%Y-%m-%dT%H:00+00:00}"

    def _at(self) -> str:
        return f"{self._now().astimezone(UTC):%Y-%m-%dT%H:%M:%S+00:00}"

    def _since(self, then: tuple[float, str]) -> Worst:
        return Worst(round(self._clock() - then[0], 3), then[1])

    def _turn(self) -> None:
        if (hour := self._this_hour()) != self._in.hour:
            self._write()
            self._in = _Now(hour)

    def _write(self) -> None:
        x = self._in
        if not (x.took or x.lost or x.breaks or x.away):
            return
        hour = Hour(
            x.hour,
            self._body,
            len(x.took) + x.lost,
            x.lost,
            sum(t > LATE for t in x.took),
            round(median(x.took), 4) if x.took else None,
            round(percentile(x.took, 0.99), 4) if x.took else None,
            round(max(x.took), 4) if x.took else None,
            min(x.signals, default=None),
            median(x.signals) if x.signals else None,
            x.breaks,
            x.silence,
            x.away,
            round(x.stalled, 3),
        )
        with self._file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(hour)) + "\n")


def read(folder: Path) -> tuple[list[Hour], int]:
    """All that was kept, and how many lines of it couldn't be read."""
    hours: list[Hour] = []
    bad = 0
    try:
        lines = (folder / FILE).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return [], 0
    for line in lines:
        try:
            x: dict[str, Any] = json.loads(line)
            for name in ("silence", "away"):
                x[name] = Worst(**x[name]) if x[name] else None
            hours.append(Hour(**x))
        except ValueError, TypeError, KeyError:
            bad += 1  # cut off when the Mac lost its power, say
    return hours, bad


def by_day(hours: list[Hour]) -> dict[tuple[date, str], list[Hour]]:
    """By the Mac's own day, and the body."""
    days: dict[tuple[date, str], list[Hour]] = {}
    for h in hours:
        day = datetime.fromisoformat(h.hour).astimezone().date()
        days.setdefault((day, h.body), []).append(h)
    return days
