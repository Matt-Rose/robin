"""What's done with the record once a night: what's too old goes, and then there's a
backup. `agent/README.md`, "Memory".

    done = nightly(store, folder, now, months=6)

A conversation goes some months after its last word, unless an adult still has something
in it to read, or to settle. What he remembers of it stays: memories last until somebody
deletes them. A backup goes after 14 days,
so by then whatever was deleted is in none of them. That's so even if there's no new
one, or a full disk would keep them all for ever. But if there's none because the record
is damaged, the newest stays, however old: it's the last good copy, and an adult hears
of it. It's done each time he starts as well, because a Mac may be asleep all night.
"""

from calendar import monthrange
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from robin.agent.store import BACKUPS, Damaged, Store
from robin.between import ALOUD

DAYS = 14  # that a backup is kept
# Where it is after it's been deleted, beside the backups. For whoever did.
STILL = (
    "If he's awake now, he may remember it until this conversation ends. If he has"
    " repeated any of it since, that's in the later conversation, and stays. Anthropic"
    " may keep what it was sent for up to 30 days."
)
_NEW = "new.db"


@dataclass(frozen=True)
class Done:
    gone: int  # conversations that were too old
    stayed: int  # and those that somebody still has to read, or to settle
    backups: int  # that there are now
    troubles: Sequence[Exception] = ()  # what couldn't be done, in the order it's tried
    # What the adults should hear, if the record couldn't even hold the message. Then it
    # can't hold what's said or an alert either, so he mustn't talk to anybody.
    untold: str = ""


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
        backups.mkdir(mode=0o700, exist_ok=True)
        for half in backups.glob("new*.db"):  # from one that was stopped half way
            half.unlink()
        new.touch(mode=0o600)  # or SQLite would let others on this Mac read it
        try:
            store.copy(new)
            new.replace(backups / f"robin-{today.isoformat()}.db")
        finally:
            new.unlink(missing_ok=True)  # half of one
    made = sorted((d, f) for f in backups.glob("robin-*.db") if (d := _date(f)))
    damaged = any(isinstance(e, Damaged) for e in troubles)
    # Not one from before a new version: that's kept of a damaged record too.
    newest = max((d for d, f in made if f.stem == f"robin-{d}"), default=None)
    for day, old in made:
        if day <= today - timedelta(days=DAYS) and not (damaged and day == newest):
            with trying():
                old.unlink()
    untold = ""
    if damaged:
        untold = _damaged(newest)
        with trying():
            # Once for each newest backup, so again if it's mended and breaks again.
            store.news(now, f"no good backup since {newest}", untold, ALOUD)
            untold = ""
    left = sum(1 for _ in backups.glob("robin-*.db"))
    return Done(gone, stayed, left, tuple(troubles), untold)


def _damaged(newest: date | None) -> str:
    kept = "There's no backup"
    if newest is not None:
        kept = f"The last good backup, from {newest:%-d %B %Y}, is kept"
    return f"Robin's record is damaged, so it can't be backed up. {kept}."


def last_backup_goes(now: datetime) -> date:
    """With what's deleted now. One may have been made earlier today."""
    return now.date() + timedelta(days=DAYS)


def months_before(now: datetime, months: int) -> datetime:
    """The same day of the month, or the last that there is."""
    years, month = divmod(now.year * 12 + now.month - 1 - months, 12)
    day = min(now.day, monthrange(years, month + 1)[1])
    return now.replace(year=years, month=month + 1, day=day)


def _date(backup: Path) -> date | None:
    """One from before the record was brought up to date has its version after that."""
    try:
        return date.fromisoformat(backup.stem.removeprefix("robin-")[:10])
    except ValueError:
        return None
