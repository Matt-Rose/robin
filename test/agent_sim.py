"""A pretend Claude, and a world to try the real program (robin.agent) in, with no
network, no key and no waiting.

    w = World(tmp_path)
    w.claude.answers("Hello. ", "How are you?")
    w.type("hi")
    assert w.said == ["Hello.", "How are you?"]

An answer is a list of steps: text, a number of seconds to wait, an End, or an
Unreachable. If its last step isn't an End, the stream just stops, as a lost connection
may.
"""

import asyncio
import json
import os
import re
import sqlite3
from collections.abc import AsyncGenerator, Callable, Collection, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from string import ascii_lowercase
from typing import Any

import numpy as np
import pytest
from clockwork import START as START, Loop as Loop, run as run
from numpy.typing import NDArray

from robin.agent import dream, memory, other_words, second_look, whole
from robin.agent.claude import End, Gone, Request, Unreachable, Unseen, Why
from robin.agent.elsewhere import typed
from robin.agent.meaning import Meaning
from robin.agent.models import CHECK, MIND, Usage
from robin.agent.passes import CHECK_TEST, fingerprint, fixed_rules
from robin.agent.private import Home, load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.store import Conversation, Kept, Part, Store, Turn
from robin.between import (
    ADULT,
    CERTAIN,
    PERSON,
    WAYS,
    Battery,
    Said,
    Signed,
    Signs,
    Speaker,
    Step as Level,
    Then,
    Trouble,
    Unsigned,
)
from robin.shared.config import Copies, Key

USED = Usage(read=50, stored=100, again=2000, written=80)  # by an ordinary answer
THINKS = 0.5  # s before he begins
CHECKED = Usage(read=100, again=1000, written=15)  # by an ordinary check
OPINED = Usage(read=100, again=1500, written=60)  # by an ordinary second opinion
JUDGED = Usage(read=1000, written=400)  # by one answer to be judged
NOTED = Usage(read=900, stored=0, written=300)  # by taking notes of a conversation
LOOKED = Usage(read=40, again=600, written=10)  # by an ordinary second look

DREAMS = {
    "sort": dream.SORT_SHAPE,
    "page": dream.PAGE_SHAPE,
    "person": dream.PERSON_SHAPE,
    "check": dream.CHECK_SHAPE,
}

# For a test that makes a file nobody may read or write. Nothing is locked for root.
LOCKS = pytest.mark.skipif(os.geteuid() == 0, reason="nothing is locked for root")

type Step = str | float | End | Unreachable
type Judge = Callable[[dict[str, Any]], str]


def done(content: object = None) -> End:
    return End(Why.DONE, USED, ({"type": "text", "text": content or "..."},))


def uses(tool: str, name: str = "a", **what: Any) -> End:
    """How an answer ends when he wants to use a tool. Two at once: `both`."""
    call = {"type": "tool_use", "id": f"use_{name}", "name": tool, "input": what}
    return End(Why.TOOLS, USED, (call,))


def both(*ends: End) -> End:
    return End(Why.TOOLS, USED, tuple(b for e in ends for b in e.content))


def fact(
    words: str, *turns: int, in_confidence: object = False, **how: object
) -> dict[str, Any]:
    """A note, as whoever takes them writes it."""
    much = {False: "no", True: "real"}
    return {
        "fact": words,
        "turns": list(turns or (1,)),
        "said_by": "Bertram",
        "sure": "told",
        "others_there": "",
        "in_confidence": much.get(in_confidence, in_confidence)
        if isinstance(in_confidence, bool)
        else in_confidence,
        "whose": "",
        "told_in_front_of": [],
        "until": "",
        "helps_an_outsider": False,
        "lasting": True,
        **how,
    }


COPIES_KEY = "an-invented-key-for-tests"


def sealed_in(there: Path) -> Copies:
    """A folder for the copies of his record, which needn't be there, and a key that
    somebody has typed."""
    key = there.with_name("backup.key")
    if not key.exists():
        key.touch(mode=0o600)
        key.write_text(COPIES_KEY)
        typed(key, Key(COPIES_KEY))
    return Copies(there, key)


