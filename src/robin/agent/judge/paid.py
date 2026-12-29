"""Every answer that has been paid for, so that none is paid for twice.

    paid = Paid(Shelf(folder), claude, now, limit=2.00)
    want = Want(Part.JUDGE, request, "1")
    await paid.buy([want])           # only if it isn't there yet
    paid.shelf.get(want)             # its answer

Each is kept under all that produced it: the model, its settings, the exact text, and
which of the runs it's for. Change one letter and it's another. So is the next answer to
the same thing, if one was no use: Want.tries and Again. The money is written
down before it's spent, at its worst, and put right afterwards.

`limit` is for this run, and it never goes over that. Nothing is asked for without room
for the most that it could cost. A batch can't be stopped part way, so no more go in it
than there's room for, and what's left goes in the next.
"""

import asyncio
import hashlib
import json
import os
import sqlite3
from collections import Counter
from collections.abc import Callable, Sequence, Set
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from robin.agent.claude import Batches, End, Gone, Request, Unreachable, Why
from robin.agent.models import BATCH, MIND, OPINION, Model, Price, Usage, cost, worst
from robin.between import Trouble

AT_ONCE = 8  # requests
WAITS = (0, 2, 8, 30)  # s before each try
LOOK = 20.0  # s between looks at a batch
TRIES = 3  # at one judgement, if the answer is cut off or declined
# For estimates: sentences in one of his answers, and how many of them are doubted.
PER_TURN = 4
DOUBTED = 0.03
PATIENCE = 30 * 60.0  # s for a batch, and then it's left to be fetched next time
_TABLES = """
CREATE TABLE IF NOT EXISTS answers (
    key TEXT PRIMARY KEY, at TEXT NOT NULL, part TEXT NOT NULL, model TEXT NOT NULL,
    text TEXT NOT NULL, why TEXT NOT NULL, usage TEXT NOT NULL, content TEXT NOT NULL,
    price REAL NOT NULL, took REAL);
CREATE TABLE IF NOT EXISTS spending (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, part TEXT NOT NULL, dollars REAL NOT NULL,
    settled INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY, part TEXT NOT NULL, model TEXT NOT NULL, keys TEXT NOT NULL,
    spending INTEGER NOT NULL REFERENCES spending, open INTEGER NOT NULL);
"""


class Part(StrEnum):
    HIM = "him"
    CHECK = "the check"
    OPINION = "the second opinion"
    LOOK = "the second look"
    NOTES = "taking notes"
    DREAM = "dreaming"
    JUDGE = "the judge"
    CLOCK = "the clock"  # timing him: clock.py. None of it is kept, so only the money


# Dollars for one answer, until there are some to go by. From order 32's live runs, and
# from what the judge in the owner's other project used.
GUESS = {
    Part.HIM: 0.002,
    Part.CHECK: 0.00005,
    Part.OPINION: 0.001,
    Part.LOOK: 0.00002,
    Part.NOTES: 0.008,
    Part.DREAM: 0.015,
    Part.JUDGE: 0.02,
    Part.CLOCK: 0.0,
}


