"""For the adults: copies of his record outside this Mac, and getting him back.

pixi run agent-copy                  # makes one now, and lists those that there are
pixi run agent-copy --new-key        # there's a new key in the file: type that one
pixi run agent-restore               # says what it would do, and does nothing
pixi run agent-restore --yes         # puts him back as he was in the newest copy
pixi run agent-restore --date 2026-12-24        # or in that one
pixi run agent-restore --record 0f3a9c21        # if there are copies of two records
pixi run agent-restore --backup 2026-12-24      # or in a backup on this Mac
pixi run agent-restore --from FOLDER            # on a Mac that has never had him
pixi run agent-restore --type-key    # is the key that you've kept the right one?
pixi run agent-copy --stand-in --to FOLDER      # tries it, with the stand-in's record
pixi run agent-restore --stand-in --from FOLDER

Nothing is ever overwritten: a record that's here is moved aside, and so are the numbers
that he knows voices and faces by, if the copy knows of any. The copies are sealed.
If agent.toml doesn't say where the key is, it has to be typed. `agent/README.md`, "If
the Mac is lost".
"""

import argparse
import fcntl
import shutil
import sqlite3
import sys
from collections.abc import Collection, Generator, Sequence
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from getpass import getpass
from pathlib import Path

from robin.agent import beside, tables
from robin.agent.elsewhere import (
    ASIDE,
    Named,
    NeverTyped,
    NoCopy,
    copies,
    copy,
    key_of,
    typed,
)
from robin.agent.sealed import NotWhole, WrongKey, unseal
from robin.agent.store import BACKUPS, HOME, LOCK, Store, names_before
from robin.shared.config import BadConfig, Key, load_config, load_key

RECORD = "robin.db"
SINCE = 19  # the version whose record knows of its copies
# Files that SQLite may keep beside a record. One that's left behind would be taken for
# the next record's, and ruin it.
BESIDE = ("-journal", "-wal", "-shm")
NUMBERS = 23  # the one whose record knows which files of numbers they have
BACK = (
    "An adult has deleted something since that copy was made, or had a voice or face"
    " forgotten, and it's in there."
)
UNKNOWN = (
    "The record that was here can't be read. So nobody can tell which copies are of"
    " it, or whether something that was deleted is still in them: look at the folder."
    " And something that an adult had deleted since may be in his record again."
)
_STAGE = "restoring"  # beside the record, until it's ready


class CantRestore(Exception):
    """Its text is for the adults. Nothing has been changed."""


class OtherKey(CantRestore):
    pass


@dataclass(frozen=True)
class Known:
    """What a record knows of the copies."""

    names: Collection[str] = ()  # what they call it, and called it earlier
    deleted: int = 0  # how often adults had deleted something
    owes: bool = False  # and not all of that is out of the copies
    numbers: Collection[str] = ()  # the files of them that some copy may have
    gone: Collection[str] = ()  # those of them that are no longer here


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
    data: bytes = field(repr=False)  # the record that's in it
    version: int
    conversations: int
    notes: int
    known: Known
    numbers: Collection[str] = ()  # whose voices and faces are in it

    @property
    def owes(self) -> bool:
        return self.known.owes

    def __str__(self) -> str:
        return (
            f"{self.named.day:%-d %B %Y}, with {self.conversations} conversations and"
            f" {self.notes} notes"
        )


def opened(file: Path, named: Named, key: Key) -> Copy | None:
    """None: it isn't whole. CantRestore: nobody can tell now, or not with this key.
    It's opened in memory, so nothing that can be read is written anywhere."""
    try:
        return _whole(unseal(_read(file), key), file, named)
    except NotWhole:
        return None
    except WrongKey:
        raise OtherKey(
            f"That key doesn't open {file.name}. If it's surely the one from when that"
            " copy was made, the file is damaged: choose another, with --date or"
            " --record."
        ) from None


def _read(file: Path) -> bytes:
    try:
        return file.read_bytes()
    except OSError as e:
        raise CantRestore(
            f"{file.name} can't be read just now. If it's in iCloud and not on this"
            " Mac, open its folder in Finder and wait until it has come."
        ) from e


def _whole(data: bytes, file: Path, named: Named) -> Copy | None:
    if not data:  # SQLite would say that there's no memory left
        return None
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(data)
            [found] = db.execute("PRAGMA integrity_check(1)").fetchone()
            if found != "ok":
                return None
            [version] = db.execute("PRAGMA user_version").fetchone()
            talks, notes = (
                db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("conversations", "notes")
            )
            sql = "SELECT 1 FROM sqlite_schema WHERE name = 'numbers'"
            has = db.execute(sql).fetchone()
            names = db.execute("SELECT name FROM numbers").fetchall() if has else []
            known = _known(db, version)
            return Copy(
                file, named, data, version, talks, notes, known, [x for (x,) in names]
            )
    except sqlite3.Error:
        return None


