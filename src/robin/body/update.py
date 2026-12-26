"""When may he be updated? The installing itself is body/system/updater.py, another
program with more power than this one. They only talk through two files: it says what it
found, and this says which versions to leave out and when to begin.

Nothing is written to his card until the head has said that its updating light shows.
Design: body/README.md, "Updates".
"""

import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Protocol as Interface

from robin.body.wire import Held, Package, Stage, Update, Updates

ASLEEP = 600.0  # s that he has to have been asleep
EVERY = 0.5  # s between two looks at what the other program says
FRESH = 2.0  # s for which it believes `go`. As in updater.py
IGNORED = 10.0  # s from `go` to giving up, if it doesn't begin
DARK = 5.0  # s to wait for the light
AGAIN = 600.0  # s until the next try, when the light didn't come
REPEAT = 3600.0  # s until the Mac is told the same again. Its answer may be another
SILENT = 60.0  # s for the other program to say anything, after a start
PROGRAM = "robin"  # his own program, among the packages
REPAIR = "repair-"  # what the id of finishing an interrupted one starts with


@dataclass(frozen=True)
class Found:
    """What the installing program says."""

    stage: Stage = Stage.WAITING
    id: str = ""
    packages: tuple[Package, ...] = ()
    why: str = ""
    last: str = ""
    card: str = ""
    looked: float | None = None  # when, on the clock that every program shares


@dataclass(frozen=True)
class Answer:
    """What it's told. It believes `go` for 2 s only, and only for that id."""

    held: tuple[Held, ...] | None  # None: the Mac hasn't said, so fetch nothing
    go: str
    at: float  # on the clock that every program on the Pi shares


class Job(Interface):
    def read(self) -> Found | None: ...  # None: it isn't there, or makes no sense
    def write(self, a: Answer, /) -> None: ...
    def locked(self) -> bool: ...  # would the kernel refuse a write to the card?


class NoJob:
    """Where there's nothing to update, such as on a Mac."""

    def read(self) -> Found | None:
        return None

    def write(self, a: Answer, /) -> None:
        pass

    def locked(self) -> bool:
        return True


class Files:
    """The real one."""

    def __init__(
        self,
        found: Path = Path("/run/robin-update/state.json"),
        answer: Path = Path("/run/robin/update.json"),
        system: Path = Path("/"),
    ) -> None:
        self._found, self._answer, self._system = found, answer, system

    def read(self) -> Found | None:
        try:
            x: dict[str, Any] = json.loads(self._found.read_text())
            packages = tuple(Package(*map(str, p)) for p in x.pop("packages"))
            return Found(stage=Stage(x.pop("stage")), packages=packages, **x)
        except OSError, ValueError, TypeError, KeyError, AttributeError:
            return None

    def write(self, a: Answer, /) -> None:
        part = self._answer.with_suffix(".part")
        try:
            part.write_text(json.dumps(asdict(a)))
            part.replace(self._answer)
        except OSError:
            pass  # then it hears nothing, and does nothing

    def locked(self) -> bool:
        try:
            mounts = (self._system / "proc/mounts").read_text()
            m = re.search(r"^/dev/(\S+) /media/root-ro \S+ ro\b", mounts, re.M)
            if not m or not re.search(r"^overlayroot / overlay ", mounts, re.M):
                return False
            return (self._system / f"sys/class/block/{m[1]}/ro").read_text() == "1\n"
        except OSError:
            return False


class Updating:
    def __init__(self, job: Job, clock: Callable[[], float]) -> None:
        self._job, self._clock = job, clock
        self._started = clock()
        self._look_at = -math.inf
        self._found: Found | None = None
        self._mac: Updates | None = None  # what it last said, on this connection
        self._sleeping = True
        self._asleep = clock()  # since when
        self._wanted = math.inf  # since when the light has been
        self._not_before = -math.inf
        self._why = ""
        self._go = ""
        self._given = math.inf  # since when it may begin
        self._gave = -math.inf  # when it was last told so
        self._after: bool | None = None  # is the light still on from before a restart?
        self._told: Update | None = None
        self._told_at = -math.inf

    @property
    def light(self) -> bool:
        return bool(self._after) or self._wanted < math.inf

    @property
    def busy(self) -> bool:
        """His card is being written to, or it may have just begun. His name doesn't
        wake him, and the light stays."""
        if self._clock() - self._gave < FRESH + EVERY:
            return True
        return self._found is not None and self._found.stage is Stage.APPLYING

    def hear(self, m: Updates) -> None:
        self._mac = m

    def tick(self, asleep: bool, connected: bool, showing: bool, lit: bool) -> None:
        """`showing`: does the head say that it shows the updating light, whoever asked
        for it? `lit`: is that the answer to what this program asks for now?"""
        now = self._clock()
        if not connected:
            self._mac = self._told = None
        self._sleeping = asleep
        if not asleep:
            self._asleep = now
        if now >= self._not_before:
            self._why = (
                ""  # it's tried again, so the Mac hears that it's about to begin
            )
        looked = now >= self._look_at
        if looked:
            self._look_at = now + (EVERY if self._given == math.inf else EVERY / 10)
            self._found = self._job.read()
        f = self._found
        if self._after is None and showing:
            self._after = True  # the head carried on alone while the Pi restarted
        elif self._after is None and now > self._started + DARK:
            self._after = False
        if self._after and self._job.locked():
            silent = f is None and now > self._started + SILENT
            if silent or f is not None and not self.busy:
                self._after = False
        may = f is not None and self._may(f, now, connected)
        if self.busy or may and asleep:
            self._wanted = min(self._wanted, now)
        else:
            self._wanted = math.inf
        go = ""
        if f and may and asleep:
            if lit and now < self._given + IGNORED:
                go, self._why = f.id, ""
                self._given, self._gave = min(self._given, now), now
            elif lit:
                self._why = "it doesn't begin"
                self._wanted, self._not_before = math.inf, now + AGAIN
            elif now > self._wanted + DARK:
                self._why = "no light"
                self._wanted, self._not_before = math.inf, now + AGAIN
        if not go:
            self._given = math.inf
        if looked or go != self._go:
            held = self._mac.held if self._mac else None
            self._job.write(Answer(held, go, now))
        self._go = go

    def _may(self, f: Found, now: float, connected: bool) -> bool:
        if f.stage is not Stage.READY or now < self._not_before:
            return False
        if f.id.startswith(REPAIR) or all(p.name == PROGRAM for p in f.packages):
            return True  # the Mac isn't needed, and a new program may be what mends it
        return self._due(f, now) and self._mac is not None and self._mac.noted == f.id

    def _due(self, f: Found, now: float) -> bool:
        if f.stage is not Stage.READY or self._mac is None or now < self._not_before:
            return False
        if not self._sleeping:
            return False
        return self._mac.now or now - self._asleep >= ASLEEP

    def news(self) -> Update | None:
        """Something that the Mac hasn't heard. Call it only while connected."""
        f = self._found or Found()
        now = self._clock()
        ago = -1.0 if f.looked is None else now - f.looked
        u = Update(f.stage, f.id, f.packages, f.why, f.last, f.card, ago)
        if self._why and f.stage is Stage.READY:
            u = replace(u, why=self._why)
        elif self._due(f, self._clock()) or self._go:
            u = replace(u, stage=Stage.STARTING)
        same = self._told and replace(self._told, looked=ago)
        if u == same and now < self._told_at + REPEAT:
            return None
        self._told, self._told_at = u, now
        return u
