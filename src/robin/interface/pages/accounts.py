"""Who may sign in to the adults' pages, and with which passkeys. In a file of its own,
for its owner only: nothing of the mind's is in it, and nothing that anybody said.

    accounts = Accounts(path, clock)
    accounts.sync(desk.adults())            # nobody else can ever have an account
    secret = accounts.invite("marigold")    # for a new device: it works once
    token = accounts.open(person)           # goes into a cookie
    accounts.session(token)

**There's no password.** The first passkey comes from an invitation, which somebody has
to make at the Mac. It's used in one thread. Of invitations and cookies the file has
only hashes, and quick ones will do, because those are 256 random bits.

Much of this follows the sign-in of another project of the owner's.
"""

import hashlib
import os
import secrets
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from robin.between import Adult

IDLE = timedelta(days=7)  # a session ends when it hasn't been used for this long
LONGEST_IN = timedelta(days=30)  # and after this, however much it has been used
FRESH = timedelta(minutes=15)  # what can't be undone needs a sign-in as recent as this
ASKED = timedelta(minutes=5)  # to answer a passkey's challenge
INVITED = timedelta(minutes=10)  # to scan the code, and add a passkey

SCHEMA = """
CREATE TABLE IF NOT EXISTS people (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, handle BLOB NOT NULL UNIQUE,
    here INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS passkeys (
    id INTEGER PRIMARY KEY AUTOINCREMENT, person TEXT NOT NULL REFERENCES people,
    credential BLOB NOT NULL UNIQUE, key BLOB NOT NULL, count INTEGER NOT NULL,
    device TEXT NOT NULL, added TEXT NOT NULL, used TEXT);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, person TEXT NOT NULL REFERENCES people,
    used TEXT NOT NULL, proved TEXT NOT NULL,
    began TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS challenges (
    challenge TEXT PRIMARY KEY, purpose TEXT NOT NULL, person TEXT,
    until TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invitations (
    person TEXT PRIMARY KEY REFERENCES people, secret TEXT NOT NULL,
    until TEXT NOT NULL);
"""


class Refused(Exception):
    """Its text is for the adult."""


class Purpose(StrEnum):
    """What a passkey was asked for. One for a sign-in can't add a passkey."""

    SIGN_IN = "sign in"
    PROVE = "prove"  # that it's still them
    ADD = "add"


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    handle: bytes  # what a passkey calls them: random, and says nothing


@dataclass(frozen=True)
class Passkey:
    id: int
    person: str
    credential: bytes
    key: bytes
    count: int
    device: str
    added: datetime
    used: datetime | None


@dataclass(frozen=True)
class Session:
    person: Person
    fresh: bool  # they signed in, or proved that it's them, a moment ago
    token: str  # its hash


def digest(token: str | bytes) -> str:
    data = token.encode() if isinstance(token, str) else token
    return hashlib.sha256(data).hexdigest()


