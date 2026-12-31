"""For the adults: copies of his record outside this Mac, and getting him back.

pixi run agent-copy                  # makes one now, and lists those that there are
pixi run agent-restore               # says what it would do, and does nothing
pixi run agent-restore --yes         # puts him back as he was in the newest copy
pixi run agent-restore --date 2026-12-24        # or in that one
pixi run agent-restore --record 0f3a9c21        # if there are copies of two records
pixi run agent-restore --backup 2026-12-24      # or in a backup on this Mac
pixi run agent-restore --from FOLDER            # on a Mac that has never had him
pixi run agent-copy --stand-in --to FOLDER      # tries it, with the stand-in's record
pixi run agent-restore --stand-in --from FOLDER

Nothing is ever overwritten: a record that's here is moved aside. `agent/README.md`,
"If the Mac is lost".
"""

import argparse
import fcntl
import shutil
import sqlite3
import sys
from collections.abc import Collection, Generator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

from robin.agent.elsewhere import ASIDE, Named, copies, copy
from robin.agent.store import BACKUPS, HOME, LOCK, VERSION, Store, names_before
from robin.shared.config import BadConfig, load_config

RECORD = "robin.db"
SINCE = 19  # the version whose record knows of its copies
# Files that SQLite may keep beside a record. One that's left behind would be taken for
# the next record's, and ruin it.
BESIDE = ("-journal", "-wal", "-shm")
# What SQLite says of a file that's there, and isn't a whole record. Anything else means
# that it couldn't be asked: iCloud has it, say, and there's no Wi-Fi.
_BAD = {sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_ERROR}
BACK = "An adult has deleted something since that copy was made, and it's in there."
UNKNOWN = (
    "The record that was here can't be read. So nobody can tell which copies are of"
    " it, or whether something that was deleted is still in them: look at the folder."
    " And something that an adult had deleted since may be in his record again."
)
_STAGE = "restoring"  # beside the record, until it's ready


class CantRestore(Exception):
    """Its text is for the adults. Nothing has been changed."""


@dataclass(frozen=True)
class Known:
    """What a record knows of the copies."""

    names: Collection[str] = ()  # what they call it, and called it earlier
    deleted: int = 0  # how often adults had deleted something
    owes: bool = False  # and not all of that is out of the copies


@dataclass(frozen=True)
class Restored:
    aside: Path | None  # where the record is that was here
    # Nobody could read that one. So its copies aren't his, as far as he knows.
    unknown: bool
    back: bool  # something is in it again that an adult has deleted since


@dataclass(frozen=True)
class Copy:
    file: Path
    named: Named
    version: int
    conversations: int
    notes: int
    known: Known

    @property
    def owes(self) -> bool:
        return self.known.owes

    def __str__(self) -> str:
        return (
            f"{self.named.day:%-d %B %Y}, with {self.conversations} conversations and"
            f" {self.notes} notes"
        )


def opened(file: Path, named: Named) -> Copy | None:
    """None: it isn't whole. CantRestore: nobody can tell now. Nothing is written beside
    it."""
    try:
        only = f"{file.resolve(strict=True).as_uri()}?mode=ro&immutable=1"
        with closing(sqlite3.connect(only, uri=True)) as db:
            [found] = db.execute("PRAGMA integrity_check(1)").fetchone()
            if found != "ok":
                return None
            [version] = db.execute("PRAGMA user_version").fetchone()
            talks, notes = (
                db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("conversations", "notes")
            )
            return Copy(file, named, version, talks, notes, _known(db, version))
    except (sqlite3.Error, OSError) as e:
        if getattr(e, "sqlite_errorcode", 0) & 0xFF in _BAD:
            return None
        raise CantRestore(
            f"{file.name} can't be read just now. If it's in iCloud and not on this"
            " Mac, open its folder in Finder and wait until it has come."
        ) from e


def _known(db: sqlite3.Connection, version: int) -> Known:
    if version < SINCE:
        return Known()
    sql = "SELECT record, before, deleted, deleted > purged FROM elsewhere"
    name, before, deleted, owes = db.execute(sql).fetchone()
    return Known([name, *names_before(before)], deleted, bool(owes))


def choose(
    there: Path, day: date | None = None, record: str | None = None
) -> tuple[Copy, Sequence[Named]]:
    """The newest that's whole, or that day's, and which were passed over. If there are
    copies of more than one record, and none of them came after all the others, only a
    person can say which is really his."""
    if not there.is_dir():
        raise CantRestore(f"There's no folder {there}")
    found = {
        x: file
        for x, file in copies(there).items()
        if day in (None, x.day) and record in (None, x.record)
    }
    records = {x.record for x in found}
    if len(records) > 1:
        newest = [opened(found[x], x) for x in _newest_of(found)]
        last = [c for c in newest if c and records <= {*c.known.names}]
        if len(last) != 1:
            raise CantRestore(_which(newest))
        found = {x: f for x, f in found.items() if x.record == last[0].named.record}
    bad: list[Named] = []
    for x in sorted(found, reverse=True):
        this = opened(found[x], x)
        if this is None:
            bad.append(x)
        else:
            return _usable(this), bad
    if bad:
        raise CantRestore("No copy there is whole.")
    which = "" if day is None else "from that day "
    raise CantRestore(f"There's no copy {which}in {there}")