def _known(db: sqlite3.Connection, version: int) -> Known:
    if version < SINCE:
        return Known()
    sql = "SELECT record, before, deleted, deleted > purged FROM elsewhere"
    name, before, deleted, owes = db.execute(sql).fetchone()
    numbers = ""
    if version >= NUMBERS:
        [numbers] = db.execute("SELECT numbers FROM elsewhere").fetchone()
    names = [name, *names_before(before)]
    return Known(names, deleted, bool(owes), numbers.split())


def choose(
    there: Path, key: Key, day: date | None = None, record: str | None = None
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
        newest: list[Copy | None] = []
        shut: list[OtherKey] = []  # from before there was a new key, say
        for x in _newest_of(found):
            try:
                newest.append(opened(found[x], x, key))
            except OtherKey as e:
                shut.append(e)
        if shut and not any(newest):
            raise shut[0]
        last = [c for c in newest if c and records <= {*c.known.names}]
        if len(last) != 1:
            raise CantRestore(_which(newest, len(shut)))
        found = {x: f for x, f in found.items() if x.record == last[0].named.record}
    bad: list[Named] = []
    for x in sorted(found, reverse=True):
        this = opened(found[x], x, key)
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
    this = _whole(_read(file), file, Named(0, day, ""))
    if this is None:
        raise CantRestore("That backup isn't whole.")
    # What it owed then says nothing of the copies that there are now.
    return replace(_usable(this), known=replace(this.known, owes=False))


def _usable(this: Copy) -> Copy:
    if this.version > tables.VERSION:
        raise CantRestore(
            f"The copy from {this.named.day:%-d %B %Y} was made by a newer version of"
            " him. Bring this program up to date first."
        )
    return this


def _newest_of(found: Collection[Named]) -> Sequence[Named]:
    """One for each record."""
    return list({x.record: x for x in sorted(found)}.values())


def _which(newest: Sequence[Copy | None], shut: int) -> str:
    each = "\n".join(f"  {c.named.record}: {c}" for c in newest if c)
    lost = sum(c is None for c in newest)
    also = f"\nAnd {lost} whose newest copy isn't whole." * bool(lost)
    also += f"\nAnd {shut} whose newest copy this key doesn't open." * bool(shut)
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
        if stuck := beside.stuck(folder):
            raise CantRestore(f"{folder / stuck} can't be moved aside.")
        stage = folder / _STAGE
        if stage.exists():  # from one that was stopped half way
            shutil.rmtree(stage)
        stage.mkdir(mode=0o700)
        try:
            ready = stage / RECORD
            ready.touch(mode=0o600)
            ready.write_bytes(this.data)
            store = Store(stage)  # brings it up to date
            numbers = store.take_numbers()
            here = known_here(folder)
            store.begins_again(*((here.names, here.deleted) if here else ((), 0)))
            store.numbers_in_copies(_may_have(numbers, here, folder))
            store.close()
            if _whole(_read(ready), ready, this.named) is None:
                raise CantRestore("What was put here isn't whole. Try again.")
            if numbers is not None:
                beside.put(stage, numbers)
            aside = _aside(folder, now, numbers is not None)
            beside.move(stage, folder)
            ready.replace(folder / RECORD)
        finally:
            shutil.rmtree(stage)
        return Restored(aside, here is None, comes_back(this, here))


def _may_have(
    numbers: Collection[str] | None, here: Known | None, folder: Path
) -> set[str]:
    """Which files of numbers his next copy will expect, and if one isn't there it's out
    of the older copies too. So not what this copy's own list says: those that couldn't
    be read then aren't there now, and nobody has been forgotten. But whoever has been
    forgotten here since, and hasn't come back with the copy, still has to go."""
    here = here or Known()
    if numbers is None:  # those that are here stay
        return {*here.numbers, *beside.found(folder).files}
    return {*numbers, *here.gone}


def known_here(folder: Path) -> Known | None:
    """What the record that's here knows. None: it can't be read. It's opened as he'd
    open it himself, because after a power cut SQLite first has to put it right."""
    record = folder / RECORD
    if not record.exists():
        return Known()
    try:
        with closing(sqlite3.connect(f"{record.as_uri()}?mode=rw", uri=True)) as db:
            [version] = db.execute("PRAGMA user_version").fetchone()
            known = _known(db, version)
            return replace(known, gone=beside.found(folder).gone(known.numbers))
    except sqlite3.Error:
        return None


def comes_back(this: Copy, here: Known | None) -> bool:
    """Would something be in his record again that an adult has deleted since? One from
    before that was counted may have anything that ever was. If the two have nothing to
    do with each other, only what's still owed says so."""
    if here is None:
        return False
    if {*here.gone} & {*this.numbers}:  # by hand, say, and no copy made since
        return True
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


def _aside(folder: Path, now: datetime, numbers: bool) -> Path | None:
    """`numbers`: those of voices and faces too. A copy without any leaves them."""
    here = [folder / f"{RECORD}{x}" for x in ("", *BESIDE)]
    there = [x for x in here if x.exists()]
    numbers = numbers and beside.any_in(folder)
    if not there and not numbers:
        return None
    aside = folder / f"{ASIDE}{now:%Y-%m-%d-%H%M%S}"
    aside.mkdir(mode=0o700)
    for file in there:
        file.replace(aside / file.name)
    if numbers:
        beside.move(folder, aside)
    return aside


def _where(
    given: Path | None, stand_in: bool, option: str
) -> tuple[Path, Path | None, bool]:
    """The folder, the file with its key if there's one, and whether that's the usual
    place."""
    usual, wrong = None, ""
    if not stand_in:
        try:
            usual = load_config().copies
        except BadConfig as e:
            wrong = f" ({e})"
    if given is not None:
        given = given.expanduser()
        if usual is None:
            return given, None, False
        return given, usual.key, given == usual.folder
    if usual is None:
        sys.exit(f"Which folder? None has been chosen{wrong}: {option} FOLDER")
    return usual.folder, usual.key, True


def _to_seal_with(file: Path | None, new: bool) -> Key:
    """A key that somebody has kept, as far as anybody can tell."""
    if file is None:
        return _typed(twice=True)
    if not new:
        with suppress(NeverTyped):
            return key_of(file)
    print("Type it as you've kept it, and not from the file on this Mac.")
    key = _typed()
    if key.reveal() != load_key(file).reveal():
        raise NoCopy(f"That isn't the key in {file}")
    typed(file, key)
    return key


def _typed(twice: bool = False) -> Key:
    """It isn't shown. `twice`, if it's a new one: a copy that was sealed with a slip of
    the finger would be lost."""
    try:
        text = getpass("The key of the copies: ").strip()
        if twice and getpass("And again: ").strip() != text:
            sys.exit("Those weren't the same. Nothing was done.")
    except EOFError:
        sys.exit("Nobody typed a key, so nothing was done.")
    return Key(text)


def _listed(there: Path) -> str:
    each = dict.fromkeys(x.day for x in sorted(copies(there), reverse=True))
    return ", ".join(f"{day:%-d %B %Y}" for day in each)


def copy_now(argv: Sequence[str]) -> None:
    p = argparse.ArgumentParser(
        "agent-copy", description="Copies his record to a folder outside this Mac."
    )
    p.add_argument("--to", type=Path, metavar="FOLDER", help="instead of the usual one")
    p.add_argument(
        "--new-key",
        action="store_true",
        help="there's another key in its file now: type that one",
    )
    p.add_argument("--stand-in", action="store_true", help="the stand-in's record")
    a = p.parse_args(argv)
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    there, file, usual = _where(a.to, a.stand_in, "--to")
    if not (folder / RECORD).exists():
        sys.exit("Nothing has been said yet, so there's nothing to copy.")
    try:
        key = _to_seal_with(file, a.new_key)
    except (BadConfig, NoCopy) as e:
        sys.exit(f"Nothing was copied. {e}.")
    store = Store(folder)
    try:
        today = datetime.now().astimezone().date()
        made = copy(store, folder, there, key, today, usual)
    except Exception as e:
        sys.exit(f"It couldn't be copied. {type(e).__name__}: {e}")
    finally:
        store.close()
    print(f"Copied to {there}. The copies there are from {_listed(there)}.")
    if made.unreadable:
        print(f"Not in it, because they can't be read: {', '.join(made.unreadable)}.")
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
    p.add_argument(
        "--type-key",
        action="store_true",
        help="ask for the key, though there's a file with it",
    )
    p.add_argument("--yes", action="store_true", help="do it")
    p.add_argument("--stand-in", action="store_true", help="the stand-in's record")
    a = p.parse_args(argv)
    folder = HOME.expanduser() / ("stand-in" if a.stand_in else "")
    try:
        if a.backup:
            there, this, bad = folder / BACKUPS, backup(folder, a.backup), ()
        else:
            there, file, _ = _where(a.there, a.stand_in, "--from")
            key = load_key(file) if file and not a.type_key else _typed()
            this, bad = choose(there, key, a.date, a.record)
        for x in bad:
            print(f"The copy from {x.day:%-d %B %Y} isn't whole, so it's passed over.")
        if not a.yes:
            print(_would(this, folder, there))
            return
        done = restore(this, folder, datetime.now().astimezone())
    except (CantRestore, BadConfig) as e:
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
        print(
            f"{BACK} Delete it again now: pixi run agent-forget, or on his page. For a"
            " face it's pixi run interface-faces, and for a voice the voice page."
        )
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