class Accounts:
    def __init__(self, path: Path, clock: Callable[[], datetime]) -> None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA secure_delete = ON")
        self._db.executescript(SCHEMA)
        # In UTC, so that times can be compared as they're written.
        self._now = lambda: clock().astimezone(UTC)

    def close(self) -> None:
        self._db.close()

    # ---- people ----

    def sync(self, adults: Sequence[Adult]) -> None:
        """Only these. Whoever isn't among them any more is signed out, and what they
        signed in with is gone, or it would work for the next one with their id."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute("UPDATE people SET here = 0")
            for a in adults:
                self._db.execute(
                    "INSERT INTO people (id, name, handle) VALUES (?, ?, ?)"
                    " ON CONFLICT (id) DO UPDATE SET name = excluded.name, here = 1",
                    (a.id, a.name, secrets.token_bytes(32)),
                )
            for table in ("sessions", "passkeys", "invitations"):
                self._db.execute(
                    f"DELETE FROM {table} WHERE person IN"
                    " (SELECT id FROM people WHERE NOT here)"
                )

    def person(self, id: str) -> Person | None:
        row = self._db.execute(
            "SELECT id, name, handle FROM people WHERE id = ? AND here", (id,)
        ).fetchone()
        return Person(*row) if row else None

    # ---- a new device ----

    def invite(self, person: str) -> str:
        """What the code at the Mac has in it. An earlier one stops working."""
        if self.person(person) is None:
            raise Refused("There's no adult with that id.")
        secret, until = secrets.token_urlsafe(32), self._now() + INVITED
        self._db.execute(
            "INSERT OR REPLACE INTO invitations VALUES (?, ?, ?)",
            (person, digest(secret), until.isoformat()),
        )
        return secret

    def invited(self, secret: str) -> Person | None:
        """Whom it's for, if it still works. It goes on working until `accepted`, so
        that somebody whose Face ID fails can try again."""
        row = self._db.execute(
            "SELECT person, until FROM invitations WHERE secret = ?", (digest(secret),)
        ).fetchone()
        if row is None or self._now() > datetime.fromisoformat(row[1]):
            return None
        return self.person(row[0])

    def accepted(self, person: Person) -> None:
        self._db.execute("DELETE FROM invitations WHERE person = ?", (person.id,))

    # ---- being signed in ----

    def open(self, person: Person) -> str:
        """The token, for a cookie. It's nowhere else."""
        token, now = secrets.token_urlsafe(32), self._now().isoformat()
        self._db.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
            (digest(token), person.id, now, now, now),
        )
        return token

    def session(self, token: str) -> Session | None:
        key, now = digest(token), self._now()
        row = self._db.execute(
            "SELECT person, used, proved, began FROM sessions WHERE token = ?", (key,)
        ).fetchone()
        if row is None:
            return None
        person = self.person(row[0])
        used, proved, began = (datetime.fromisoformat(x) for x in row[1:])
        if person is None or now - used > IDLE or now - began > LONGEST_IN:
            self._db.execute("DELETE FROM sessions WHERE token = ?", (key,))
            return None
        self._db.execute(
            "UPDATE sessions SET used = ? WHERE token = ?", (now.isoformat(), key)
        )
        fresh = now - proved <= FRESH
        return Session(person, fresh, key)

    def prove(self, session: Session) -> None:
        """It's still them."""
        self._db.execute(
            "UPDATE sessions SET proved = ? WHERE token = ?",
            (self._now().isoformat(), session.token),
        )

    def sign_out(self, session: Session) -> None:
        self._db.execute("DELETE FROM sessions WHERE token = ?", (session.token,))

    # ---- passkeys. What they prove is worked out in passkeys.py ----

    def ask(self, purpose: Purpose, person: str | None) -> bytes:
        """A challenge. It can be answered once."""
        challenge, now = secrets.token_bytes(32), self._now()
        self._db.execute("DELETE FROM challenges WHERE until < ?", (now.isoformat(),))
        self._db.execute(
            "INSERT INTO challenges VALUES (?, ?, ?, ?)",
            (digest(challenge), purpose, person, (now + ASKED).isoformat()),
        )
        return challenge

    def answered(self, challenge: bytes, purpose: Purpose, person: str | None) -> bool:
        """Was it asked, for that, of them, and a moment ago? It's gone after this,
        whatever the answer."""
        row = self._db.execute(
            "DELETE FROM challenges WHERE challenge = ?"
            " RETURNING purpose, person, until",
            (digest(challenge),),
        ).fetchone()
        return (
            row is not None
            and (row[0], row[1]) == (purpose, person)
            and self._now() <= datetime.fromisoformat(row[2])
        )

    def passkeys(self, person: str) -> list[Passkey]:
        return self._passkeys("person = ?", person)

    def passkey(self, credential: bytes) -> Passkey | None:
        return next(iter(self._passkeys("credential = ?", credential)), None)

    def _passkeys(self, which: str, value: object) -> list[Passkey]:
        rows = self._db.execute(
            f"SELECT id, person, credential, key, count, device, added, used"
            f" FROM passkeys WHERE {which} ORDER BY id",
            (value,),
        )
        return [
            Passkey(
                id,
                person,
                credential,
                key,
                count,
                device,
                datetime.fromisoformat(added),
                datetime.fromisoformat(used) if used else None,
            )
            for id, person, credential, key, count, device, added, used in rows
        ]

    def add_passkey(
        self, person: str, credential: bytes, key: bytes, count: int, device: str
    ) -> None:
        if self.passkey(credential):
            raise Refused("That passkey is here already.")
        self._db.execute(
            "INSERT INTO passkeys (person, credential, key, count, device, added)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (person, credential, key, count, device, self._now().isoformat()),
        )

    def used_passkey(self, id: int, count: int) -> None:
        self._db.execute(
            "UPDATE passkeys SET count = ?, used = ? WHERE id = ?",
            (count, self._now().isoformat(), id),
        )

    def remove_passkey(self, session: Session, id: int) -> None:
        """All of their other devices are signed out at once, because a phone may be
        lost, and which device a session is on can't be told: phones share passkeys."""
        person = session.person.id
        mine = [p.id for p in self.passkeys(person)]
        if id not in mine:
            raise Refused("There's no passkey like that.")
        if len(mine) == 1:
            raise Refused("It's your only way in. Add another device first.")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute("DELETE FROM passkeys WHERE id = ?", (id,))
            self._db.execute(
                "DELETE FROM sessions WHERE person = ? AND token != ?",
                (person, session.token),
            )