def backup(folder: Path, day: date) -> Copy:
    """One that nightly.py made, beside the record."""
    file = folder / BACKUPS / f"robin-{day.isoformat()}.db"
    if not file.exists():
        raise CantRestore(f"There's no backup from that day in {file.parent}")
    this = opened(file, Named(0, day, ""))
    if this is None:
        raise CantRestore("That backup isn't whole.")
    # What it owed then says nothing of the copies that there are now.
    return replace(_usable(this), known=replace(this.known, owes=False))


def _usable(this: Copy) -> Copy:
    if this.version > VERSION:
        raise CantRestore(
            f"The copy from {this.named.day:%-d %B %Y} was made by a newer version of"
            " him. Bring this program up to date first."
        )
    return this


def _newest_of(found: Collection[Named]) -> Sequence[Named]:
    """One for each record."""
    return list({x.record: x for x in sorted(found)}.values())


def _which(newest: Sequence[Copy | None]) -> str:
    each = "\n".join(f"  {c.named.record}: {c}" for c in newest if c)
    lost = sum(c is None for c in newest)
    also = f"\nAnd {lost} whose newest copy isn't whole." * bool(lost)
    return (
        f"There are copies of more than one record of his:\n{each}{also}"
        "\nSay which, with --record and its name."
    )


@contextmanager
def _alone(folder: Path) -> Generator[None]:
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    (folder / LOCK).touch(mode=0o600)
    with (folder / LOCK).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            why = "He's running, or his record is in use. Stop him first."
            raise CantRestore(why) from None
        yield


def restore(this: Copy, folder: Path, now: datetime) -> Restored:
    """The copy takes the record's place, once it's ready to. If it stops half way,
    either that's still here or it's been moved aside, and it can be done again."""
    with _alone(folder):
        stage = folder / _STAGE
        if stage.exists():  # from one that was stopped half way
            shutil.rmtree(stage)
        stage.mkdir(mode=0o700)
        try:
            ready = stage / RECORD
            ready.touch(mode=0o600)
            shutil.copyfile(this.file, ready)
            store = Store(stage)  # brings it up to date
            here = known_here(folder)
            store.begins_again(*((here.names, here.deleted) if here else ((), 0)))
            store.close()
            if opened(ready, this.named) is None:
                raise CantRestore("The copy couldn't be read from there. Try again.")
            aside = _aside(folder, now)
            ready.replace(folder / RECORD)
        finally:
            shutil.rmtree(stage)
        return Restored(aside, here is None, comes_back(this, here))


def known_here(folder: Path) -> Known | None:
    """What the record that's here knows. None: it can't be read. It's opened as he'd
    open it himself, because after a power cut SQLite first has to put it right."""
    record = folder / RECORD
    if not record.exists():
        return Known()
    try:
        with closing(sqlite3.connect(f"{record.as_uri()}?mode=rw", uri=True)) as db:
            [version] = db.execute("PRAGMA user_version").fetchone()
            return _known(db, version)
    except sqlite3.Error:
        return None


def comes_back(this: Copy, here: Known | None) -> bool:
    """Would something be in his record again that an adult has deleted since? One from
    before that was counted may have anything that ever was. If the two have nothing to
    do with each other, only what's still owed says so."""
    if here is None:
        return False
    if this.version < SINCE or {*here.names} & {*this.known.names}:
        return this.known.deleted < here.deleted
    return here.owes


def owed(this: Copy) -> Sequence[Path]:
    """Copies that still have what an adult had deleted, when this one was made."""
    if not this.owes:
        return []
    return [
        file
        for x, file in sorted(copies(this.file.parent).items())
        if x.record in this.known.names
        and (x.record != this.named.record or x.night < this.named.night)
    ]


def let_go(this: Copy) -> Sequence[Path]:
    """He owed it to an adult that these went, and no longer knows of it. Those that
    couldn't be deleted are for a person."""
    stuck: list[Path] = []
    for file in owed(this):
        try:
            file.unlink(missing_ok=True)
        except OSError:
            stuck.append(file)
    return stuck


def _aside(folder: Path, now: datetime) -> Path | None:
    here = [folder / f"{RECORD}{x}" for x in ("", *BESIDE)]
    there = [x for x in here if x.exists()]
    if not there:
        return None
    aside = folder / f"{ASIDE}{now:%Y-%m-%d-%H%M%S}"
    aside.mkdir(mode=0o700)
    for file in there:
        file.replace(aside / file.name)
    return aside


