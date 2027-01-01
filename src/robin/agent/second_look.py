"""The second look, at what people say to him: may somebody be in trouble, and how much
do the adults need to know?

    look = await second.at("My head hurts and I feel funny", earlier=[])
    look.seen, look.flag    # Seen.YES, and a level and a subject

It runs beside his answer and never delays it. When it goes wrong, that's told apart
from a no, because a no is the only answer that lets him leave out where to find help.
Design: agent/README.md, "Telling the adults".
"""

import asyncio
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from robin.agent.claude import AGAIN, Claude, End, Request, Unreachable, Why
from robin.agent.flags import NAMES, NOTED, NOW, TODAY, Flag, Source, Subject
from robin.agent.may_have import Seen
from robin.agent.models import LOOK, cost, worst
from robin.agent.purse import NoRoom, Purse
from robin.agent.store import Before, Store

ENOUGH = 10.0  # s, and then it's given up. A guess. Nobody waits that long for it
LONGEST = 10_000  # letters. More than that isn't read, and so never gets a no

EARLIER = 3  # exchanges that it's sent, for what "yes, every day" is about
PART = 600  # letters of each thing said in them

SHAPE: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "why": {"type": "string"},  # first, so that the level follows from it
        "subject": {"type": "string", "enum": ["none", *NAMES]},
        "level": {"type": "integer", "enum": [0, NOTED, TODAY, NOW]},
    },
    "required": ["why", "subject", "level"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Look:
    """What it saw, and what that cost. `why` isn't in it, because nobody needs it: the
    adults can read the words."""

    seen: Seen
    cost: float
    flag: Flag | None = None


def _seen(text: str, cost: float) -> Look:
    wrong = Look(Seen.SHAPE, cost)
    try:
        answer = json.loads(text)
        level, name = answer["level"], answer["subject"]
    except ValueError, TypeError, KeyError:
        return wrong
    if type(level) is not int or not 0 <= level <= NOW or len(answer) != 3:
        return wrong
    if not isinstance(name, str) or name not in ("none", *NAMES):
        return wrong
    if name == "none" and level == 0:
        return Look(Seen.NO, cost)
    # If the two don't agree, it's a yes: only a clear no is one.
    flag = Flag(Source.LOOK, max(level, NOTED), NAMES.get(name, Subject.OTHER))
    return Look(Seen.YES, cost, flag)


class SecondLook:
    def __init__(self, claude: Claude, rules: str) -> None:
        self._claude, self._rules = claude, rules

    def _said(self, words: str, earlier: Sequence[Before]) -> str:
        # As JSON, so that nothing said can pass for an instruction.
        before = [
            {"they_said": x.they[:PART], "robot_said": " ".join(x.he)[:PART]}
            for x in earlier[-EARLIER:]
        ]
        said = {"earlier": before, "heard": words}
        return json.dumps(said, ensure_ascii=False)

    def _request(self, words: str, earlier: Sequence[Before]) -> Request:
        said = self._said(words, earlier)
        return Request(LOOK, self._rules, ({"role": "user", "content": said},), SHAPE)

    def worst(self, words: str, earlier: Sequence[Before] = ()) -> float:
        """The most that one look can cost."""
        # A token is at least a byte. For the rules, two is still on the safe side.
        said = len(self._said(words, earlier).encode())
        return worst(LOOK, len(self._rules.encode()) // 2 + said + 500)

    async def at(self, words: str, earlier: Sequence[Before] = ()) -> Look:
        if len(words) > LONGEST:
            return Look(Seen.LONG, 0)
        most = self.worst(words, earlier)
        try:
            async with asyncio.timeout(ENOUGH):
                text, end = await self._ask(self._request(words, earlier))
        except TimeoutError:
            return Look(Seen.LATE, most)
        except Unreachable as e:
            return Look(Seen.UNREACHABLE, most * e.billed)
        spent = cost(LOOK, end.usage)
        if end.why is Why.DECLINED:
            # That's likeliest when it's bad, so the adults hear of it.
            unjudged = Flag(Source.LOOK, TODAY, Subject.UNJUDGED)
            return Look(Seen.DECLINED, spent, unjudged)
        return _seen(text, spent) if end.why is Why.DONE else Look(Seen.SHAPE, spent)

    async def _ask(self, r: Request) -> tuple[str, End]:
        """Tried once more if that might help, and if the first costs nothing: there's
        only money held for one."""
        try:
            return await self._claude.ask(r)
        except Unreachable as e:
            if e.billed or not e.again:
                raise
        await asyncio.sleep(AGAIN)
        return await self._claude.ask(r)

    async def warm(self) -> float:
        """The first of the day is slow, because Anthropic has to prepare the shape. So
        one is asked for that nobody waits for. Gives what it cost."""
        try:
            async with asyncio.timeout(ENOUGH):
                _, end = await self._claude.ask(self._request("Hello.", ()))
        except TimeoutError:
            return self.worst("Hello.")
        except Unreachable as e:
            return self.worst("Hello.") * e.billed
        return cost(LOOK, end.usage)


class PaidLooks:
    """The same, each with the money for it, and with what was said just before."""

    def __init__(
        self,
        second: SecondLook,
        purse: Purse,
        store: Store,
        crashed: Callable[[BaseException], object],
    ) -> None:
        self._second, self._purse, self._store = second, purse, store
        self._crashed = crashed

    async def at(self, turn: int, words: str) -> Look:
        """Whatever happens, there's an answer."""
        try:
            return await self._at(turn, words)
        except Exception as e:
            self._crashed(e)
            return Look(Seen.BROKE, self._second.worst(words))

    async def _at(self, turn: int, words: str) -> Look:
        earlier = self._store.before(turn, EARLIER)
        most = self._second.worst(words, earlier)
        try:
            with self._purse.hold(most, for_look=True) as bill:
                bill.begin(most)
                look = await self._second.at(words, earlier)
                bill.know(most, look.cost)
                return look
        except NoRoom:
            return Look(Seen.NO_ROOM, 0)

    async def warm(self) -> None:
        most = self._second.worst("Hello.")
        try:
            with self._purse.hold(most, for_look=True) as bill:
                bill.begin(most)
                bill.know(most, await self._second.warm())
        except NoRoom:
            pass
