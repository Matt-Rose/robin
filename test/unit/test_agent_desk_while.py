"""He talks, looks again, takes notes and starts anew, while the adults delete, read and
change settings on their pages. Whatever comes in between, nothing is lost, half done or
sent to a Claude after it's been deleted."""

import random
import sqlite3
from collections.abc import AsyncGenerator, Callable
from contextlib import suppress
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, PretendClaude, World, done, fact, put_pass
from desk_sim import RealLife

from robin.agent import memory, second_look
from robin.agent.claude import End, Request
from robin.agent.may_have import Seen
from robin.agent.mind import REST
from robin.agent.models import Usage
from robin.agent.nightly import nightly
from robin.agent.private import load
from robin.agent.store import OVER, Store
from robin.between import Cant, Value

HURT = "My knee hurts"
AN_HOUR = 3600.0


# ---- each by itself ----


def test_what_was_deleted_while_he_looked_at_another_is_never_looked_at(
    tmp_path: Path,
) -> None:
    life = RealLife(tmp_path)
    talks = [life.says(f"{HURT}, number {i}") for i in range(3)]
    for _, turn in talks:
        life.store.looked(START, turn, Seen.LATE, 0)
    w = World(life.record, start=START + timedelta(hours=1))
    life.time = w.now()
    deleted: list[int] = []
    ask = w.claude.ask

    async def meanwhile(r: Request) -> tuple[str, End]:
        found = await ask(r)
        if w.claude.looked and not deleted:
            deleted.append(talks[1][0])
            life.desk.delete(life.adult, talks[1][0])
        return found

    w.claude.ask = meanwhile
    w.wake()
    w.wait(2 * REST)
    assert deleted and w.claude.looked == [f"{HURT}, number {i}" for i in (2, 0)]
    w.close()


def test_what_is_deleted_while_its_looked_at_raises_nothing(tmp_path: Path) -> None:
    life = RealLife(tmp_path)
    c, turn = life.says(HURT)
    life.store.looked(START, turn, Seen.LATE, 0)
    w = World(life.record, start=START + timedelta(hours=1))
    life.time = w.now()
    w.claude.troubled = ("hurts",)
    ask = w.claude.ask

    async def meanwhile(r: Request) -> tuple[str, End]:
        found = await ask(r)
        if w.claude.looked and life.desk.conversation(c):
            life.desk.delete(life.adult, c)
        return found

    w.claude.ask = meanwhile
    w.wake()
    w.wait(2 * REST)
    assert w.claude.looked == [HURT] and life.desk.waiting() == []
    assert "crash" not in w.logged.lower() and list(w.store.list()) == []
    w.close()


def test_his_last_line_has_a_place_though_the_conversation_is_deleted(
    tmp_path: Path,
) -> None:
    life = RealLife(tmp_path)
    w = World(life.record, supervised=True)
    w.claude.answers("Hello.")
    w.type("hi")
    w.wait(AN_HOUR)
    life.time = w.now()
    life.desk.delete(life.adult, 1)
    w.runner.run(w.mind.time_is_up())
    [heading] = life.desk.conversations(None, 9)
    talk = life.desk.conversation(heading.number)
    assert talk and len(talk.after) == 1 and not talk.turns
    w.close()


# ---- all of it at once ----


class Chatty(PretendClaude):
    """It always has an answer, and `meanwhile` is called whenever he waits for it."""

    def __init__(self) -> None:
        super().__init__()
        self.meanwhile: Callable[[], None] = lambda: None
        self.sees: Callable[[Request], None] = lambda r: None
        self.troubled = ("hurts",)
        self.looks_take = 0.5  # any slower, and it's asked the same again

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        self.sees(r)
        for piece in ("Hm. ", "Really? "):
            self.meanwhile()
            yield piece
        yield done("Hm. Really?")

    async def ask(self, r: Request) -> tuple[str, End]:
        self.sees(r)
        self.meanwhile()
        found = await super().ask(r)
        self.meanwhile()
        return found

    async def warm(self, r: Request) -> Usage:
        self.sees(r)
        return await super().warm(r)