def _where(given: Path | None, stand_in: bool, option: str) -> tuple[Path, bool]:
    """And whether that's the usual place."""
    usual, wrong = None, ""
    if not stand_in:
        try:
            usual = load_config().copies
        except BadConfig as e:
            wrong = f" ({e})"
    if given is not None:
        given = given.expanduser()
        return given, given == usual
    if usual is None:
        sys.exit(f"Which folder? None has been chosen{wrong}: {option} FOLDER")
    return usual, True


def _listed(there: Path) -> str:
    each = dict.fromkeys(x.day for x in sorted(copies(there), reverse=True))
    return ", ".join(f"{day:%-d %B %Y}" for day in each)


def copy_now(argv: Sequence[str]) -> None:
    p = argparse.ArgumentParser(
        "agent-copy", description="Copies his record to a folder outside this Mac."
    )
    p.add_argument("--to", type=Path, metavar="FOLDER", help="instead of the usual one")
    p.add_argument("--stand-in", action="store_true", help="the stand-in's record")
    a = p.parse_args(argv)
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    there, usual = _where(a.to, a.stand_in, "--to")
    if not (folder / RECORD).exists():
        sys.exit("Nothing has been said yet, so there's nothing to copy.")
    store = Store(folder)
    try:
        copy(store, folder, there, datetime.now().astimezone().date(), usual)
    except Exception as e:
        sys.exit(f"It couldn't be copied. {type(e).__name__}: {e}")
    finally:
        store.close()
    print(f"Copied to {there}. The copies there are from {_listed(there)}.")
    if not usual:
        print(
            "This isn't the usual folder, so what's deleted from now on stays in that"
            " copy until you delete it."
        )


def put_back(argv: Sequence[str]) -> None:
    p = argparse.ArgumentParser(
        "agent-restore", description="Puts him back as he was in a copy."
    )
    p.add_argument("--from", type=Path, metavar="FOLDER", dest="there")
    p.add_argument("--date", type=date.fromisoformat, metavar="YEAR-MONTH-DAY")
    p.add_argument(
        "--backup",
        type=date.fromisoformat,
        metavar="YEAR-MONTH-DAY",
        help="from the backups beside the record, and not from a copy",
    )
    p.add_argument("--record", metavar="NAME", help="if there are copies of several")
    p.add_argument("--yes", action="store_true", help="do it")
    p.add_argument("--stand-in", action="store_true", help="the stand-in's record")
    a = p.parse_args(argv)
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    try:
        if a.backup:
            there, this, bad = folder / BACKUPS, backup(folder, a.backup), ()
        else:
            there, _ = _where(a.there, a.stand_in, "--from")
            this, bad = choose(there, a.date, a.record)
        for x in bad:
            print(f"The copy from {x.day:%-d %B %Y} isn't whole, so it's passed over.")
        if not a.yes:
            print(_would(this, folder, there))
            return
        done = restore(this, folder, datetime.now().astimezone())
    except CantRestore as e:
        sys.exit(f"Nothing was done. {e}")
    except (OSError, sqlite3.Error) as e:
        sys.exit(
            f"He couldn't be put back. {type(e).__name__}: {e}. If there was a record"
            f" here, it's still there, or in a folder that begins with {ASIDE}"
        )
    print(f"Done. He's as he was in the copy from {this}.")
    if done.aside:
        print(f"What was here before is in {done.aside}, until you delete it.")
    if done.back:
        print(f"{BACK} Delete it again now: pixi run agent-forget, or on his page.")
    if done.unknown:
        print(UNKNOWN)
    if stuck := let_go(this):
        print(
            "Something that an adult had deleted is still in these older copies, and"
            f" they couldn't be deleted. Do that by hand: {', '.join(map(str, stuck))}"
        )


def _would(this: Copy, folder: Path, there: Path) -> str:
    said = [
        f"He'd be put back as he was in the copy from {this}.",
        "The record that's here now would be moved aside, and kept."
        if (folder / RECORD).exists()
        else "There's no record of his here now.",
    ]
    here = known_here(folder)
    if comes_back(this, here):
        said.append(BACK)
    if here is None:
        said.append(UNKNOWN)
    if old := owed(this):
        said.append(
            f"{len(old)} older copies would go: an adult had deleted something that"
            " they still have."
        )
    if listed := _listed(there):
        said.append(f"The copies that there are: {listed}.")
    return " ".join(said) + "\nNothing was done. To do it, add --yes."


def main() -> None:
    which, *argv = sys.argv[1:] or [""]
    if which not in ("copy", "restore"):
        sys.exit("Which? copy, or restore")
    (copy_now if which == "copy" else put_back)(argv)


if __name__ == "__main__":
    main()
