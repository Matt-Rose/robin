"""The settings, as the adults' pages show and change them: settings.toml in the private
folder, which he reads when he's started.

    file = SettingsFile(folder, kept, now)
    with file.alone(by):                # nobody else is changing it meanwhile
        old = file.read()
        new = changed(folder, old, {"caps.day": "2.00"})    # or Cant
        file.write(old, new, marigold, record)

A change is all of it or none: a new file is written beside the old one, read by the
same loader as he uses, and put in its place in one step. The old one is kept beside the
record. Who changed what is written in the record before that step, with the new file's
name. So after a crash that name says how it went: while there's still a file called
that, nothing has changed. Design: agent/README.md, "What the pages ask of his mind".
"""

import fcntl
import hashlib
import os
import re
import time as clock
import tomllib
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from uuid import uuid4

from robin.agent.in_place import CantEdit, put, words
from robin.agent.passes import DOESNT_COUNT
from robin.agent.private import (
    SETTINGS,
    Person,
    Problem,
    Refused,
    Settings,
    load_settings,
)
from robin.agent.store import Store
from robin.between import Cant, Kind, Setting, Value

CHANGED = "Somebody has changed the settings since you looked. Look again."
BUSY = "Somebody else is changing the settings just now. Look again."
APPLIES = "A change counts from the next time that he's started."
COMMISSIONED = "commissioned"
_NEW = f".{SETTINGS}."  # what a new file's name begins with, until it's in its place


class NoRecord(Cant):
    """His record can't be used just now."""


class Edited(Cant):
    """Somebody has changed the file by hand, just now."""


# How to get at it for all or nothing, or NoRecord.
type Records = Callable[[], AbstractContextManager[Store]]


@dataclass(frozen=True)
class One:
    """One that the pages may show and change."""

    name: str  # its table and its field in the file
    field: str  # the one of `Settings` that it's in
    label: str
    means: str
    kind: Kind

    @property
    def path(self) -> tuple[str, ...]:
        return tuple(self.name.split("."))


# `commissioned` isn't here, because that has a page of its own. Nor is `screens`: that
# is measured in the room, and is no single value.
EACH = (
    One(
        "quiet.start",
        "quiet",
        "Quiet from",
        "From then on he answers only an adult, or somebody who may be in trouble.",
        Kind.TIME,
    ),
    One("quiet.end", "quiet", "Quiet until", "", Kind.TIME),
    One(
        "message.level",
        "level",
        "How serious it is when a phone rings",
        "3: only when somebody is needed now. 2: also what should be looked at today. "
        "1: everything that's worth noticing.",
        Kind.NUMBER,
    ),
    One(
        "message.to",
        "to",
        "Who is told",
        "It makes no difference yet: whoever has the phone app is told of everything.",
        Kind.SOME_OF,
    ),
    One(
        "goodbye",
        "goodbye",
        "Words that end a conversation",
        "Only if somebody says just that and nothing more.",
        Kind.WORD_LIST,
    ),
    One(
        "caps.day",
        "day",
        "The most that he may spend in a day",
        "In dollars. When it's gone he doesn't answer until the next day.",
        Kind.MONEY,
    ),
    One(
        "caps.month",
        "month",
        "The most that he may spend in a month",
        "In dollars. When it's gone he doesn't answer until the next month.",
        Kind.MONEY,
    ),
    One(
        "months_kept",
        "months_kept",
        "How many months a conversation is kept",
        "After its last word. Then it goes by itself, unless an adult still has "
        "something in it to read. What he remembers of it stays. With fewer months, "
        "what's older goes when he's next started, and can't be got back.",
        Kind.NUMBER,
    ),
)
_BY_NAME = {x.name: x for x in EACH}
_FORMS = {  # what each looks like, and how to say so
    Kind.TIME: (r"([01][0-9]|2[0-3]):[0-5][0-9]", "a time such as 19:30"),
    Kind.NUMBER: (r"[0-9]{1,4}", "a whole number"),
    Kind.MONEY: (r"[0-9]{1,6}(\.[0-9]{1,2})?", "an amount such as 1.50"),
}


