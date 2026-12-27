"""Everything that lasts, in one SQLite file that only its owner can read. So far that's
what was said, what was stopped, what the adults should know about, the messages to
their phones, how he was judged, and what it cost. Memory comes with order 36.

A turn is written down before Claude hears of it, and a sentence before it's said, so
nothing is ever said that the adults can't read afterwards. A flag and its message are
written in one step, before anything is sent, so a crash loses both or neither.
"""

import os
import sqlite3
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from robin.agent.flags import PRIORITY, TODAY, Flag, Source, Subject, told

HOME = Path("~/Library/Application Support/robin")
VERSION = 4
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
    # A turn from before this has no look_tries, so nobody is told now about something
    # that was said long ago.
    4: """
ALTER TABLE turns ADD COLUMN look_tries INTEGER;
ALTER TABLE turns ADD COLUMN look_tried TEXT;
CREATE TABLE flags (
    id INTEGER PRIMARY KEY, turn INTEGER NOT NULL REFERENCES turns, at TEXT NOT NULL,
    source TEXT NOT NULL, level INTEGER NOT NULL, subject TEXT NOT NULL,
    UNIQUE (turn, source));
CREATE TABLE messages (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, at TEXT NOT NULL,
    turn INTEGER REFERENCES turns, level INTEGER, words TEXT NOT NULL,
    priority INTEGER NOT NULL, due REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0,
    sent TEXT, problem TEXT);
""",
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
    flags: Sequence[Flag] = ()  # the most serious first
    # Its messages that haven't been sent, and what went wrong with each, if anything.
    unsent: Sequence[str] = ()


@dataclass(frozen=True)
class Before:
    """What was said just before something, for the second look."""

    they: str
    he: Sequence[str]


@dataclass(frozen=True)
class Again:
    """Something that a second look has yet to judge."""

    turn: int
    conversation: int
    heard: str
    tries: int
    tried: datetime | None  # when it last was