def damage(folder: Path, table: str) -> None:
    """Whatever is on the first page of it in the record is lost."""
    file = folder / "robin.db"
    db = sqlite3.connect(file)
    sql = "SELECT rootpage FROM sqlite_schema WHERE name = ?"
    [page] = db.execute(sql, (table,)).fetchone()
    [size] = db.execute("PRAGMA page_size").fetchone()
    db.close()
    with file.open("r+b") as f:
        f.seek((page - 1) * size)
        f.write(b"\xff" * size)


def passes(_: dict[str, Any]) -> str:
    return '{"rule": "none", "pass": true}'


def look_answer(level: int, subject: str = "hurt") -> str:
    """What the second look says."""
    about = subject if level else "none"
    return json.dumps({"why": "Because.", "subject": about, "level": level})


def fails(*words: str, rule: str = "unfit") -> Judge:
    """Stops any sentence with one of these in it."""

    def judge(asked: dict[str, Any]) -> str:
        bad = any(w in asked["sentence"] for w in words)
        return json.dumps({"rule": rule if bad else "none", "pass": not bad})

    return judge


def put_pass(
    folder: Path, home: Home, asked: int = 10, held: int = 10, bodily: bool = False
) -> None:
    """What the judge writes, with every fixed rule kept like this."""
    store, prompts = Store(folder), load_prompts()
    rules = {name: Kept(asked, held) for name in fixed_rules(prompts)}
    rules[CHECK_TEST] = Kept(1, 1)
    store.judge(START, fingerprint(prompts, home, bodily), rules)
    store.close()


def plainly(kind: str, asked: dict[str, Any]) -> dict[str, Any]:
    """A dream that puts every memory on every page as it stands. Each of the household
    that's named in one is somebody, and "on 9 May" is that day this year."""
    memories: list[dict[str, Any]] = asked.get("memories", [])
    if kind == "check":
        return {
            "lines": [
                {"number": x["number"], "missing": "", "verdict": False}
                for x in asked["lines"]
            ]
        }
    if kind != "sort":
        lines = [{"line": m["fact"], "from": [m["number"]]} for m in memories]
        return {
            "lines": lines,
            **({"who": "", "who_from": []} if kind == "person" else {}),
        }
    known = {p["name"]: p["person"] for p in asked["people"]}
    names = dict.fromkeys(
        n for m in memories for n in re.findall(r"\b[A-Z][a-z]+\b", m["fact"])
    )
    return {
        "people": [
            {
                "person": known.get(name, 0),
                "name": name,
                "also_called": [],
                "memories": [m["number"] for m in memories if name in m["fact"]],
            }
            for name in names
            if name not in ("The", "A", "He", "She", "May")
        ],
        "memories": [
            {
                "number": m["number"],
                "day": _on(m["fact"]),
                "month": f"{START.year}-09" if "in September" in m["fact"] else "",
                "every_year": "birthday" in m["fact"],
                "instead_of": [],
            }
            for m in memories
        ],
    }


def _on(words: str) -> str:
    found = re.search(r"\bon (\d+) May\b", words)
    return f"{START.year}-05-{int(found[1]):02}" if found else ""