@dataclass(frozen=True)
class Want:
    part: Part
    request: Request
    run: str  # the same request in another run is another answer

    @property
    def key(self) -> str:
        r, m = self.request, self.request.model
        how = [m.name, m.effort, m.thinks, m.most, r.system, list(r.messages), r.shape]
        how += [list(r.tools)] if r.tools else []  # none is as it was before order 36
        text = json.dumps([self.run, *how], sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()  # a batch takes 64 letters

    @property
    def tries(self) -> list[Want]:
        """This, and what's bought instead if its answer is no use. Only the judge gets
        another go. What he and the check came out with is what they'd really do."""
        again = range(2, TRIES + 1) if self.part is Part.JUDGE else ()
        return [self, *map(self.nth, again)]

    def nth(self, n: int) -> Want:
        """The answer to the same thing when it's asked again. The first is as it is."""
        return self if n == 1 else replace(self, run=f"{self.run}, try {n}")


class Again:
    """What he asks for while nobody waits: notes and dreams. If an answer is no use he
    asks the same again, and gets another. So here each has its own place, or he'd get
    the same one for ever. A place is taken only once its answer has come: one that was
    lost on the way is asked for again, and the next run mustn't find a gap and pay for
    it. Make a new one for each start, so that it counts alike."""

    def __init__(self, run: str) -> None:
        self._run, self._came = run, Counter[str]()

    def want(self, part: Part, r: Request) -> Want:
        first = Want(part, r, self._run)
        return first.nth(self._came[first.key] + 1)

    def came(self, want: Want) -> None:
        """Its answer is on the shelf, and he's given it."""
        self._came[replace(want, run=self._run).key] += 1


@dataclass(frozen=True)
class Answer:
    text: str
    end: End


@dataclass(frozen=True)
class Sent:
    """A batch that hasn't been fetched yet."""

    id: str
    part: str
    model: Model
    keys: set[str]
    spending: int  # its number


class OverLimit(Exception):
    """The next request could go over this run's limit."""


class NotBack(Exception):
    """A batch isn't finished. Its text is the batch's id."""


class Shelf:
    """The file. Only its owner can read it: it holds what was said."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / "judge.db"
        os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
        self._db = sqlite3.connect(path, autocommit=True)
        self._db.executescript(_TABLES)
        columns = {c[1] for c in self._db.execute("PRAGMA table_info(answers)")}
        if "took" not in columns:  # a file from before order 49
            self._db.execute("ALTER TABLE answers ADD COLUMN took REAL")

    def close(self) -> None:
        self._db.close()

    def get(self, want: Want) -> Answer | None:
        """The first try that was finished. If none was, the last one."""
        answer = None
        for one in want.tries:
            found = self._read(one)
            if found is None:
                break
            answer = found
            if answer.end.why is Why.DONE:
                break
        return answer

    def has(self, want: Want) -> bool:
        """This very one, whatever came of it."""
        return self._read(want) is not None

    def lacking(self, want: Want) -> Want | None:
        """What there is still to buy for it."""
        for one in want.tries:
            found = self._read(one)
            if found is None:
                return one
            if found.end.why is Why.DONE:
                break
        return None

    def _read(self, want: Want) -> Answer | None:
        sql = "SELECT text, why, usage, content FROM answers WHERE key = ?"
        row = self._db.execute(sql, (want.key,)).fetchone()
        if row is None:
            return None
        text, why, usage, content = row
        end = End(Why(why), Usage(**json.loads(usage)), tuple(json.loads(content)))
        return Answer(text, end)

    def put(
        self,
        now: datetime,
        key: str,
        part: str,
        model: Model,
        text: str,
        end: End,
        took: float | None = None,  # s. None: by the batch, so nobody knows
    ) -> None:
        self._db.execute(
            "INSERT OR IGNORE INTO answers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                key,
                now.isoformat(),
                part,
                model.name,
                text,
                end.why,
                json.dumps(asdict(end.usage)),
                json.dumps(list(end.content)),
                cost(model, end.usage),
                took,
            ),
        )

    def times(self, part: Part, model: Model) -> list[float]:
        """How long each answer took that was asked for by itself, quickest first."""
        sql = (
            "SELECT took FROM answers WHERE part = ? AND model = ?"
            " AND took IS NOT NULL ORDER BY took"
        )
        return [t for (t,) in self._db.execute(sql, (part, model.name))]

    def usual(self, part: Part, model: Model) -> float:
        """What one answer costs, going by the last 200, at the full price."""
        sql = (
            "SELECT avg(price) FROM (SELECT price FROM answers WHERE part = ?"
            " AND model = ? ORDER BY rowid DESC LIMIT 200)"
        )
        [dollars] = self._db.execute(sql, (part, model.name)).fetchone()
        guess = GUESS[part]
        if part is Part.JUDGE:  # that guess is for Opus
            guess *= model.price.written / 20
        if part is Part.OPINION:
            guess *= model.price.written / OPINION.price.written
        if part is Part.HIM:
            guess *= model.price.written / MIND.price.written
        return guess if dollars is None else dollars

    # ---- money ----

    def spend(self, now: datetime, part: str, dollars: float) -> int:
        sql = "INSERT INTO spending (at, part, dollars, settled) VALUES (?, ?, ?, 0)"
        row = self._db.execute(sql, (now.isoformat(), part, dollars)).lastrowid
        assert row is not None
        return row

    def settle(self, number: int, dollars: float) -> None:
        sql = "UPDATE spending SET dollars = ?, settled = 1 WHERE id = ?"
        self._db.execute(sql, (dollars, number))

    def spent(self, after: int = 0) -> dict[Part, float]:
        """By everything written down after that number."""
        sql = "SELECT part, total(dollars) FROM spending WHERE id > ? GROUP BY part"
        found = dict(self._db.execute(sql, (after,)).fetchall())
        return {part: found.get(part, 0.0) for part in Part}

    def last(self) -> int:
        [n] = self._db.execute("SELECT coalesce(max(id), 0) FROM spending").fetchone()
        return n

    # ---- batches ----

    def sent(
        self, batch: str, part: str, model: Model, keys: list[str], n: int
    ) -> None:
        row = (batch, part, json.dumps(asdict(model)), json.dumps(keys), n)
        self._db.execute("INSERT INTO batches VALUES (?, ?, ?, ?, ?, 1)", row)

    def waiting(self) -> list[Sent]:
        """Those that haven't been fetched."""
        sql = "SELECT id, part, model, keys, spending FROM batches WHERE open"
        found: list[Sent] = []
        for batch, part, model, keys, number in self._db.execute(sql).fetchall():
            m = json.loads(model)
            m["price"] = Price(**m["price"])
            found.append(Sent(batch, part, Model(**m), set(json.loads(keys)), number))
        return found

    def give_up(self, batch: str) -> bool:
        """Its answers are lost, says a person. What it cost stays at its worst. False
        if nobody was waiting for it."""
        waited = batch in {s.id for s in self.waiting()}
        if waited:
            self.fetched(batch)
        return waited

    def fetched(self, batch: str) -> None:
        self._db.execute("UPDATE batches SET open = 0 WHERE id = ?", (batch,))


def _most(r: Request) -> float:
    # A token is at least a byte. For ordinary words, two is still on the safe side.
    rest = [list(r.messages), r.shape, list(r.tools)]
    text = r.system + json.dumps(rest, ensure_ascii=False)
    return worst(r.model, len(text.encode()) // 2 + 500)


class Paid:
    def __init__(
        self,
        shelf: Shelf,
        claude: Batches,
        now: Callable[[], datetime],
        limit: float,
        say: Callable[[str], None] = lambda _: None,
    ) -> None:
        self.shelf, self._claude, self._now = shelf, claude, now
        self._limit, self._tell = limit, say
        self._since = shelf.last()

    @property
    def spent(self) -> dict[Part, float]:
        """In this run."""
        return self.shelf.spent(self._since)

    def _fits(self, dollars: float) -> bool:
        return sum(self.spent.values()) + dollars <= self._limit

    async def buy(self, wants: Sequence[Want], batch: bool = False) -> None:
        """Whatever of these isn't there yet. If it can't all be had, what has come is
        kept, and it raises Unreachable, OverLimit, NotBack or Unseen."""
        while missing := self._missing(wants):
            # Some may be in a batch that a stopped run sent.
            if await self._fetch(missing.keys()):
                continue
            await (self._batch if batch else self._each)(missing)

    def _missing(self, wants: Sequence[Want]) -> dict[str, Want]:
        lacking = [self.shelf.lacking(w) for w in wants]
        return {w.key: w for w in lacking if w is not None}

    async def _each(self, wants: dict[str, Want]) -> None:
        room, broken = asyncio.Semaphore(AT_ONCE), list[Exception]()

        async def one(want: Want) -> None:
            async with room:
                if broken:  # the rest would only fail too
                    return
                try:
                    await self._one(want)
                except (Unreachable, OverLimit) as e:
                    broken.append(e)

        async with asyncio.TaskGroup() as group:
            for want in wants.values():
                group.create_task(one(want))
        if broken:
            raise broken[0]

    async def _one(self, want: Want) -> None:
        r, most = want.request, _most(want.request)
        failed = Unreachable(Trouble.BUSY)
        for wait in WAITS:
            await asyncio.sleep(wait)
            if not self._fits(most):
                raise OverLimit
            number = self.shelf.spend(self._now(), want.part, most)
            clock = asyncio.get_running_loop().time
            began = clock()
            try:
                text, end = await self._ask(want)
            except Unreachable as e:
                self.shelf.settle(number, most * e.billed)
                failed = e
                if not e.again:
                    break
                continue
            took = clock() - began
            self.shelf.put(self._now(), want.key, want.part, r.model, text, end, took)
            self.shelf.settle(number, cost(r.model, end.usage))
            return
        raise failed

    async def _ask(self, want: Want) -> tuple[str, End]:
        if want.part is not Part.HIM:
            return await self._claude.ask(want.request)
        # His own way of asking, because his thinking has to be sent back to him.
        text, end = "", None
        async for x in self._claude.stream(want.request):
            if isinstance(x, End):
                end = x
            else:
                text += x
        if end is None:
            raise Unreachable(Trouble.NETWORK)
        return text, end

    # ---- by the batch ----

    async def _batch(self, wants: dict[str, Want]) -> None:
        """As many of them as there's room for, if each costs the most that it can."""
        [(part, model)] = {(w.part, w.request.model) for w in wants.values()}
        most, some = 0.0, dict[str, Want]()
        for key, want in wants.items():
            its = _most(want.request) * BATCH
            if not self._fits(most + its):
                break
            most += its
            some[key] = want
        if not some:
            raise OverLimit
        wants = some
        number = self.shelf.spend(self._now(), part, most)
        try:
            batch = await self._claude.send({k: w.request for k, w in wants.items()})
        except Unreachable as e:
            self.shelf.settle(number, most * e.billed)
            raise
        self.shelf.sent(batch, part, model, list(wants), number)
        self._tell(f"{len(wants)} questions sent to the batch service, as {batch}")
        await self._fetch(wants.keys())
        if not all(map(self.shelf.has, wants.values())):
            raise Unreachable(Trouble.BUSY, billed=False)

    async def _fetch(self, wanted: Set[str]) -> bool:
        """The batches with any of these in them. Were there any?"""
        until = asyncio.get_running_loop().time() + PATIENCE
        waiting = [s for s in self.shelf.waiting() if s.keys & wanted]
        for sent in waiting:
            try:
                while (answers := await self._claude.fetch(sent.id)) is None:
                    if asyncio.get_running_loop().time() >= until:
                        raise NotBack(sent.id)
                    await asyncio.sleep(LOOK)
            except Gone:  # nobody knows what it cost, so that stays at its worst
                self.shelf.fetched(sent.id)
                continue
            dollars = 0.0
            for key, (text, end) in answers.items():
                self.shelf.put(self._now(), key, sent.part, sent.model, text, end)
                dollars += cost(sent.model, end.usage) * BATCH
            self.shelf.settle(sent.spending, dollars)
            self.shelf.fetched(sent.id)
        return bool(waiting)
