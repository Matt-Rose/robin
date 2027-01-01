"""Copies of his record outside this Mac, so that he can be put on another one with his
memories if this one is lost. `agent/README.md`, "If the Mac is lost".

    troubles = each_night(store, folder, there, now)
    words = purge(store, folder, there, now)       # an adult has just deleted something

`there` is a folder that something else keeps a copy of, such as iCloud Drive, and the
key that the copies are sealed with: sealed.py. It only ever gets finished files, and
nothing that can be read without the key. A record that's in use is several files that
have to match, and they'd be sent one by one.

The last 7 are kept, and one from each of the 4 weeks before. But once an adult has
deleted something, all go that may still have it, as soon as there's a new one. So they
do when the file of somebody's voice or face is gone, whoever deleted it. Those numbers
go with the record: beside.py.

A file's name has the date for people, and for the program the record that it's a copy
of and the number of the night. Clocks are sometimes wrong, so nothing goes by the date.
And another record's copies are never touched: a new Mac's first one may be empty.
"""

import fcntl
import filecmp
import os
import re
import shutil
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic, sleep

from robin.agent import beside
from robin.agent.sealed import NotWhole, WrongKey, seal, unseal
from robin.agent.store import Store
from robin.between import QUIET
from robin.shared.config import Copies, Key, load_key

LAST = 7  # copies that are kept
WEEKS = 4  # before those, with one from each
NIGHTS = 3  # that it fails before the adults hear of it
KEY = 16  # letters that a key has at least. A shorter one could be guessed
PATIENCE = 10.0  # s for a folder that may not be on this Mac, or for another program
WORDS = (
    f"For {NIGHTS} nights, the copies of Robin's record outside his Mac couldn't be"
    " brought up to date. On the Mac, pixi run agent-copy says why."
)
UNREADABLE = (
    "Robin knows somebody's voice or face by a file that can't be read. So it isn't in"
    " the copy of him outside this Mac, and he may not know them any more. He can learn"
    " them again."
)
OUT = (
    "It's out of the copies outside this Mac too, but iCloud may keep a deleted file"
    " for up to 30 days."
)
NOT_OUT = (
    "The copies outside this Mac still have it, because they couldn't be changed just"
    " now. That's tried again each night."
)
NOT_HIS = (
    "But there are copies of another record of his in that folder, and nothing is ever"
    " deleted from those. pixi run agent-restore says which."
)
STILL_ASIDE = (
    "Records that were moved aside when he was put back may still have it. They're"
    " beside his record, in the folders that begin with moved-aside, and only you can"
    " delete them."
)
ASIDE = "moved-aside-"  # and the time: copies.py
_TYPED = ".typed"  # on the end of the key file's name: `typed`
_LOCK = "copies.lock"  # beside the record, held by whoever is making one
_LOCAL = "copy-to-send.db"  # beside it too, until it's sealed
_SEALED = "copy-to-send.sealed"  # and this, until it's there
_HALF = ".tmp"  # on the end of a name, until all of it is there
_NAME = re.compile(r"robin-(\d{4}-\d\d-\d\d)-([0-9a-f]{8})-(\d{4,})\.sealed")


class NoCopy(Exception):
    """Its text is for the adults."""


class NeverTyped(NoCopy):
    pass


class LeftOut(Exception):
    """The copy is good, and something isn't in it."""


@dataclass(frozen=True)
class Made:
    others: Collection[str] = ()  # the names of records there that aren't his
    unreadable: Collection[str] = ()  # files of numbers that aren't in it


@dataclass(frozen=True, order=True)
class Named:
    night: int  # the first that was ever copied is 1
    day: date  # by that Mac's clock
    record: str

    def __str__(self) -> str:
        return f"robin-{self.day.isoformat()}-{self.record}-{self.night:04}.sealed"


def copies(there: Path) -> dict[Named, Path]:
    """The finished ones. Anything else in that folder is somebody else's."""
    found: dict[Named, Path] = {}
    for file in there.iterdir():
        if (m := _NAME.fullmatch(file.name)) is not None:
            with suppress(ValueError):  # no such date
                found[Named(int(m[3]), date.fromisoformat(m[1]), m[2])] = file
    return found