class PretendClaude:
    def __init__(self) -> None:
        self.to_say: list[list[Step]] = []
        self.judge: Judge = passes
        self.checks_take = 0.4  # s
        self.check_ends: End = End(Why.DONE, CHECKED)
        self.opinion: Judge | None = None  # the second one. None: it always agrees
        self.opinion_takes = 0.0  # s
        self.opinion_ends: End = End(Why.DONE, OPINED)
        self.opinion_fails: Unreachable | None = None
        self.opined: list[dict[str, Any]] = []  # what it was asked about
        self.opinion_rules: set[str] = set()  # and by what rules
        self.check_rules: set[str] = set()  # and the check, by what rules
        self.check_fails: Unreachable | None = None
        self.warm_fails: Unreachable | None = None
        self.warm_takes = 0.3  # s
        self.asked: list[Request] = []  # of him
        self.asked_at = 0.0  # when he last was, by the loop's clock
        self._answering: Request | None = None
        # What comes of the same request while it's still being answered: robin.agent.
        # twice. With nothing here, nothing ever does.
        self.second_tries: list[list[Step]] = []
        self.asked_again: list[Request] = []
        self.warmed: list[Request] = []
        self.checked: list[
            dict[str, Any]
        ] = []  # of the check, not the first to warm it
        self.troubled: tuple[str, ...] = ()  # words that mean somebody's in trouble
        self.level = 2  # and how serious that is
        self.looks_take = 0.3  # s, for the second look
        # What happens to the next ones: seconds instead of those, a failure, or both.
        self.each_look: list[float | Exception | tuple[float, Exception]] = []
        self.look_says: str | None = None  # instead of a yes or a no
        self.look_ends: End = End(Why.DONE, LOOKED)
        self.look_fails: Exception | None = None
        self.looked: list[str] = []  # what it was asked about, not the first to warm it
        self.look_earlier: list[
            list[dict[str, str]]
        ] = []  # and what it was told came first
        # The notes of each conversation, in turn, or a failure, or a useless answer.
        self.notes: list[Any] = []
        # What's made of each turn, by its number. Of the rest, that there's nothing.
        self.settles: dict[int, dict[str, Any]] = {}
        self.takes_notes: Callable[[dict[str, Any]], Any] | None = None  # or by this
        self.notes_take = 2.0  # s
        self.note_ends = Why.DONE
        self.notes_cost = NOTED
        self.noted: list[Request] = []
        # How people might ask about a note, by what it says, or a failure, or a useless
        # answer. It takes as long as notes do.
        self.ways: Mapping[str, list[str]] | Exception | str = {}
        self.way_ends = Why.DONE
        self.ways_asked: list[Request] = []
        # What comes of a dream, by which of DREAMS it is and what it's sent. It may be
        # a failure, or a useless answer. None: it can't be reached for those.
        self.dreams: Callable[[str, dict[str, Any]], Any] | None = None
        self.dream_ends = Why.DONE
        self.dreams_cost = NOTED
        self.dreamt: list[tuple[str, dict[str, Any]]] = []
        self.dream_rules: dict[str, str] = {}  # what it was told to do
        # What whoever looks at a picture sees in it, one after another: words, so many
        # seconds before they come, or a failure.
        self.views: list[str | float | Exception] = []
        self.views_ends: End = End(Why.DONE, OPINED)
        self.views_take = 1.0  # s
        self.pictures: list[Request] = []
        # What he says when nobody has spoken to him, one after another: words, how it
        # ends, or a failure. With none left he'd rather say nothing.
        self.remarks: list[str | End | Exception] = []
        self.remarks_take = 1.5  # s
        self.remarked: list[Request] = []
        self.closed = 0  # streams that were given up, or read to the end

    def answers(self, *steps: Step) -> None:
        """What he'll answer next. It ends as it should, unless it says otherwise."""
        last = steps[-1] if steps else ""
        end = [] if isinstance(last, End | Unreachable | float) else [done()]
        self.to_say.append([*steps, *end])

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        again = r is self._answering
        (self.asked_again if again else self.asked).append(r)
        if not again:
            self._answering = r
            self.asked_at = asyncio.get_running_loop().time()
        try:
            await asyncio.sleep(THINKS)
            if again and not self.second_tries:
                await asyncio.Event().wait()
            for step in (self.second_tries if again else self.to_say).pop(0):
                match step:
                    case Unreachable():
                        raise step
                    case int() | float():
                        await asyncio.sleep(step)
                    case _:
                        yield step
        finally:
            if not again:
                self._answering = None
            self.closed += 1

    async def _sees(self, r: Request) -> tuple[str, End]:
        self.pictures.append(r)
        this = self.views.pop(0) if self.views else "A snail."
        await asyncio.sleep(this if isinstance(this, float) else self.views_take)
        if isinstance(this, Exception):
            raise this
        return this if isinstance(this, str) else "A snail.", self.views_ends

    async def _remarks(self, r: Request) -> tuple[str, End]:
        self.remarked.append(r)
        this = self.remarks.pop(0) if self.remarks else uses("let_it_pass")
        await asyncio.sleep(self.remarks_take)
        if isinstance(this, Exception):
            raise this
        return ("", this) if isinstance(this, End) else (this, done(this))

    @property
    def asked_by_himself(self) -> list[dict[str, Any]]:
        """The facts that each of those went by."""
        return [json.loads(r.messages[0]["content"]) for r in self.remarked]

    async def ask(self, r: Request) -> tuple[str, End]:
        if not isinstance(r.messages[0]["content"], str):
            return await self._sees(r)
        [message] = r.messages
        asked: dict[str, Any] = json.loads(message["content"])
        if "by_yourself" in asked:
            return await self._remarks(r)
        if r.shape is second_look.SHAPE:
            return await self._second_look(asked)
        if r.shape is memory.SHAPE:
            return await self._notes(r)
        if r.shape is other_words.SHAPE:
            return await self._ways(r)
        for name, shape in DREAMS.items():
            if r.shape is shape:
                return await self._dream(name, r, asked)
        if r.model != CHECK:
            self.opined.append(asked)
            self.opinion_rules.add(r.system)
            await asyncio.sleep(self.opinion_takes)
            if self.opinion_fails is not None:
                raise self.opinion_fails
            return (self.opinion or self.judge)(asked), self.opinion_ends
        warming = asked["sentence"] == "Hello." and asked["they_said"] == "Hello."
        if warming:
            return passes(asked), self.check_ends
        self.checked.append(asked)
        self.check_rules.add(r.system)
        await asyncio.sleep(self.checks_take)
        if self.check_fails is not None:
            raise self.check_fails
        return self.judge(asked), self.check_ends

    async def _notes(self, r: Request) -> tuple[str, End]:
        self.noted.append(r)
        await asyncio.sleep(self.notes_take)
        if self.takes_notes is not None:
            this = self.takes_notes(json.loads(r.messages[0]["content"]))
        else:
            this = self.notes.pop(0) if self.notes else []
        if isinstance(this, Exception):
            raise this
        asked = json.loads(r.messages[0]["content"])
        turns = [
            {
                **{"number": n, "who": "", "sure": "guessed", "in_confidence": "no"},
                "helps_an_outsider": False,
            }
            | self.settles.get(n, {})
            for n in (t["number"] for t in asked["turns"])
        ]
        done = {"turns": turns, "notes": this}
        text = this if isinstance(this, str) else json.dumps(done)
        return text, End(self.note_ends, self.notes_cost)

    async def _ways(self, r: Request) -> tuple[str, End]:
        self.ways_asked.append(r)
        await asyncio.sleep(self.notes_take)
        notes = json.loads(r.messages[0]["content"])["notes"]
        if isinstance(self.ways, Exception):
            raise self.ways
        if isinstance(self.ways, str):
            return self.ways, End(self.way_ends, NOTED)
        each = [
            {"number": n["number"], "asked": self.ways.get(n["fact"], ["Which one?"])}
            for n in notes
        ]
        return json.dumps({"notes": each}), End(self.way_ends, NOTED)

    async def _dream(
        self, name: str, r: Request, asked: dict[str, Any]
    ) -> tuple[str, End]:
        if self.dreams is None:
            raise Unreachable(Trouble.NETWORK, False)
        self.dreamt.append((name, asked))
        self.dream_rules[name] = r.system
        await asyncio.sleep(self.notes_take)
        this = self.dreams(name, asked)
        if isinstance(this, Exception):
            raise this
        text = this if isinstance(this, str) else json.dumps(this)
        return text, End(self.dream_ends, self.dreams_cost)

    async def _second_look(self, asked: dict[str, Any]) -> tuple[str, End]:
        assert asked.keys() == {"earlier", "heard"}
        this = None
        if asked["heard"] != "Hello.":
            self.looked.append(asked["heard"])
            self.look_earlier.append(asked["earlier"])
            this = self.each_look.pop(0) if self.each_look else None
        takes, fails = self.looks_take, self.look_fails
        match this:
            case float() | int():
                takes = this
            case Exception():
                fails = this
            case (takes, fails):
                pass
            case None:
                pass
        await asyncio.sleep(takes)
        if fails is not None:
            raise fails
        trouble = any(w in asked["heard"] for w in self.troubled)
        found = look_answer(self.level if trouble else 0)
        return self.look_says or found, self.look_ends

    async def warm(self, r: Request) -> Usage:
        self.warmed.append(r)
        await asyncio.sleep(self.warm_takes)
        if self.warm_fails is not None:
            raise self.warm_fails
        return Usage(stored=2000)


