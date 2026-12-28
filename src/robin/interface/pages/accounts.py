"""Who may sign in to the adults' pages, and what with. In a file of its own, for its
owner only: nothing of the mind's is in it, and nothing that anybody said.

    accounts = Accounts(path, clock)
    accounts.sync(desk.adults())            # nobody else can ever have an account
    accounts.set_password("marigold", "...")
    person = accounts.check_password("Marigold", "...", client)     # Wrong, or Slow
    token = accounts.open(person, "iPhone · Safari")    # goes into a cookie
    accounts.session(token)

It's used in one thread, so a guess is counted and checked in one step, and two at once
can't both slip through. The file has only hashes: of passwords slow ones (argon2), and
of tokens quick ones, because those are 256 random bits.

Much of this follows the sign-in of another project of the owner's.
"""

import hashlib
import hmac
import os
import secrets
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from robin.between import Adult

IDLE = timedelta(days=7)  # a session ends when it hasn't been used for this long
LONGEST_IN = timedelta(days=30)  # and after this, however much it has been used
FRESH = timedelta(minutes=15)  # what can't be undone needs a sign-in as recent as this
ASKED = timedelta(minutes=5)  # to answer a passkey's challenge

SHORTEST, LONGEST = 12, 1024  # letters in a password

FREE = 3  # wrong guesses in a row before anybody has to wait
# Then 1 s, and twice as long each time, up to these. Nobody is ever locked out, or a
# child could do that to an adult. By then it's 4 guesses an hour.
MOST = {"person": timedelta(minutes=15), "client": timedelta(hours=1)}
FORGOTTEN = timedelta(days=1)  # and then one device's wrong guesses don't count

SCHEMA = """
CREATE TABLE IF NOT EXISTS people (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, handle BLOB NOT NULL UNIQUE,
    password TEXT, here INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS passkeys (
    id INTEGER PRIMARY KEY AUTOINCREMENT, person TEXT NOT NULL REFERENCES people,
    credential BLOB NOT NULL UNIQUE, key BLOB NOT NULL, count INTEGER NOT NULL,
    device TEXT NOT NULL, added TEXT NOT NULL, used TEXT);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, person TEXT NOT NULL REFERENCES people,
    device TEXT NOT NULL, used TEXT NOT NULL, proved TEXT NOT NULL,
    began TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS challenges (
    challenge TEXT PRIMARY KEY, purpose TEXT NOT NULL, person TEXT,
    until TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS guesses (
    whose TEXT PRIMARY KEY, wrong INTEGER NOT NULL, last TEXT NOT NULL);
"""


class Wrong(Exception):
    """That isn't it. It never says whether it was the name or the password."""


class Slow(Exception):
    """Too many wrong guesses. This one wasn't even looked at."""

    def __init__(self, wait: timedelta) -> None:
        super().__init__("too many wrong guesses")
        self.wait = wait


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


def _plain(name: str) -> str:
    return " ".join(name.casefold().split())


def wait_after(wrong: int, most: timedelta) -> timedelta:
    over = wrong - FREE
    if over < 0:
        return timedelta(0)
    return min(timedelta(seconds=2 ** min(over, 20)), most)


