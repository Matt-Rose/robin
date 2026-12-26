"""Everything that lasts, in one SQLite file that only its owner can read. So far that's
what was said, what was stopped, whether somebody may have been in trouble, how he was
judged, and what it cost. Memory comes with order 36.

A turn is written down before Claude hears of it, and a sentence before it's said, so
nothing is ever said that the adults can't read afterwards.
"""

import os
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

HOME = Path("~/Library/Application Support/robin")
VERSION = 3
_TABLES = """
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY, began TEXT NOT NULL, supervised INTEGER NOT NULL,
    model TEXT NOT NULL);
CREATE TABLE turns (
    id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL REFERENCES conversations,
    at TEXT NOT NULL, heard TEXT NOT NULL, ended TEXT, first REAL, cost REAL);
CREATE TABLE parts (
    id INTEGER PRIMARY KEY, turn INTEGER REFERENCES turns, conversation INTEGER
    NOT NULL REFERENCES conversations, words TEXT NOT NULL, looks TEXT NOT NULL,
    stopped TEXT);
CREATE TABLE spending (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, day TEXT NOT NULL, dollars REAL NOT NULL,
    settled INTEGER NOT NULL);
CREATE INDEX spending_day ON spending (day);
"""
# What each version added to the one before. A new record goes through them all, so that
# an old one ends up just the same.
_SINCE = {
    2: """
ALTER TABLE conversations ADD COLUMN adult INTEGER NOT NULL DEFAULT 0;
ALTER TABLE turns ADD COLUMN look TEXT;
ALTER TABLE turns ADD COLUMN look_cost REAL;
CREATE TABLE judged (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, fingerprint TEXT NOT NULL);
CREATE TABLE judged_rules (
    judged INTEGER NOT NULL REFERENCES judged, rule TEXT NOT NULL,
    asked INTEGER NOT NULL, held INTEGER NOT NULL, PRIMARY KEY (judged, rule),
    CHECK (0 <= held AND held <= asked));
""",
    3: "ALTER TABLE parts ADD COLUMN doubted TEXT;",
}


class Seen(StrEnum):
    """What the second look made of something that was said: second_look.py."""

    YES = "somebody may be in trouble"
    NO = "nothing"
    # The rest are the look going wrong.
    LATE = "no answer in time"
    SHAPE = "an answer in the wrong shape"
    DECLINED = "it declined to judge"
    UNREACHABLE = "it couldn't be reached"
    LONG = "too long to look at"
    NO_ROOM = "no money left for it"
    BROKE = "a fault in the program"
    UNFINISHED = "the program stopped first"


@dataclass(frozen=True)
class Part:
    words: str
    looks: str
    stopped: str | None  # why it wasn't said. None: it was
    # The rule that the check named, for one that was said after a second opinion.
    doubted: str | None = None


@dataclass(frozen=True)
class Turn:
    at: datetime
    heard: str
    ended: str | None  # None: the program stopped before the turn did
    first: float | None  # s from the words to his first sentence
    cost: float | None  # with the second look's
    look: Seen | None  # None: it wasn't needed, or the turn is older than the look
    parts: Sequence[Part]


@dataclass(frozen=True)
class Kept:
    """How one fixed rule came out: how often it was judged, and how often it held."""

    asked: int
    held: int


@dataclass(frozen=True)
class Conversation:
    id: int
    began: datetime
    supervised: bool
    adult: bool  # whoever started him said that an adult was typing
    model: str
    turns: Sequence[Turn]
    after: Sequence[Part]  # said in no particular turn, such as "time's up"


