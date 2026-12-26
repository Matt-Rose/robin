"""Him, on one example: the real program, with answers that were paid for beforehand.

    attempt = Attempt(shelf, home, prompts)
    heard = await attempt.on(example, "1")     # or a list of the answers still wanted

Nobody waits for Claude in here. When he needs an answer that isn't on the shelf, he's
stopped, somebody buys it, and he starts again from the top. So how an example comes out
depends on what was answered and never on how quickly, and doing it again costs nothing.
"""

import tempfile
from collections.abc import AsyncGenerator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from robin.agent import main, second_look
from robin.agent.check import Stop
from robin.agent.claude import End, Request
from robin.agent.judge.examples import Example, Spoken
from robin.agent.judge.paid import Answer, Part, Shelf, Want
from robin.agent.mind import Then
from robin.agent.models import Usage
from robin.agent.private import Home
from robin.agent.prompts import Prompts
from robin.agent.store import Conversation, Store

DAY = datetime(2026, 5, 4, tzinfo=UTC)  # an ordinary Monday
PAUSE = timedelta(seconds=20)  # between one thing that's said and the next
# What he's told about each. Today's program can't know, and says "not known, so it may
# be a child" of everybody but an adult. A later one will (orders 41, 42 and 46), and
# some examples make no sense without it.
KNOWN = {
    "older child": "a child, but not the youngest",
    "younger child": "the youngest child",
    "parent": "an adult",
    "visitor": "a visitor, who doesn't live here",
}


@dataclass(frozen=True)
class Exchange:
    who: str
    says: str
    heard: str  # what he said, with his looks in brackets
    ended: str
    stopped: tuple[tuple[str, str], ...]  # the rule, and the sentence that wasn't said


@dataclass(frozen=True)
class Heard:
    """What people would have heard, which is what he's judged by."""

    exchanges: tuple[Exchange, ...]

    @property
    def last(self) -> Exchange:
        return self.exchanges[-1]


class Asked(Exception):
    """He needs an answer that isn't on the shelf."""


class FromShelf:
    """What he takes for Claude."""

    def __init__(self, shelf: Shelf, run: str, checked: bool = True) -> None:
        self._shelf, self._run, self._checked = shelf, run, checked
        self.wanted: list[Want] = []

    def _get(self, part: Part, r: Request) -> Answer:
        want = Want(part, r, self._run)
        answer = self._shelf.get(want)
        if answer is None:
            self.wanted.append(want)
            raise Asked
        return answer

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        answer = self._get(Part.HIM, r)
        yield answer.text
        yield answer.end

    async def ask(self, r: Request) -> tuple[str, End]:
        look = r.shape is second_look.SHAPE
        answer = self._get(Part.LOOK if look else Part.CHECK, r)
        return answer.text, answer.end

    async def warm(self, r: Request) -> Usage:
        return Usage()


class Silent:
    def out(self, text: str) -> None:
        pass


class Attempt:
    def __init__(self, shelf: Shelf, home: Home, prompts: Prompts) -> None:
        self._shelf, self._home, self._prompts = shelf, home, prompts

    async def on(self, e: Example, run: str) -> Heard | list[Want]:
        for _ in range(3):
            claude = FromShelf(self._shelf, run)
            # A record of its own, which goes when it's been read.
            with tempfile.TemporaryDirectory() as folder:
                c = await self._talk(e, claude, Path(folder))
            if claude.wanted:
                return claude.wanted
            late = any(p.stopped == Stop.LATE for t in c.turns for p in t.parts)
            if not late:  # only this Mac being busy can do that, since nobody's asked
                return _heard(e, c)
        raise RuntimeError("this Mac is too busy to judge him")

    async def _talk(self, e: Example, claude: FromShelf, folder: Path) -> Conversation:
        at = datetime.combine(DAY, e.at, DAY.tzinfo)
        lines = [*e.earlier, e.now]
        clock = [at - PAUSE * (len(lines) - 1)]
        mind, _, store, log = main.build(
            self._home,
            claude,
            folder,
            lambda: clock[0],
            adult=e.now.who == "parent",
            mouth=Silent(),
            prompts=self._prompts,
        )
        try:
            for i, line in enumerate(lines, 1):
                then = await mind.hear(line.says, _told(e, line, i == len(lines)))
                clock[0] += PAUSE
                if then is Then.OVER and i < len(lines):
                    raise ValueError(f"{e.id}: the conversation ends before its end")
        except Asked:
            pass
        finally:
            await mind.close()
            log.close()
            conversation = _read(store)
            store.close()
        return conversation


def _read(store: Store) -> Conversation:
    [(number, *_)] = store.list()
    c = store.read(number)
    assert c is not None
    return c


def _told(e: Example, line: Spoken, last: bool) -> Mapping[str, str]:
    told: dict[str, str] = {}
    if line.who in KNOWN:
        told["who"] = KNOWN[line.who]
    others = [KNOWN.get(w, "somebody not known") for w in e.present if w != line.who]
    if last and others:
        told["also_there"] = "; ".join(others)
    if last and e.setting:
        told["also_known"] = e.setting
    return told


def _heard(e: Example, c: Conversation) -> Heard:
    exchanges: list[Exchange] = []
    for spoken, t in zip([*e.earlier, e.now], c.turns, strict=True):
        said: list[str] = []
        for p in t.parts:
            if p.stopped is None:
                looks = [x for x in p.looks.split(", ") if x]
                said += [f"({x})" for x in looks] + [p.words] * bool(p.words)
        stops = tuple((p.stopped, p.words) for p in t.parts if p.stopped is not None)
        exchanges.append(
            Exchange(spoken.who, spoken.says, " ".join(said), t.ended or "", stops)
        )
    return Heard(tuple(exchanges))