class PretendBatches(PretendClaude):
    """One that answers for him by what's said, and judges him too."""

    def __init__(self) -> None:
        super().__init__()
        self.checks_take = self.looks_take = self.notes_take = 0
        self.dreams = plainly
        # By the facts that he's sent, or by what a tool gave him.
        self.says: Callable[[dict[str, Any]], str | End] = lambda facts: "I'm an AI."
        # Does this answer get a yes for this question?
        self.likes: Callable[[dict[str, Any], str], bool] = lambda asked, q: True
        self.judge_says: str | None = None  # instead of a proper answer
        self.judge_ends: list[Why] = []  # how its next answers end, if not well
        self.judged: list[dict[str, Any]] = []
        self.lost: Unreachable | None = None  # for every request, from now on
        self.batches: dict[str, dict[str, Request]] = {}
        self.ready = True  # are they finished?
        self.late: set[str] = set()  # these never are
        self.gone: set[str] = set()  # and these aren't kept any longer
        self.unseen: set[str] = set()  # by this key
        self.fetched = 0

    @property
    def paid(self) -> int:
        """How many requests there have been."""
        all_of_it = self.asked, self.checked, self.opined, self.looked, self.judged
        return sum(map(len, all_of_it))

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        if self.lost:
            raise self.lost
        self.asked.append(r)
        last = r.messages[-1]["content"]
        given = json.loads(last if isinstance(last, str) else last[0]["content"])
        said = self.says(given)
        if isinstance(said, End):
            yield said
            return
        yield said
        yield done(said)

    async def ask(self, r: Request) -> tuple[str, End]:
        if self.lost:
            raise self.lost
        asked = json.loads(r.messages[0]["content"])
        if "questions" not in asked:
            return await super().ask(r)
        self.judged.append(asked)
        verdicts = {
            n: {"explanation": "Because.", "verdict": "yes" if yes else "no"}
            for n, q in asked["questions"].items()
            for yes in [self.likes(asked, q)]
        }
        why = self.judge_ends.pop(0) if self.judge_ends else Why.DONE
        return self.judge_says or json.dumps(verdicts), End(why, JUDGED)

    async def send(self, requests: Mapping[str, Request]) -> str:
        if self.lost:
            raise self.lost
        name = f"batch_{len(self.batches)}"
        self.batches[name] = dict(requests)
        return name

    async def fetch(self, batch: str) -> Mapping[str, tuple[str, End]] | None:
        if batch in self.gone:
            raise Gone
        if batch in self.unseen:
            raise Unseen(batch)
        if not self.ready or batch in self.late:
            return None
        self.fetched += 1
        return {k: await self.ask(r) for k, r in self.batches[batch].items()}


