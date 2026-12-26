"""Everything that lasts, in one SQLite file that only its owner can read. So far that's
what was said, what was stopped, and what it cost. Memory comes with order 36.

A turn is written down before Claude hears of it, and a sentence before it's said, so
nothing is ever said that the adults can't read afterwards.
"""

import os
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

HOME = Path("~/Library/Application Support/robin")
VERSION = 1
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


@dataclass(frozen=True)
class Part:
    words: str
    looks: str
    stopped: str | None  # why it wasn't said. None: it was


@dataclass(frozen=True)
class Turn:
    at: datetime
    heard: str
    ended: str | None  # None: the program stopped before the turn did
    first: float | None  # s from the words to his first sentence
    cost: float | None
    parts: Sequence[Part]


@dataclass(frozen=True)
class Conversation:
    id: int
    began: datetime
    supervised: bool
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
        if version == 0:
            self._db.executescript(
                f"BEGIN; {_TABLES} PRAGMA user_version = {VERSION}; COMMIT;"
            )
        elif version != VERSION:
            raise ValueError(f"the record is version {version}, not {VERSION}")

    def close(self) -> None:
        self._db.close()

    def _add(self, sql: str, *values: object) -> int:
        row = self._db.execute(sql, values).lastrowid
        assert row is not None
        return row

    # ---- what was said ----

    def conversation(self, now: datetime, supervised: bool, model: str) -> int:
        sql = "INSERT INTO conversations (began, supervised, model) VALUES (?, ?, ?)"
        return self._add(sql, now.isoformat(), supervised, model)

    def turn(self, conversation: int, now: datetime, heard: str) -> int:
        sql = "INSERT INTO turns (conversation, at, heard) VALUES (?, ?, ?)"
        return self._add(sql, conversation, now.isoformat(), heard)

    def part(self, conversation: int, turn: int | None, p: Part) -> None:
        sql = (
            "INSERT INTO parts (conversation, turn, words, looks, stopped)"
            " VALUES (?, ?, ?, ?, ?)"
        )
        self._add(sql, conversation, turn, p.words, p.looks, p.stopped)

    def ended(self, turn: int, how: str, first: float | None, cost: float) -> None:
        sql = "UPDATE turns SET ended = ?, first = ?, cost = ? WHERE id = ?"
        self._db.execute(sql, (how, first, cost, turn))

    # ---- reading it back ----

    def list(self) -> Sequence[tuple[int, datetime, int]]:
        """Each conversation: its number, when it began, and how many turns it had."""
        rows = self._db.execute(
            "SELECT c.id, c.began, count(t.id) FROM conversations c"
            " LEFT JOIN turns t ON t.conversation = c.id GROUP BY c.id ORDER BY c.id"
        )
        return [(i, datetime.fromisoformat(began), n) for i, began, n in rows]

    def read(self, conversation: int) -> Conversation | None:
        sql = "SELECT began, supervised, model FROM conversations WHERE id = ?"
        row = self._db.execute(sql, (conversation,)).fetchone()
        if row is None:
            return None
        began, supervised, model = row
        turns = [
            Turn(datetime.fromisoformat(at), *rest, parts=self._parts("turn = ?", i))
            for i, at, *rest in self._db.execute(
                "SELECT id, at, heard, ended, first, cost FROM turns"
                " WHERE conversation = ? ORDER BY id",
                (conversation,),
            ).fetchall()
        ]
        after = self._parts("turn IS NULL AND conversation = ?", conversation)
        when = datetime.fromisoformat(began)
        return Conversation(conversation, when, bool(supervised), model, turns, after)

    def _parts(self, which: str, value: int) -> Sequence[Part]:
        sql = f"SELECT words, looks, stopped FROM parts WHERE {which} ORDER BY id"
        return [Part(*row) for row in self._db.execute(sql, (value,))]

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
