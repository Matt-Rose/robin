"""A pretend mind, and pretend phones, to try the interface (robin.interface) with. What
crosses is in robin.between, and crossing.py holds this to it as it does the real one.

    mind = PretendMind()
    say = Say(mind.signs, LOOKS, screen)
    say.say(mind.sign("It's a snail."))
    mind.post.news(START, "a name", "Something about money.", ALOUD)
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

from clockwork import START, Loop

from robin.between import Called, Message, Post, Signed
from robin.interface.pushover import Sent, sending
from robin.shared.log import Log

LOOKS = "curious", "pleased"
# As the stand-in's people are called. A test of the two together keeps them the same.
NAMES = (
    Called("Marigold", "ˈmærɪɡəʊld", ("Mary Gold", "Harry Gold")),
    Called("Bertram", "ˈbɜːtrəm", ("Bert Ram", "Burton")),
    Called("Tuppence", "ˈtʌpəns", ("tuppennies", "two pence")),
)


@dataclass
class _Waits:
    message: Message
    due: float = 0
    problem: str | None = None  # None: it hasn't been tried, or it's being sent
    gone: bool = False


class PretendPost:
    """What waits to be sent, in no file. It outlives whoever sends it."""

    def __init__(self) -> None:
        self._all: dict[str, _Waits] = {}

    def _one(self, number: int) -> _Waits:
        return next(x for x in self._all.values() if x.message.number == number)

    @property
    def _left(self) -> list[_Waits]:
        return [x for x in self._all.values() if not x.gone]

    def news(self, now: datetime, name: str, words: str, priority: int) -> None:
        m = Message(len(self._all) + 1, now, words, priority, 0)
        self._all.setdefault(name, _Waits(m))

    def take(self, now: datetime, lease: float) -> Message | None:
        due = [x for x in self._left if x.due <= now.timestamp()]
        if not due:
            return None
        x = max(due, key=lambda x: x.message.priority)  # the first of the most serious
        m = x.message
        x.message = Message(m.number, m.at, m.words, m.priority, m.tries + 1)
        x.due, x.problem = now.timestamp() + lease, None
        return x.message

    def sent(self, message: int, now: datetime) -> None:
        self._one(message).gone = True

    def unsent(self, message: int, now: datetime, wait: float, why: StrEnum) -> None:
        x = self._one(message)
        x.due, x.problem = now.timestamp() + wait, why

    def hurry(self) -> None:
        for x in self._left:
            if x.problem is not None:
                x.due = 0

    def busy(self, now: datetime) -> bool:
        return any(x.due <= now.timestamp() or x.problem is None for x in self._left)

    def waiting(self, everything: bool = False) -> Sequence[str]:
        return [
            f"{x.message.words} ({x.problem or 'not tried yet'})" for x in self._left
        ]


class Screen:
    """Everything that reaches the terminal."""

    def __init__(self) -> None:
        self.text = ""

    def out(self, text: str) -> None:
        self.text += text


class PretendMind:
    def __init__(self) -> None:
        self.post = PretendPost()
        self._signed: list[Signed] = []

    def sign(self, words: str) -> Signed:
        s = Signed(words, str(len(self._signed)).encode())
        self._signed.append(s)
        return s

    def signs(self, sentence: Signed) -> bool:
        return sentence in self._signed


class PretendPhones:
    """What he takes for Pushover."""

    def __init__(self, *hows: Sent) -> None:
        self.hows = list(hows)  # how it goes, for the next ones. After that it's sent
        self.takes = 0.2  # s
        self.got: list[Message] = []  # that arrived
        self.tried: list[float] = []  # when, by the loop's clock

    async def send(self, m: Message) -> Sent:
        self.tried.append(asyncio.get_running_loop().time())
        await asyncio.sleep(self.takes)
        how = self.hows.pop(0) if self.hows else Sent.SENT
        if how is Sent.SENT:
            self.got.append(m)
        return how

    async def close(self) -> None:
        pass


class Sender:
    """Whoever sends what's waiting, with a log, and a clock that goes with the loop's.
    What waits outlives it."""

    def __init__(self, post: Post, folder: Path) -> None:
        self.post, self.folder = post, folder
        self.loop = Loop()
        self.runner = asyncio.Runner(loop_factory=lambda: self.loop)
        self.log = Log(folder / "agent.log", self.now)

    def close(self) -> None:
        self.log.close()
        self.runner.close()

    def now(self) -> datetime:
        return START + timedelta(seconds=self.loop.time())

    def run(self, phones: PretendPhones, seconds: float = 0) -> None:
        """He's awake for that long."""

        async def go() -> None:
            async with sending(self.post, phones, self.now, self.log):
                await asyncio.sleep(seconds)

        self.runner.run(go())

    @property
    def waiting(self) -> list[str]:
        return list(self.post.waiting(everything=True))