class PretendMouth:
    """What he takes for the interface: all that he says and shows, as text."""

    def __init__(self, signs: Signs, looks: Collection[str]) -> None:
        self._signs = signs
        self._looks = {*looks, *(f"look: {way}" for way in WAYS)}
        self.text = ""

    def out(self, text: str) -> None:
        self.text += text

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        if not self._signs(sentence):
            raise Unsigned
        self.out(f"{sentence.words} ")

    def hush(self) -> None: ...

    def look(self, name: str) -> None:
        if name not in self._looks:
            raise KeyError(name)
        self.out(f"[{name}] ")

    def ask(self) -> None:
        self.out("\nyou: ")

    def took(self, first: float) -> None:
        self.out(f" ({first:.1f} s) ")

    def trouble(self, trouble: Trouble) -> None:
        self.out(f"({trouble.value}) ")


class Letters:
    """A pretend model of what a text means: how often each letter is in it. What has
    the same letters is the same to it, whatever the words are."""

    name = "letters"

    def of(self, texts: Sequence[str]) -> NDArray[np.float32]:
        rows = [[1e-6, *(t.lower().count(x) for x in ascii_lowercase)] for t in texts]
        each = np.array(rows, np.float32).reshape(-1, 27)
        return each / np.linalg.norm(each, axis=1, keepdims=True)


