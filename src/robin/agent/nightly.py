"""What's done with the record once a night: what's too old goes, and then there's a
backup. `agent/README.md`, "Memory".

    done = nightly(store, folder, now, months=6)

A conversation goes some months after its last word, with all that came from it, unless
an adult still has something in it to read, or to settle. A backup goes after 14 days,
so by then whatever was deleted is in none of them. That doesn't wait for a new one to
be made, or a full disk would keep them all for ever. It's done each time he starts as
well, because a Mac may be asleep all night.
"""

from calendar import monthrange
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from robin.agent.store import Store

DAYS = 14  # that a backup is kept
BACKUPS = "backups"  # in the folder where the record is
_NEW = "new.db"


@dataclass(frozen=True)
class Done:
    gone: int  # conversations that were too old
    stayed: int  # and those that somebody still has to read, or to settle
    backups: int  # that there are now
    troubles: Sequence[Exception] = ()  # what couldn't be done, in the order it's tried


def nightly(store: Store, folder: Path, now: datetime, months: int) -> Done:
    """None of it waits for the rest: whatever fails, the others are still tried, and
    he can start."""
    troubles: list[Exception] = []

    @contextmanager
    def trying() -> Generator[None]:
        try:
            yield
        except Exception as e:
            troubles.append(e)

    gone = stayed = 0
    with trying():
        gone, stayed = store.delete_old(months_before(now, months))
    backups, today = folder / BACKUPS, now.date()
    new = backups / _NEW
    with trying():
        new.unlink(missing_ok=True)  # from one that was stopped half way
    for old in sorted(backups.glob("robin-*.db")):
        made = _date(old)
        if made is not None and made <= today - timedelta(days=DAYS):
            with trying():
                old.unlink()
    with trying():
        backups.mkdir(mode=0o700, exist_ok=True)
        new.touch(mode=0o600)  # or SQLite would let others on this Mac read it
        try:
            store.copy(new)
            new.replace(backups / f"robin-{today.isoformat()}.db")
        finally:
            new.unlink(missing_ok=True)  # half of one
    left = sum(1 for _ in backups.glob("robin-*.db"))
    return Done(gone, stayed, left, tuple(troubles))


def last_backup_goes(now: datetime) -> date:
    """With what's deleted now. One may have been made earlier today."""
    return now.date() + timedelta(days=DAYS)


def months_before(now: datetime, months: int) -> datetime:
    """The same day of the month, or the last that there is."""
    years, month = divmod(now.year * 12 + now.month - 1 - months, 12)
    day = min(now.day, monthrange(years, month + 1)[1])
    return now.replace(year=years, month=month + 1, day=day)


def _date(backup: Path) -> date | None:
    try:
        return date.fromisoformat(backup.stem.removeprefix("robin-"))
    except ValueError:
        return None