def to_read(shown: str) -> set[str]:
    """Each flag of a level that matters, and each turn that no look could judge,
    however that went: whoever has read what was said there knows as much as a look."""
    each = [x.split("-") for x in shown.split(".") if x]
    looks = {x[0] for x in each if len(x) == 2 and x[1] != "YES"}
    return looks | {"-".join(x) for x in each if len(x) == 4 and x[2] != "1"}


class Together:
    """Him, the pages and the phones, and what must be so whatever they've done."""

    def __init__(self, folder: Path, seed: int) -> None:
        self.dice = random.Random(seed)
        self.life = RealLife(folder)
        self.life.store.close()
        self.life.set("day = 1.00", "day = 40.00")
        self.life.set("month = 5.00", "month = 900.00")
        self.life.now = lambda: self.w.now()  # pyright: ignore[reportAttributeAccessIssue]
        self.desk = self.life.another()
        self.claude = Chatty()
        self.claude.meanwhile = self.meanwhile
        self.claude.sees = self.sees
        self.claude.takes_notes = self.notes
        self.talks: dict[int, dict[int, str]] = {}  # each conversation, and its words
        self.last: dict[int, datetime] = {}
        self.gone: dict[str, int] = {}  # what was deleted, and the newest talk then
        self.shown: list[tuple[int, str]] = []
        self.acknowledged: set[str] = set()
        self.changes = self.said = 0
        self.settings = self.read_settings()
        self.on = self.aged = False
        self.versions = [self.desk.settings().version]
        self.did: dict[str, int] = {}
        self.start(START)

    # ---- him ----

    def start(self, at: datetime) -> None:
        home = load(self.life.private)  # whatever has been done to it
        self.w = World(self.life.record, home=home, claude=self.claude, start=at)
        before = {n for n, *_ in self.w.store.list()}
        assert before == set(self.talks)
        months = home.settings.months_kept
        come = nightly(self.w.store, self.life.record, at, months)
        assert not come.troubles
        after = {n for n, *_ in self.w.store.list()}
        for n in before - after:
            assert at - self.last[n] > timedelta(days=27 * months)
            self.forget(n)
            self.aged = True
        self.w.wake()

    def forget(self, conversation: int) -> None:
        there = [n for n, *_ in self.w.store.list()]  # one may have begun just now
        newest = max([*self.talks, *there])
        for words in self.talks.pop(conversation).values():
            self.gone[words] = newest

    def sees(self, r: Request) -> None:
        """What was deleted is looked at by nobody any more, and nobody takes notes of
        it. He himself has it in mind only until the conversation that he's in ends."""
        now = max((n for n, *_ in self.w.store.list()), default=0)
        text = str(r.messages)
        for words, newest in self.gone.items():
            if words in text:
                assert r.shape is not second_look.SHAPE and r.shape is not memory.SHAPE
                assert now <= newest

    def notes(self, asked: dict[str, Any]) -> Any:
        turns = [t["number"] for t in asked["turns"]]
        return [fact(f"Fact {self.dice.random()}", turns[-1])]

    def meanwhile(self) -> None:
        if self.dice.random() < 0.12:
            self.on_the_pages()

    # ---- what may happen ----

    def step(self) -> None:
        what = self.dice.choices(
            [self.type, self.wait, self.again, self.post, self.on_the_pages],
            [5, 3, 0.4, 2, 9],
        )[0]
        what()
        self.count(what.__name__)

    def count(self, name: str) -> None:
        self.did[name] = self.did.get(name, 0) + 1

    def type(self) -> None:
        self.said += 1
        words = f"Word{self.said}w" + " hurts" * (self.dice.random() < 0.3)
        if self.dice.random() < 0.2:
            self.claude.each_look = [TimeoutError()]
        self.w.type(words)
        store = self.w.store
        c = store.read(store.list()[-1][0])
        assert c and c.turns[-1].heard == words
        self.talks.setdefault(c.id, {})[c.turns[-1].number] = words
        self.last[c.id] = c.turns[-1].at
        if self.dice.random() < 0.2:
            store.ask_to_forget(self.w.now(), c.turns[-1].number, words)

    def wait(self) -> None:
        self.w.wait(self.dice.choice([1, 70, 300, 700, 1000, 4000, 9000]))

    def again(self) -> None:
        self.w.runner.run(self.w.mind.close())
        at = self.w.now()
        self.w.close()
        self.start(at + timedelta(days=self.dice.choice([0, 0, 1, 40])))

    def post(self) -> None:
        store = self.w.store
        if message := store.take(self.w.now(), 60):
            self.meanwhile()
            self.meanwhile()
            if self.dice.random() < 0.7:
                store.sent(message.number, self.w.now())
            else:
                store.unsent(message.number, self.w.now(), 9, Seen.LATE)

    # ---- the pages ----

    def on_the_pages(self) -> None:
        what = self.dice.choice(
            [
                self.look, self.look, self.read, self.read, self.delete, self.delete,
                self.mark, self.delete_note, self.settle, self.change, self.change,
                self.by_hand, self.commission, self.judged, self.look_around,
            ]
        )  # fmt: skip
        what()
        self.count(what.__name__)

    def which(self) -> int:
        return self.dice.choice([*self.talks, 10**6])

    def who(self) -> str:
        return self.dice.choice(["marigold", "bertram"])

    def look(self) -> None:
        talk = self.desk.conversation(self.which())
        if talk:
            self.shown.append((talk.heading.number, talk.shown))

    def read(self) -> None:
        """Of what was shown just now, or long ago."""
        if self.shown:
            c, shown = self.dice.choice(self.shown[-6:])
            self.desk.read(self.who(), c, shown)
            self.acknowledged |= to_read(shown) if c in self.talks else set()

    def delete(self) -> None:
        c = self.which()
        over = c in self.talks and self.w.now() - self.last[c] >= OVER
        if over:
            self.desk.delete(self.who(), c)
            self.forget(c)
        else:
            with pytest.raises(Cant):
                self.desk.delete(self.who(), c)

    def mark(self) -> None:
        turns = self.talks.get(self.which(), {})
        for turn in list(turns)[:1]:
            self.desk.mark(self.who(), turn, self.dice.random() < 0.5, "Because.")

    def delete_note(self) -> None:
        if some := self.desk.notes():
            note = self.dice.choice(some)
            self.desk.delete_note(self.who(), note.number)
            assert note.number not in {n.number for n in self.desk.notes()}

    def settle(self) -> None:
        if some := self.desk.to_forget():
            self.desk.settle(self.who(), some[0].number)

    def change(self) -> None:
        new: dict[str, Value] = {
            "caps.day": f"{self.dice.randrange(20, 60)}.00",
            "months_kept": str(self.dice.randrange(1, 9)),
            "quiet.end": f"0{self.dice.randrange(5, 8)}:00",
        }
        name = self.dice.choice(list(new))
        value = self.dice.choice([new[name], "nonsense"])
        version = self.dice.choice(self.versions[-2:])
        fits = value != "nonsense" and version == self.desk.settings().version
        if fits:
            self.desk.change(self.who(), version, {name: value})
            self.changes += self.settings[name] != value
            self.settings[name] = value
            self.versions.append(self.desk.settings().version)
        else:
            with pytest.raises(Cant):
                self.desk.change(self.who(), version, {name: value})

    def by_hand(self) -> None:
        old, new = self.settings["caps.month"], f"{self.dice.randrange(800, 999)}.00"
        self.life.set(f"month = {old}", f"month = {new}")
        self.settings["caps.month"] = new

    def commission(self) -> None:
        on = self.dice.random() < 0.6
        if on and self.desk.not_ready():
            with pytest.raises(Cant):
                self.desk.commission(self.who(), True)
            return
        self.desk.commission(self.who(), on)
        self.changes += on != self.on
        self.on = on

    def judged(self) -> None:
        put_pass(self.life.record, load(self.life.private))

    def look_around(self) -> None:
        d = self.desk
        assert len(d.adults()) == 2 and d.spending().day_cap >= 20
        for some in (d.waiting(), d.faults(), d.held(), d.not_ready()):
            assert "Word" not in str(some)

    # ---- what must be so ----

    def read_settings(self) -> dict[str, Value]:
        return {x.name: x.value for x in self.desk.settings().each}

    def all_is_well(self) -> None:
        store = self.w.store
        assert self.read_settings() == self.settings
        assert self.desk.commissioned() == self.on
        assert len(self.desk.changes(10**6)) == self.changes
        headings = self.desk.conversations(None, 10**6)
        assert {h.number: h.turns for h in headings} == {
            n: len(t) for n, t in self.talks.items()
        }
        for h in headings:
            talk = self.desk.conversation(h.number)
            assert talk and talk.heading == h
            assert {t.number: t.heard for t in talk.turns} == self.talks[h.number]
            assert all(t.pieces for t in talk.turns)
            assert h.unread == bool(to_read(talk.shown) - self.acknowledged)
        # A note stays when its conversation has gone by itself, being too old.
        noted = {n.conversation for n in self.desk.notes()}
        assert noted <= {*self.talks, *[None] * self.aged}
        assert {r.conversation for r in self.desk.to_forget()} <= set(self.talks)
        assert store.unread() == {h.number for h in headings if h.unread}
        db = sqlite3.connect(self.life.record / "robin.db")
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        flagged = "SELECT turn FROM flags WHERE level >= 2"
        lost = f"{flagged} EXCEPT SELECT turn FROM messages"
        assert db.execute(lost).fetchall() == []  # each was put to a phone
        db.close()
        everything = (self.life.record / "robin.db").read_bytes()
        for words in list(self.gone)[-20:]:
            assert words.encode() not in everything
        hidden = [p for p in self.life.private.iterdir() if p.name[0] == "."]
        assert hidden == [] and "crash" not in self.w.logged.lower()


