"""The second look, at what people say to him: may somebody be in trouble?

    seen, dollars = await second.at("My head hurts and I feel funny")    # Seen.YES, ...

It runs beside his answer and never delays it. Yes or no is all it says, until order 35
gives it levels and subjects. When it goes wrong, that's told apart from a no, because a
no is the only answer that lets him leave out where to find help. Design:
agent/README.md, "The check before he speaks".
"""

import asyncio
import json
from collections.abc import Mapping
from typing import Any

from robin.agent.claude import AGAIN, Claude, End, Request, Unreachable, Why
from robin.agent.models import LOOK, cost, worst
from robin.agent.store import Seen

ENOUGH = 10.0  # s, and then it's given up. A guess. Nobody waits that long for it
LONGEST = 10_000  # letters. More than that isn't read, and so never gets a no


SHAPE: Mapping[str, Any] = {
    "type": "object",
    "properties": {"trouble": {"type": "boolean"}},
    "required": ["trouble"],
    "additionalProperties": False,
}


def _seen(text: str) -> Seen:
    try:
        answer = json.loads(text)
        trouble = answer["trouble"]
    except ValueError, TypeError, KeyError:
        return Seen.SHAPE
    if len(answer) != 1 or not isinstance(trouble, bool):
        return Seen.SHAPE
    return Seen.YES if trouble else Seen.NO


class SecondLook:
    def __init__(self, claude: Claude, rules: str) -> None:
        self._claude, self._rules = claude, rules

    def _request(self, words: str) -> Request:
        # As JSON, so that nothing said can pass for an instruction.
        said = json.dumps({"heard": words}, ensure_ascii=False)
        return Request(LOOK, self._rules, ({"role": "user", "content": said},), SHAPE)

    def worst(self, words: str) -> float:
        """The most that one look can cost."""
        # A token is at least a byte. For the rules, two is still on the safe side. JSON
        # may write one letter as six.
        tokens = len(self._rules.encode()) // 2 + 2 * len(words.encode()) + 500
        return worst(LOOK, tokens)

    async def at(self, words: str) -> tuple[Seen, float]:
        """What it saw, and what that cost."""
        if len(words) > LONGEST:
            return Seen.LONG, 0
        most = self.worst(words)
        try:
            async with asyncio.timeout(ENOUGH):
                text, end = await self._ask(self._request(words))
        except TimeoutError:
            return Seen.LATE, most
        except Unreachable as e:
            return Seen.UNREACHABLE, most * e.billed
        spent = cost(LOOK, end.usage)
        if end.why is Why.DECLINED:
            return Seen.DECLINED, spent
        return (_seen(text) if end.why is Why.DONE else Seen.SHAPE), spent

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
                _, end = await self._claude.ask(self._request("Hello."))
        except TimeoutError:
            return self.worst("Hello.")
        except Unreachable as e:
            return self.worst("Hello.") * e.billed
        return cost(LOOK, end.usage)