class Accounts:
    def __init__(
        self,
        path: Path,
        clock: Callable[[], datetime],
        hasher: PasswordHasher | None = None,
    ) -> None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA secure_delete = ON")
        self._db.executescript(SCHEMA)
        # In UTC, so that times can be compared as they're written.
        self._now = lambda: clock().astimezone(UTC)
        self._key = secrets.token_bytes(32)
        self._hasher = hasher or PasswordHasher()
        # So that a name that isn't there takes as long as one that is.
        self._nobody = self._hasher.hash(secrets.token_urlsafe())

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
            for table in ("sessions", "passkeys"):
                self._db.execute(
                    f"DELETE FROM {table} WHERE person IN"
                    " (SELECT id FROM people WHERE NOT here)"
                )
            self._db.execute("UPDATE people SET password = NULL WHERE NOT here")

    def person(self, id: str) -> Person | None:
        row = self._db.execute(
            "SELECT id, name, handle FROM people WHERE id = ? AND here", (id,)
        ).fetchone()
        return Person(*row) if row else None

    def _named(self, name: str) -> str | None:
        """By their name or their id. Nobody, if two of them have it."""
        rows = self._db.execute("SELECT id, name FROM people WHERE here").fetchall()
        found = {i for i, n in rows if _plain(name) in (_plain(i), _plain(n))}
        return found.pop() if len(found) == 1 else None

    # ---- passwords ----

    def set_password(self, person: str, password: str) -> None:
        """Everybody who's signed in as them is signed out."""
        if not SHORTEST <= len(password) <= LONGEST:
            raise Refused(f"A password must have at least {SHORTEST} letters.")
        if self.person(person) is None:
            raise Refused("There's no adult with that id.")
        slow = self._hasher.hash(password)
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute(
                "UPDATE people SET password = ? WHERE id = ?", (slow, person)
            )
            self._db.execute("DELETE FROM sessions WHERE person = ?", (person,))
            self._forgive(f"person:{person}")

    def has_password(self, person: str) -> bool:
        row = self._db.execute(
            "SELECT password IS NOT NULL FROM people WHERE id = ?", (person,)
        ).fetchone()
        return bool(row and row[0])

    def check_password(self, name: str, password: str, client: str) -> Person:
        """Wrong, or Slow. The guess is counted before it's looked at."""
        id = self._named(name)
        # A name that nobody has is slowed down just as one that somebody has.
        whose = f"person:{id}" if id else f"nobody:{self._hidden(name)}"
        both = {whose: MOST["person"], f"client:{client}": MOST["client"]}
        now = self._now()
        waits = [self._wait(x, most, now) for x, most in both.items()]
        if (longest := max(waits)) > timedelta(0):
            raise Slow(longest)
        for x in both:
            self._db.execute(
                "INSERT INTO guesses VALUES (?, 1, ?) ON CONFLICT (whose)"
                " DO UPDATE SET wrong = wrong + 1, last = excluded.last",
                (x, now.isoformat()),
            )
        row = self._db.execute(
            "SELECT password FROM people WHERE id = ?", (id,)
        ).fetchone()
        slow = row[0] if row else None
        try:
            right = len(password) <= LONGEST and self._hasher.verify(
                slow or self._nobody, password
            )
        except VerificationError, InvalidHashError:
            right = False
        person = self.person(id) if id else None
        if not (right and slow and person):
            raise Wrong
        for x in both:
            self._forgive(x)
        return person

    def _forgive(self, whose: str) -> None:
        self._db.execute("DELETE FROM guesses WHERE whose = ?", (whose,))

    def _hidden(self, name: str) -> str:
        """Somebody may type their password where the name goes, so what's kept can't
        be worked back once the program has stopped."""
        return hmac.digest(self._key, _plain(name).encode(), "sha256").hex()

    def _wait(self, whose: str, most: timedelta, now: datetime) -> timedelta:
        row = self._db.execute(
            "SELECT wrong, last FROM guesses WHERE whose = ?", (whose,)
        ).fetchone()
        if row is None:
            return timedelta(0)
        wrong, last = row[0], datetime.fromisoformat(row[1])
        if now - last > FORGOTTEN:
            self._forgive(whose)
            return timedelta(0)
        return last + wait_after(wrong, most) - now

    # ---- being signed in ----

    def open(self, person: Person, device: str) -> str:
        """The token, for a cookie. It's nowhere else."""
        token, now = secrets.token_urlsafe(32), self._now().isoformat()
        self._db.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?)",
            (digest(token), person.id, device, now, now, now),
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
        lost. Which device a session is on can't be told: the lost one may have signed
        in with the password."""
        person = session.person.id
        mine = [p.id for p in self.passkeys(person)]
        if id not in mine:
            raise Refused("There's no passkey like that.")
        if len(mine) == 1 and not self.has_password(person):
            raise Refused("It's your only way in. Set a password first.")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute("DELETE FROM passkeys WHERE id = ?", (id,))
            self._db.execute(
                "DELETE FROM sessions WHERE person = ? AND token != ?",
                (person, session.token),
            )