@pytest.mark.parametrize("seed", range(3))
def test_he_and_the_pages_at_once(tmp_path: Path, seed: int) -> None:
    t = Together(tmp_path, seed)
    for i in range(1000):
        try:
            t.step()
            if i % 10 == 9:
                t.all_is_well()
        except BaseException:
            print(f"seed {seed}, step {i}: {t.did}")
            raise
    t.all_is_well()
    print(t.did, len(t.gone), len(t.talks))
    assert len(t.did) == 5 + 11 and min(t.did.values()) > 5 and t.gone
    with suppress(RuntimeError):
        t.w.runner.run(t.w.mind.close())
    t.w.close()


def test_a_second_program_loses_nothing_either(tmp_path: Path) -> None:
    """The real way it runs: he and the pages in two threads, each with its own
    connection, and neither waits for the other to be done."""
    from threading import Thread

    life = RealLife(tmp_path)
    failed: list[Exception] = []
    turns: list[tuple[int, int]] = []

    def he() -> None:
        try:
            store = Store(life.record)
            for i in range(150):
                c = store.conversation(START, False, "claude")
                turns.append((c, store.turn(c, START, f"Word{i}w")))
            store.close()
        except Exception as e:
            failed.append(e)

    thread = Thread(target=he)
    life.time += timedelta(hours=1)
    thread.start()
    deleted: set[int] = set()
    while thread.is_alive() or len(deleted) < 40:
        for c, turn in turns[len(deleted) * 3 :][:1]:
            life.desk.mark(life.adult, turn, True, "")
            life.desk.delete(life.adult, c)
            deleted.add(c)
    thread.join()
    assert not failed and len(turns) == 150
    left = {h.number for h in life.desk.conversations(None, 999)}
    assert left == {c for c, _ in turns} - deleted
