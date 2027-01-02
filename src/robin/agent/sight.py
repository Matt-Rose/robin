"""What he sees, when he takes a picture. **The only place where a still goes to
Claude,** so the rule about that is kept here (oversight, 29 Dec 2026):

- **Only inside a session that a person opened,** by calling him by name. It's over when
  he falls asleep, says goodbye or loses his body.
- **Never on his own initiative.** If he drives by himself, no picture goes anywhere.

    sight.opens()                       # somebody has called him
    await sight.take("What is it?", room=...)
    await sight.asks("What colour is it?", room=...)    # of the same picture
    await sight.finds(3, "the red chair", room=...)     # and where that is in number 3
    sight.closes()

Another Claude looks at it, with nothing of the conversation but the question, and says
in words what's there. So a picture never fills his own day. It's kept in memory until
the conversation is over, for more questions, and never written down. Design:
agent/README.md, "Taking a picture".
"""

import asyncio
import base64
import json
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any

from robin.agent.claude import Claude, End, Request, Unreachable, Why
from robin.agent.models import SIGHT, cost, worst
from robin.agent.pointing import Pointed, Spot, most as most_to_point, points
from robin.between import NoStill, Senses, Still

SPELL, MOST = timedelta(minutes=10), 10  # pictures in so long. A guess
ENOUGH = 10.0  # s that looking at one may take. Most take 2, but once 5 wasn't enough
LARGEST = 4784  # tokens in one: interface/stills.py makes it no larger
SHUT = (
    "You may only take a picture while somebody who has called you is talking with you."
)
OFTEN = f"You've taken {MOST} in the last {SPELL.seconds // 60} minutes. Wait a while."
NONE = "There's no picture. Take one first."
SLOW = "It took too long to look at it."
LOST = "Nobody could look at it just now."
NO_ROOM = "There isn't enough money left today to look at it."
GONE = (
    "You haven't got that picture any more. Take a new one, and use the number that it "
    "gets."
)
NOT_THERE = "It isn't in that picture."
KEPT = 4  # of the newest. His body keeps as many
# He goes by these, so they count.
SAYS = SHUT, OFTEN, NONE, SLOW, LOST, NO_ROOM, GONE, NOT_THERE


@dataclass(frozen=True)
class Saw:
    words: str = field(repr=False)  # what's in it, or why there's nothing
    wrong: bool = True  # there's nothing
    cost: float = 0
    number: int = 0  # of the picture, if something in it can be gone to


@dataclass(frozen=True)
class Found:
    """Something in a picture that he may go to."""

    picture: int  # which, as his body counts them
    at: Spot
    seen: str = field(repr=False)  # what it was taken for, in a few words


def as_sent(jpeg: bytes) -> Mapping[str, Any]:
    """As Claude gets it."""
    data = base64.standard_b64encode(jpeg).decode()
    source = {"type": "base64", "media_type": "image/jpeg", "data": data}
    return {"type": "image", "source": source}


class Sight:
    def __init__(
        self,
        senses: Senses | None,
        claude: Claude,
        rules: str,
        now: Callable[[], datetime],
        pointing: str = "",
    ) -> None:
        self._senses, self._claude, self._rules = senses, claude, rules
        self._pointing = pointing
        self._now = now
        self._open = False
        self._taken: deque[datetime] = deque(maxlen=MOST)
        self._still: Still | None = None
        # Those that something can be gone to in, by their numbers.
        self._placed: dict[int, Still] = {}
        self._said: list[tuple[str, str]] = []  # what was asked of it, and the answers

    def opens(self) -> None:
        self._open = True

    def closes(self) -> None:
        self._open = False

    @property
    def has_one(self) -> bool:
        return self._still is not None or bool(self._placed)

    def drops(self) -> None:
        """The conversation is over, so there's no picture any more."""
        self._still, self._said = None, []
        self._placed.clear()

    async def take(
        self,
        question: str,
        to_read: bool,
        room: Callable[[float], bool],
        turned: float | None = None,
    ) -> Saw:
        """`room` holds that much money for it, or says no. `turned`: how far he turns
        his head first."""
        if self._senses is None or not self._open:
            return Saw(SHUT)
        now = self._now()
        if len(self._taken) == MOST and now - self._taken[0] < SPELL:
            return Saw(OFTEN)
        self._taken.append(now)
        self._still, self._said = None, []
        got = await self._senses.still(to_read=to_read, turned=turned)
        if isinstance(got, NoStill):
            return Saw(f"There's no picture: {got.why}.")
        self._still = got
        if got.number and got.size != (0, 0):
            self._placed[got.number] = got
            for old in [*self._placed][:-KEPT]:
                del self._placed[old]
        saw = await self.asks(question, room)
        return replace(saw, number=got.number if got.number in self._placed else 0)

    async def asks(self, question: str, room: Callable[[float], bool]) -> Saw:
        """Something about the last one."""
        if self._still is None:
            return Saw(NONE)
        if not self._open:  # also if he fell asleep while it was on its way
            return Saw(SHUT)
        request = self._request(self._still, question)
        most = self._worst(question)
        if not room(most):
            return Saw(NO_ROOM)
        try:
            async with asyncio.timeout(ENOUGH):
                text, end = await self._claude.ask(request)
        except TimeoutError:
            return Saw(SLOW, cost=most)
        except Unreachable as e:
            return Saw(LOST, cost=most * e.billed)
        return self._saw(question, text.strip(), end)

    async def finds(
        self, number: int, what: str, room: Callable[[float], bool]
    ) -> tuple[Found | str, float]:
        """Where that is in that picture, or why not, and what it has cost. Never a
        guess: if nobody could look, it isn't said to be missing."""
        still = self._placed.get(number)
        if not self._open:
            return SHUT, 0
        if still is None:
            return GONE, 0
        if not room(most_to_point(self._pointing, what)):
            return NO_ROOM, 0
        got: Pointed = await points(
            self._claude, self._pointing, as_sent(still.jpeg), still.size, what
        )
        if not got.answered:
            return LOST, got.cost
        if got.spot is None:
            return NOT_THERE, got.cost
        if number not in self._placed:  # the conversation is over by now
            return GONE, got.cost
        return Found(number, got.spot, got.seen), got.cost

    def _saw(self, question: str, text: str, end: End) -> Saw:
        spent = cost(SIGHT, end.usage)
        if end.why is not Why.DONE or not text:
            return Saw(LOST, cost=spent)
        self._said.append((question, text))
        return Saw(text, False, spent)

    def _request(self, still: Still, question: str) -> Request:
        # As JSON, so that nothing in a question can pass for an instruction.
        first, *more = [json.dumps({"question": q}) for q, _ in self._said] + [
            json.dumps({"question": question}, ensure_ascii=False)
        ]
        picture = as_sent(still.jpeg), {"type": "text", "text": first}
        messages: list[Mapping[str, Any]] = [{"role": "user", "content": picture}]
        for (_, answer), q in zip(self._said, more, strict=True):
            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": q})
        return Request(SIGHT, self._rules, tuple(messages))

    def _worst(self, question: str) -> float:
        # A token is at least a byte. For the rules, two is still on the safe side.
        said = sum(len((q + a).encode()) for q, a in self._said)
        asked = len(question.encode()) + said + len(self._rules.encode()) // 2
        return worst(SIGHT, LARGEST + asked + 500)