def kept(ages: Collection[int]) -> set[int]:
    """An age is in nights. Of each week it's the oldest that stays, because the next
    night that's the one which moves on into the week before."""
    stay = {a for a in ages if a < LAST}
    for week in range(1, WEEKS + 1):
        some = [a for a in ages if LAST * week <= a < LAST * (week + 1)]
        stay |= set(sorted(some)[-1:])
    return stay


def _old(
    found: Collection[Named], this: Named, before: Mapping[str, int]
) -> Collection[Named]:
    """Of the copies that are his, those that needn't be kept. Each record has counted
    its own nights, so each goes by itself. The newest of one that he was put back from
    or over is as old as the nights since then."""
    old: list[Named] = []
    for record in {this.record, *before}:
        some = [x for x in found if x.record == record]
        since = this.night - before.get(record, this.night)
        ages = {x: since + max(some).night - x.night for x in some}
        stay = kept(ages.values())
        old += [x for x, age in ages.items() if age not in stay]
    return old


def copy(
    store: Store,
    folder: Path,
    there: Path,
    key: Key,
    today: date,
    usual: bool = True,
) -> Made:
    """Makes tonight's, and then takes away what isn't kept. If it raises, no copy that
    was there before is any worse. `folder` is the record's. Unless `there` is the
    `usual` place, it's only a copy: nothing goes from there, now or later. Nor does
    anything of the `others`, as far as this record knows them."""
    text = key.reveal()
    if len(text) < KEY or not (text.isascii() and text.isprintable()):
        raise NoCopy(f"The key needs {KEY} letters or more, without accents")
    lock = _Alone(folder)
    local, sealed = folder / _LOCAL, folder / _SEALED
    try:
        local.unlink(missing_ok=True)  # from one that was stopped half way
        local.touch(mode=0o600)  # or SQLite would let others on this Mac read it
        numbers = _numbers(store, folder)
        deleted = store.copy_to_send(local, numbers.files, usual)
        _seal(local, sealed, key)
        mine, before = store.known_as
        this = Named(store.next_copy(today), today, mine)
        lock.within(PATIENCE, lambda late: _send(sealed, there, this, late))
        if not usual:
            return Made(unreadable=numbers.unreadable)
        store.copy_sent(this.night, today)
        everything = store.to_purge
        others = lock.within(
            PATIENCE, lambda late: _tidy(there, this, before, everything, late)
        )
        store.copied(deleted)
        return Made(others, numbers.unreadable)
    finally:
        local.unlink(missing_ok=True)
        sealed.unlink(missing_ok=True)
        lock.close()


def _numbers(store: Store, folder: Path) -> beside.Found:
    """And the record hears of those that are gone, as of anything that's deleted."""
    found = beside.found(folder)
    store.numbers_gone(found.gone(store.copied_numbers))
    return found


def key_of(file: Path) -> Key:
    """Only one that somebody has typed as they've kept it. If the file was spoilt or
    changed since, every copy from then on would be one that nobody can open."""
    key = load_key(file)
    try:
        unseal(file.with_name(file.name + _TYPED).read_bytes(), key)
    except FileNotFoundError:
        raise NeverTyped(
            f"Nobody has typed the key in {file} yet, to show that they've kept it."
            " Run: pixi run agent-copy"
        ) from None
    except WrongKey, NotWhole:
        raise NoCopy(
            f"The key in {file} isn't the one that was typed. Put that one back. Or if"
            " it's meant to be a new one, run: pixi run agent-copy --new-key"
        ) from None
    return key


def typed(file: Path, key: Key) -> None:
    """Somebody has just typed the key that's in there."""
    proof = file.with_name(file.name + _TYPED)
    proof.touch(mode=0o600)
    proof.write_bytes(seal(b"", key))


class _Alone:
    """Whoever has this is the only one that's making a copy, from the first step to the
    last. Two at once could each take the other's half for a whole one, or each delete
    the other's as an old one."""

    def __init__(self, folder: Path) -> None:
        (folder / _LOCK).touch(mode=0o600)
        self._file = (folder / _LOCK).open("a")
        self._changing = Lock()
        self._late = Event()
        by = monotonic() + PATIENCE
        while True:
            try:
                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                if monotonic() >= by:
                    self._file.close()
                    raise NoCopy("Another copy is still being made") from None
                sleep(0.05)

    def close(self) -> None:
        """If something is late, it's still at it, and nobody else may begin."""
        if not self._late.is_set():
            self._file.close()

    def within[T](self, limit: float, do: Callable[[Event], T]) -> T:
        """A folder in iCloud Drive can keep whoever asks waiting, for a permission that
        nobody sees, say. Then he goes on without. `do` hears that it's late."""
        done, found, wrong = Event(), list[T](), list[Exception]()

        def run() -> None:
            try:
                found.append(do(self._late))
            except Exception as e:
                wrong.append(e)
            with self._changing:
                done.set()
                if self._late.is_set():
                    self._file.close()

        Thread(target=run, daemon=True).start()
        done.wait(limit)
        with self._changing:
            if not done.is_set():
                self._late.set()
                raise NoCopy(f"The folder didn't answer for {limit:.0f} seconds")
        if wrong:
            raise wrong[0]
        return found[0]