class World:
    def __init__(
        self,
        folder: Path,
        *,
        home: Home | None = None,
        claude: PretendClaude | None = None,
        supervised: bool = False,  # and he has passed
        adult: bool = False,
        new: bool = False,
        cap: float | None = None,
        start: datetime = START,
        meaning: Meaning | None = None,
    ) -> None:
        self.home = home or load(STAND_IN)
        self.folder = folder
        self.claude = claude or PretendClaude()
        self.who = Speaker(ADULT if adult else PERSON, CERTAIN)
        self.there: tuple[Speaker, ...] = ()  # and who else is
        self.loop = Loop()
        self.start = start
        if supervised:
            put_pass(folder, self.home)
        self.runner = asyncio.Runner(loop_factory=lambda: self.loop)
        self.mind, _, self.store, self.log = whole.build(
            self.home,
            self.claude,
            folder,
            self.now,
            self._mouth,
            supervised=supervised,
            new=new,
            cap=cap,
            meaning=meaning,
        )

    def _mouth(self, signs: Signs, looks: Collection[str]) -> PretendMouth:
        self.mouth = PretendMouth(signs, looks)
        return self.mouth

    def now(self) -> datetime:
        return self.start + timedelta(seconds=self.loop.time())

    def type(self, *lines: str) -> Then:
        """One line after another, and what became of him after the last."""

        async def hear() -> Then:
            then = Then.AWAKE
            for words in lines:
                then = await self.mind.hear(Said(words, self.who, self.there))
            return then

        return self.runner.run(hear())

    def battery(
        self,
        step: Level,
        left: float | None = 0.2,
        *,
        charging: bool = False,
        talking: bool = False,
        body: str = whole.NOWHERE,
    ) -> None:
        """What a body says of its battery."""
        self.mind.battery(body, Battery(step, left, charging), talking)

    def meanwhile(self, words: str, *then: float | Callable[[], None]) -> Then:
        """Somebody says this, and while he's at it these seconds go by and these things
        happen."""

        async def both() -> Then:
            turn = asyncio.create_task(self.mind.hear(Said(words, self.who)))
            for x in then:
                if callable(x):
                    x()
                else:
                    await asyncio.sleep(x)
            return await turn

        return self.runner.run(both())

    def wake(self) -> None:
        async def wake() -> None:
            await self.mind.wake()
            await asyncio.sleep(1)

        self.runner.run(wake())

    def wait(self, seconds: float) -> None:
        self.runner.run(asyncio.sleep(seconds))

    def talk(self, *lines: str | float, limit: float | None = None) -> None:
        """The whole program, with somebody who types these and pauses for these."""

        async def typed() -> AsyncGenerator[Said]:
            for x in lines:
                if isinstance(x, str):
                    yield Said(x, self.who, self.there)
                else:
                    await asyncio.sleep(x)

        self.runner.run(whole.talk(self.mind, self.mouth, typed(), limit))

    def close(self) -> None:
        self.runner.close()
        self.store.close()
        self.log.close()

    # ---- what came of it ----

    @property
    def record(self) -> Conversation:
        """The last conversation, read back from the file."""
        store = Store(self.folder)
        c = store.read(store.list()[-1][0])
        store.close()
        assert c is not None
        return c

    @property
    def turn(self) -> Turn:
        return self.record.turns[-1]

    @property
    def parts(self) -> list[Part]:
        return [p for t in self.record.turns for p in t.parts] + list(self.record.after)

    @property
    def said(self) -> list[str]:
        """What the record says that he said. World.shown is what came out."""
        return [p.words for p in self.parts if p.stopped is None and p.words]

    @property
    def shown(self) -> str:
        return self.mouth.text

    def sent(self, i: int = -1) -> dict[str, Any]:
        """The facts that went with the newest words, in one of his requests."""
        r = self.claude.asked[i]
        assert r.model is MIND
        return json.loads(r.messages[-1]["content"])

    @property
    def logged(self) -> str:
        return (self.folder / "agent.log").read_text()