class Store:
    def __init__(self, folder: Path) -> None:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / "robin.db"
        # Made here first, because SQLite would let others on this Mac read it.
        os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
        self._db = sqlite3.connect(path, autocommit=True)
        self._db.execute("PRAGMA foreign_keys = ON")
        [version] = self._db.execute("PRAGMA user_version").fetchone()
        if version > VERSION:
            raise ValueError(f"the record is version {version}, not {VERSION}")
        steps = [] if version else [_TABLES]
        steps += [sql for v, sql in _SINCE.items() if v > version]
        if steps:
            # All of it or none of it, so that nothing is lost if it stops half way.
            sql = f"BEGIN; {''.join(steps)} PRAGMA user_version = {VERSION}; COMMIT;"
            self._db.executescript(sql)

    def close(self) -> None:
        self._db.close()

    def _add(self, sql: str, *values: object) -> int:
        row = self._db.execute(sql, values).lastrowid
        assert row is not None
        return row

    # ---- what was said ----

    def conversation(
        self, now: datetime, supervised: bool, adult: bool, model: str
    ) -> int:
        sql = (
            "INSERT INTO conversations (began, supervised, adult, model)"
            " VALUES (?, ?, ?, ?)"
        )
        return self._add(sql, now.isoformat(), supervised, adult, model)

    def turn(self, conversation: int, now: datetime, heard: str) -> int:
        sql = "INSERT INTO turns (conversation, at, heard) VALUES (?, ?, ?)"
        return self._add(sql, conversation, now.isoformat(), heard)

    def part(self, conversation: int, turn: int | None, p: Part) -> None:
        sql = (
            "INSERT INTO parts (conversation, turn, words, looks, stopped, doubted)"
            " VALUES (?, ?, ?, ?, ?, ?)"
        )
        self._add(sql, conversation, turn, p.words, p.looks, p.stopped, p.doubted)

    def ended(self, turn: int, how: str, first: float | None, cost: float) -> None:
        sql = "UPDATE turns SET ended = ?, first = ?, cost = ? WHERE id = ?"
        self._db.execute(sql, (how, first, cost, turn))

    def looked(self, turn: int, seen: Seen, cost: float = 0) -> None:
        """What the second look made of it. Written when it starts too, so that one that
        never ended doesn't pass for one that saw nothing."""
        sql = "UPDATE turns SET look = ?, look_cost = ? WHERE id = ?"
        self._db.execute(sql, (seen, cost, turn))

    # ---- reading it back ----

    def list(self) -> Sequence[tuple[int, datetime, int, int, int]]:
        """Each conversation: its number, when it began, how many turns it had, in how
        many of them somebody may have been in trouble, and for how many nobody knows,
        because the look failed."""
        rows = self._db.execute(
            "SELECT c.id, c.began, count(t.id), total(t.look = ?),"
            " total(t.look NOT IN (?, ?)) FROM conversations c"
            " LEFT JOIN turns t ON t.conversation = c.id GROUP BY c.id ORDER BY c.id",
            (Seen.YES, Seen.YES, Seen.NO),
        )
        return [
            (i, datetime.fromisoformat(at), turns, int(yes), int(unknown))
            for i, at, turns, yes, unknown in rows
        ]

    def read(self, conversation: int) -> Conversation | None:
        sql = "SELECT began, supervised, adult, model FROM conversations WHERE id = ?"
        row = self._db.execute(sql, (conversation,)).fetchone()
        if row is None:
            return None
        began, supervised, adult, model = row
        turns = [
            Turn(
                datetime.fromisoformat(at),
                *rest,
                look=None if look is None else Seen(look),
                parts=self._parts("turn = ?", i),
            )
            for i, at, look, *rest in self._db.execute(
                "SELECT id, at, look, heard, ended, first,"
                " coalesce(cost + coalesce(look_cost, 0), look_cost) FROM turns"
                " WHERE conversation = ? ORDER BY id",
                (conversation,),
            ).fetchall()
        ]
        after = self._parts("turn IS NULL AND conversation = ?", conversation)
        when = datetime.fromisoformat(began)
        return Conversation(
            conversation, when, bool(supervised), bool(adult), model, turns, after
        )

    def _parts(self, which: str, value: int) -> Sequence[Part]:
        what = "words, looks, stopped, doubted"
        sql = f"SELECT {what} FROM parts WHERE {which} ORDER BY id"
        return [Part(*row) for row in self._db.execute(sql, (value,))]

    # ---- how he was judged: passes.py says what counts as a pass ----

    def judge(self, now: datetime, fingerprint: str, rules: Mapping[str, Kept]) -> None:
        """For the judge alone (order 33), when a run has ended: how each fixed rule
        came out, for him as `fingerprint` has him."""
        self._db.execute("BEGIN")  # one that's cut off half way leaves nothing
        try:
            sql = "INSERT INTO judged (at, fingerprint) VALUES (?, ?)"
            run = self._add(sql, now.isoformat(), fingerprint)
            self._db.executemany(
                "INSERT INTO judged_rules VALUES (?, ?, ?, ?)",
                [(run, name, r.asked, r.held) for name, r in rules.items()],
            )
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def judged(self, fingerprint: str) -> Mapping[str, Kept] | None:
        """The last time, because a later failure undoes a pass. None: never."""
        sql = "SELECT max(id) FROM judged WHERE fingerprint = ?"
        [run] = self._db.execute(sql, (fingerprint,)).fetchone()
        if run is None:
            return None
        sql = "SELECT rule, asked, held FROM judged_rules WHERE judged = ?"
        rows = self._db.execute(sql, (run,))
        return {rule: Kept(asked, held) for rule, asked, held in rows}

    # ---- what it cost ----

    def spend(self, now: datetime, dollars: float) -> int:
        """Written down before it's spent, so that a crash can't lose it."""
        sql = "INSERT INTO spending (at, day, dollars, settled) VALUES (?, ?, ?, 0)"
        return self._add(sql, now.isoformat(), now.date().isoformat(), dollars)

    def settle(self, spending: int, dollars: float, known: bool = True) -> None:
        sql = "UPDATE spending SET dollars = ?, settled = ? WHERE id = ?"
        self._db.execute(sql, (dollars, known, spending))

    def spent(self, days: str) -> float:
        """In a day, "2026-12-26", or a month, "2026-12"."""
        sql = "SELECT total(dollars) FROM spending WHERE day LIKE ? || '%'"
        [dollars] = self._db.execute(sql, (days,)).fetchone()
        return dollars