def _seal(local: Path, sealed: Path, key: Key) -> None:
    """And it's opened again, because nobody would find out until the Mac is lost."""
    data = local.read_bytes()
    sealed.write_bytes(seal(data, key))
    if unseal(sealed.read_bytes(), key) != data:
        raise NoCopy("The sealed copy can't be opened again")


def _send(sealed: Path, there: Path, this: Named, late: Event) -> None:
    if not there.is_dir():
        # It's never made here. With iCloud off, that would look as if it worked.
        raise NoCopy(f"There's no folder {there}")
    half = there / f"{this}{_HALF}"
    try:
        half.unlink(missing_ok=True)
        half.touch(mode=0o600)
        shutil.copyfile(sealed, half)
        with half.open("rb") as f:
            os.fsync(f.fileno())
        if not filecmp.cmp(sealed, half, shallow=False):
            raise NoCopy("The copy isn't the same as what was copied")
        if late.is_set():
            raise NoCopy("Nobody waits for it any more")
        half.replace(there / str(this))
    finally:
        half.unlink(missing_ok=True)


def _tidy(
    there: Path, this: Named, before: Mapping[str, int], everything: bool, late: Event
) -> Collection[str]:
    """Only of this record, and of those that it was put back from or over. If
    everything has to go, that's also what iCloud has renamed, and what was left half
    done. Whose the others are."""
    found = copies(there)
    if this not in found:
        raise NoCopy("The new copy is gone again, so no old one goes")
    records = {this.record, *before}
    his = [x for x in found if x.record in records]
    old = {found[x] for x in (his if everything else _old(his, this, before))}
    for record in records:
        half = "*" if everything else f"*{_HALF}"
        old |= {*there.glob(f"robin-*-{record}-{half}")}
    stuck: list[OSError] = []
    for file in old - {there / str(this)}:
        if late.is_set():
            break
        try:
            file.unlink(missing_ok=True)
        except OSError as e:
            stuck.append(e)
    if stuck:
        raise NoCopy(f"An old copy couldn't be deleted: {stuck[0]}")
    return {x.record for x in found} - records


def each_night(
    store: Store, folder: Path, there: Copies, now: datetime
) -> Sequence[Exception]:
    """What went wrong. He carries on, and after some nights the adults hear of it."""
    try:
        made = copy(store, folder, there.folder, key_of(there.key), now.date())
        if not made.unreadable:
            return ()
        # Once a month. It doesn't say whose: that would stay when they're forgotten.
        which = f"{len(made.unreadable)} files of numbers can't be read, {now:%Y-%m}"
        store.news(now, which, UNREADABLE, QUIET)
        return (LeftOut(f"{len(made.unreadable)} files of numbers can't be read"),)
    except Exception as e:
        first = e
    try:
        nights, since = store.not_copied(now.date())
        if nights >= NIGHTS:
            store.news(now, f"no copy elsewhere since {since}", WORDS, QUIET)
    except Exception as e:  # a record that can't hold even that: nightly.py tells them
        return first, e
    return (first,)


def purge(store: Store, folder: Path, there: Copies, now: datetime) -> str:
    """An adult has just deleted something, or had a voice or face forgotten. What to
    tell them of the copies. If it can't be done now, the record knows, and it's done
    with the next copy."""
    try:
        _numbers(store, folder)
        key = key_of(there.key)
        made = copy(store, folder, there.folder, key, now.date())
    except Exception:
        return NOT_OUT
    return f"{OUT} {NOT_HIS}" if made.others else OUT


def still_aside(folder: Path) -> str:
    """Records that nobody deletes anything from. "", if there are none."""
    return STILL_ASIDE if any(folder.glob(f"{ASIDE}*")) else ""