@dataclass(frozen=True)
class Written:
    """The file, as it was read."""

    text: str

    @property
    def version(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


# ---- what they are ----


def _shown(settings: Settings, one: One) -> Value:
    x: object = getattr(settings, one.field)
    if one.kind is Kind.TIME:
        x = getattr(x, one.path[-1])
    match x:
        case time():
            return f"{x:%H:%M}"
        case tuple():
            return tuple(map(str, x))  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
        case int() | float() if one.kind is Kind.MONEY:
            return f"{x:.2f}" if round(x, 2) == x else str(x)
        case _:
            return str(x)


def each(folder: Path, old: Written) -> Sequence[Setting]:
    people, settings = read_settings(folder, old)
    adults = {p.id: p.name for p in people if p.adult}
    return [
        Setting(
            x.name,
            x.label,
            x.means,
            x.kind,
            _shown(settings, x),
            adults if x.kind is Kind.SOME_OF else {},
            costs_pass=x.field not in DOESNT_COUNT,
        )
        for x in EACH
    ]


def may_start(old: Written) -> bool:
    """Is he commissioned? Whatever is wrong with the rest, unless it isn't TOML."""
    try:
        return tomllib.loads(old.text).get(COMMISSIONED) is True
    except tomllib.TOMLDecodeError:
        raise Cant(
            f"{SETTINGS} in the private folder can't be read, so he can't start at "
            "all. Somebody has to put it right at the Mac."
        ) from None


# ---- a change, as text ----


@contextmanager
def plainly(folder: Path) -> Generator[None]:
    """What's wrong with a file there, as a Cant."""
    try:
        yield
    except Refused as e:
        raise Cant(mistakes(folder, e.problems)) from None


def read_settings(folder: Path, old: Written) -> tuple[Sequence[Person], Settings]:
    """Whatever is wrong with the files that have nothing to do with them."""
    with plainly(folder):
        return load_settings(folder, {SETTINGS: old.text})


def mistakes(folder: Path, problems: Sequence[Problem]) -> str:
    if not folder.is_dir():
        return "The private folder isn't there."
    files = ", ".join(sorted({p.file for p in problems}))
    return (
        f"There are mistakes in the private folder, in {files}. At the Mac, "
        "`pixi run agent-folder` says which."
    )


def changed(
    folder: Path, old: Written, values: Mapping[str, Value]
) -> tuple[Written, str]:
    """The file with those in it, which he could be started with, and what that changes,
    in words. Cant, if any of them won't do."""
    people, before = read_settings(folder, old)
    given = {_known(name): value for name, value in values.items()}
    new = _put(old, {one.path: _as_toml(one, value) for one, value in given.items()})
    try:
        _, after = load_settings(folder, {SETTINGS: new.text})
    except Refused as e:
        raise Cant(_refused(folder, e.problems)) from None
    names = {p.id: p.name for p in people}

    def said(settings: Settings, one: One) -> str:
        x = _shown(settings, one)
        return x if isinstance(x, str) else ", ".join(names.get(i, i) for i in x)

    different = [x for x in given if _shown(before, x) != _shown(after, x)]
    what = [f"{x.label}: {said(after, x)}. Was {said(before, x)}." for x in different]
    return new if what else old, " ".join(what)


def switched(old: Written, on: bool) -> tuple[Written, str]:
    """The file with only that changed. It isn't read by the loader: whatever is wrong
    with the rest, he can always be turned off."""
    what = "He may start by himself." if on else "He may not start by himself."
    return _put(old, {(COMMISSIONED,): "true" if on else "false"}), what


def _known(name: str) -> One:
    if name not in _BY_NAME:
        raise Cant("There's no such setting.")
    return _BY_NAME[name]


def _put(old: Written, values: Mapping[tuple[str, ...], str]) -> Written:
    try:
        return Written(put(old.text, values))
    except CantEdit as e:
        raise Cant(f"{SETTINGS}: {e}. Change it by hand, at the Mac.") from None


def _as_toml(one: One, value: Value) -> str:
    if one.kind not in _FORMS:
        if isinstance(value, str) or not all(x.strip() for x in value):
            raise Cant(f"{one.label}: it must be {one.kind}.")
        try:
            return words(value)
        except CantEdit:
            raise Cant(f"{one.label}: there's a letter that nobody can see.") from None
    form, like = _FORMS[one.kind]
    if not isinstance(value, str) or not re.fullmatch(form, value):
        raise Cant(f"{one.label}: it must be {like}.")
    if one.kind is Kind.TIME:
        return f"{value}:00"
    return f"{float(value):.2f}" if one.kind is Kind.MONEY else str(int(value))


def _refused(folder: Path, problems: Sequence[Problem]) -> str:
    """What the loader says about a value, with its label instead of where it is."""
    if any(p.file != SETTINGS for p in problems):
        return mistakes(folder, problems)
    said: list[str] = []
    for p in problems:
        labels = [x.label for x in EACH if f"{x.name}.".startswith(f"{p.field}.")]
        said.append(f"{labels[0] if labels else p.field}: {p.why.rstrip('.?')}.")
    return " ".join(said)


# ---- the file ----


class SettingsFile:
    def __init__(self, folder: Path, kept: Path, now: Callable[[], datetime]) -> None:
        self._folder, self._kept, self._now = folder, kept, now

    @property
    def _file(self) -> Path:
        """Where it really is, if it's only a link here."""
        return (self._folder / SETTINGS).resolve()

    def read(self) -> Written:
        try:
            with (self._folder / SETTINGS).open(encoding="utf-8", newline="") as f:
                return Written(f.read())  # with whatever line endings it has
        except OSError, UnicodeError:
            text = f"{SETTINGS} in the private folder isn't there, or can't be read."
            raise Cant(text) from None

    @contextmanager
    def alone(self, by: float, anyway: bool = False) -> Generator[None]:
        """Nobody else who asks for this changes it meanwhile. It's the folder that's
        locked, so there's nothing left behind, and a crash ends it. `anyway` goes on
        without, if somebody has had it for too long."""
        try:
            lock = os.open(self._folder, os.O_RDONLY)
        except OSError:
            raise Cant("The private folder isn't there, or can't be read.") from None
        try:
            while not (mine := _locked(lock)) and clock.monotonic() < by:
                clock.sleep(0.02)
            if not mine and not anyway:
                raise Cant(BUSY)
            yield
        finally:
            os.close(lock)

    def write(
        self,
        old: Written,
        new: Written,
        by: str,
        what: str,
        record: Records,
        ready: Callable[[Store], None] | None = None,
        anyway: bool = False,
    ) -> None:
        """Within alone(). `ready` is asked at the last moment, and raises Cant if it
        mayn't be done after all. `anyway` does it though it can't be written in the
        record."""
        file = self._file
        temporary = file.with_name(f"{_NEW}{uuid4().hex}.new")
        change: int | None = None
        try:
            _write(temporary, new.text, file.stat().st_mode & 0o777)
            try:
                with record() as store:
                    self._settle(store)
                    if ready is not None:
                        ready(store)
                    change = store.will_change(self._now(), by, what, temporary.name)
                self._sweep(temporary)
            except NoRecord:
                if not anyway:
                    raise
            if not anyway and not os.access(file, os.W_OK):
                raise Cant(f"{SETTINGS} in the private folder is locked.")
            with suppress(*[OSError] * anyway):
                self._keep(old, by)
            # Somebody may have edited it by hand. Nothing slow comes after this.
            if self.read() != old:
                raise Edited(CHANGED)
            os.replace(temporary, file)
        except BaseException as e:
            self._undo(temporary, change, record)
            if isinstance(e, OSError):
                text = f"{SETTINGS} can't be written. Is the disk full, or locked?"
                raise Cant(text) from None
            raise
        # It's done, whatever happens now. If this isn't written, the name says so.
        with suppress(NoRecord):
            _settled_on_disk(file.parent)
            if change is not None:
                with record() as store:
                    store.has_changed(change, True)

    def _undo(self, temporary: Path, change: int | None, record: Records) -> None:
        """Nothing has changed, and nothing says that it has. The record first: a file
        that's gone, while that still waits for it, would mean that it's in place."""
        if not temporary.exists():
            return
        if change is not None:
            try:
                with record() as store:
                    store.has_changed(change, False)
            except NoRecord:
                return  # the next one sees to both
        temporary.unlink(missing_ok=True)

    def not_done(self, store: Store) -> set[int]:
        """The changes that were only begun, and never made."""
        there = self._file.parent
        begun = store.half_changed().items()
        return {change for change, name in begun if (there / name).exists()}

    def _settle(self, store: Store) -> None:
        """Whatever a crash has left half said. Nobody else is at it now."""
        never = self.not_done(store)
        for change in store.half_changed():
            store.has_changed(change, change not in never)

    def _sweep(self, but: Path) -> None:
        """And the files of those, once the record doesn't wait for them any more."""
        for left in but.parent.glob(f"{_NEW}*.new"):
            if left != but:
                left.unlink(missing_ok=True)

    def _keep(self, old: Written, by: str) -> None:
        self._kept.mkdir(mode=0o700, parents=True, exist_ok=True)
        who = re.sub(r"[^a-z0-9_-]", "", by)
        when = f"{self._now():%Y-%m-%dT%H%M%S}"
        name = f"settings-{when}-before-{who}-{old.version[:8]}.toml"
        (self._kept / name).unlink(missing_ok=True)
        _write(self._kept / name, old.text, 0o600)


def _locked(folder: int) -> bool:
    try:
        fcntl.flock(folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _write(file: Path, text: str, mode: int) -> None:
    """A new file, and all of it on the disk."""
    made = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(made, "w", encoding="utf-8", newline="") as f:
        os.fchmod(f.fileno(), mode)
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def _settled_on_disk(folder: Path) -> None:
    with suppress(OSError):
        there = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(there)
        finally:
            os.close(there)