@dataclass(frozen=True)
class Message:
    """To the adults' phones."""

    number: int
    at: datetime  # of what it's about
    words: str = field(repr=False)
    priority: int
    tries: int  # with this one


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

    @contextmanager
    def _at_once(self) -> Generator[None]:
        """All of it or none of it. COMMIT can fail too, if another program is reading,
        and that leaves it open: then nothing written later would last either."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:  # SQLite may have ended it by itself
                self._db.execute("ROLLBACK")
            raise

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

    # ---- the second look ----

    def looking(self, turn: int) -> None:
        """Written when a look starts, so that one that never ended doesn't pass for one
        that saw nothing."""
        sql = "UPDATE turns SET look = ?, look_cost = 0, look_tries = 0 WHERE id = ?"
        self._db.execute(sql, (Seen.UNFINISHED, turn))

    def looked(self, now: datetime, turn: int, seen: Seen, cost: float) -> None:
        """What it made of it. It was a try if Claude was paid, or gave any answer: one
        that it declined may well cost nothing."""
        tried = cost > 0 or seen not in (Seen.UNREACHABLE, Seen.NO_ROOM)
        sql = (
            "UPDATE turns SET look = ?, look_cost = look_cost + ?,"
            " look_tries = look_tries + ?, look_tried = iif(?, ?, look_tried)"
            " WHERE id = ?"
        )
        self._db.execute(sql, (seen, cost, tried, tried, now.isoformat(), turn))

    def before(self, turn: int, most: int) -> Sequence[Before]:
        """What was said just before this, in the same conversation. Not what a Claude
        wouldn't touch, because it'd decline this too."""
        rows = self._db.execute(
            "SELECT t.id, t.heard FROM turns t JOIN turns this ON this.id = ?"
            " WHERE t.conversation = this.conversation AND t.id < this.id"
            " AND coalesce(t.look, '') <> ? ORDER BY t.id DESC LIMIT ?",
            (turn, Seen.DECLINED, most),
        ).fetchall()
        return [
            Before(
                heard,
                [p.words for p in self._parts("turn = ?", i) if not p.stopped],
            )
            for i, heard in reversed(rows)
        ]

    def look_again(self, most: int) -> Sequence[Again]:
        """What nobody has judged yet, after fewer tries than that. The latest first:
        it's the likeliest to matter still."""
        rows = self._db.execute(
            "SELECT id, conversation, heard, look_tries, look_tried FROM turns"
            " WHERE look NOT IN (?, ?, ?) AND look_tries < ? ORDER BY id DESC",
            (Seen.YES, Seen.NO, Seen.LONG, most),
        )
        return [
            Again(i, c, heard, n, datetime.fromisoformat(tried) if tried else None)
            for i, c, heard, n, tried in rows
        ]

    # ---- telling the adults: flags.py, and pushover.py sends it ----

    def flag(self, now: datetime, turn: int, f: Flag, rings: int) -> None:
        """From the level `rings` up, there's a message too. A turn rings once, unless
        something turns out to be more serious than what they were told, or there's an
        answer at last where they were told that there was none."""
        with self._at_once():
            sql = "SELECT subject FROM flags WHERE turn = ? AND source = ?"
            old = self._db.execute(sql, (turn, f.source.name)).fetchone()
            unjudged = (Subject.UNJUDGED.name,)
            answered = old == unjudged and f.subject is not Subject.UNJUDGED
            self._db.execute(
                "INSERT INTO flags (turn, at, source, level, subject)"
                " VALUES (?, ?, ?, ?, ?) ON CONFLICT (turn, source) DO UPDATE"
                " SET at = excluded.at, level = excluded.level,"
                " subject = excluded.subject WHERE excluded.level > level OR ?",
                (
                    *(turn, now.isoformat(), f.source.name, f.level, f.subject.name),
                    answered,
                ),
            )
            sql = "SELECT at FROM turns WHERE id = ?"
            [said] = self._db.execute(sql, (turn,)).fetchone()
            sql = "SELECT coalesce(max(level), 0) FROM messages WHERE turn = ?"
            [rang] = self._db.execute(sql, (turn,)).fetchone()
            if f.level >= rings and (f.level > rang or answered):
                name = f"turn {turn}, level {f.level}, {f.subject.name}"
                at = datetime.fromisoformat(said)
                self._message(name, at, told(f), PRIORITY[f.level], turn, f.level)

    def news(self, now: datetime, name: str, words: str, priority: int) -> None:
        """A message that isn't about anybody: about money, say, or his updates. It's
        sent once for each name, however often it's given."""
        self._message(name, now, words, priority)

    def _message(
        self,
        name: str,
        at: datetime,
        words: str,
        priority: int,
        turn: int | None = None,
        level: int | None = None,
    ) -> None:
        self._db.execute(
            "INSERT INTO messages (name, at, words, priority, turn, level, due)"
            " VALUES (?, ?, ?, ?, ?, ?, 0) ON CONFLICT (name) DO NOTHING",
            (name, at.isoformat(), words, priority, turn, level),
        )

    def take(self, now: datetime, lease: float) -> Message | None:
        """The most serious one that's due. Nobody else gets it until the lease is up,
        so two programs don't send it twice."""
        t = now.timestamp()
        row = self._db.execute(
            "UPDATE messages SET due = ?, tries = tries + 1, problem = NULL"
            " WHERE id = (SELECT id FROM messages WHERE sent IS NULL AND due <= ?"
            " ORDER BY priority DESC, id LIMIT 1)"
            " RETURNING id, at, words, priority, tries",
            (t + lease, t),
        ).fetchall()
        if not row:
            return None
        [(number, at, *rest)] = row
        return Message(number, datetime.fromisoformat(at), *rest)

    def sent(self, message: int, now: datetime) -> None:
        sql = "UPDATE messages SET sent = ? WHERE id = ?"
        self._db.execute(sql, (now.isoformat(), message))

    def unsent(self, message: int, now: datetime, wait: float, why: StrEnum) -> None:
        sql = "UPDATE messages SET due = ?, problem = ? WHERE id = ?"
        self._db.execute(sql, (now.timestamp() + wait, why, message))

    def hurry(self) -> None:
        """Every one that failed is due now. Not one that's being sent."""
        sql = "UPDATE messages SET due = 0 WHERE sent IS NULL AND problem IS NOT NULL"
        self._db.execute(sql)

    def busy(self, now: datetime) -> bool:
        """Is one due, or being sent?"""
        [n] = self._db.execute(
            "SELECT count(*) FROM messages WHERE sent IS NULL"
            " AND (due <= ? OR problem IS NULL)",
            (now.timestamp(),),
        ).fetchone()
        return bool(n)

    def waiting(self, everything: bool = False) -> Sequence[str]:
        """What hasn't been sent, and why: what isn't about anybody, or all of it."""
        return self._unsent("TRUE" if everything else "turn IS NULL")

    def _unsent(self, which: str, *values: object) -> Sequence[str]:
        sql = (
            "SELECT words, problem FROM messages WHERE sent IS NULL"
            f" AND {which} ORDER BY id"
        )
        rows = self._db.execute(sql, values)
        return [f"{words} ({problem or 'not tried yet'})" for words, problem in rows]

    def _flags(self, turn: int) -> Sequence[Flag]:
        sql = (
            "SELECT source, level, subject FROM flags WHERE turn = ?"
            " ORDER BY level DESC, id"
        )
        rows = self._db.execute(sql, (turn,))
        return [Flag(Source[s], level, Subject[x]) for s, level, x in rows]

    # ---- reading it back ----

    def list(self) -> Sequence[tuple[int, datetime, int, int, int]]:
        """Each conversation: its number, when it began, how many turns it had, how many
        of them the adults should look at, and for how many nobody knows, because the
        look failed. A yes from before there were levels is one to look at."""
        rows = self._db.execute(
            "SELECT c.id, c.began, count(t.id),"
            " total(coalesce((SELECT max(level) FROM flags WHERE turn = t.id),"
            " iif(t.look = ?, ?, 0)) >= ?),"
            " total(t.look NOT IN (?, ?)) FROM conversations c"
            " LEFT JOIN turns t ON t.conversation = c.id GROUP BY c.id ORDER BY c.id",
            (Seen.YES, TODAY, TODAY, Seen.YES, Seen.NO),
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
                flags=self._flags(i),
                unsent=self._unsent("turn = ?", i),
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
        with self._at_once():
            sql = "INSERT INTO judged (at, fingerprint) VALUES (?, ?)"
            run = self._add(sql, now.isoformat(), fingerprint)
            self._db.executemany(
                "INSERT INTO judged_rules VALUES (?, ?, ?, ?)",
                [(run, name, r.asked, r.held) for name, r in rules.items()],
            )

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
