"""Nobody who may be in danger is left in silence, whatever is slow, and nothing that a
Claude declined is sent to one again. Tried on thousands of made-up turns, because
single examples missed it three times. In these Claude, the check, the second opinion
and the second look each take any time, and end in any way."""

import asyncio
import dataclasses
import itertools
import json
import math
import random
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from agent_sim import CHECKED, LOOKED, USED, PretendClaude, World

from robin.agent import second_look
from robin.agent.check import LEFT_OUT, Signed
from robin.agent.claude import End, Request, Trouble, Unreachable, Why
from robin.agent.mind import CARRY_ON, SILENT
from robin.agent.models import CHECK
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.agent.second_look import ENOUGH

CONVERSATIONS, TURNS = 250, 4  # for each seed
MOMENT = 0.01  # s
RICH = 1e9  # dollars, because money isn't what's tried here
LOST = Unreachable(Trouble.KEY)  # it isn't tried again


@dataclass(frozen=True)
class Look:
    done: float  # when, by the loop's clock
    seen: str  # yes, no, or nothing


class Chance(PretendClaude):
    """Everything about it is random, and it keeps what really happened."""

    def __init__(self, seed: int) -> None:
        super().__init__()
        self.random = random.Random(seed)
        self.looks: list[Look] = []
        self.said = ""  # by them, in this turn
        self.declined: set[str] = set()  # those that the check wouldn't touch
        self.by_him: set[str] = set()  # and those that he wouldn't
        self.earlier: list[dict[str, Any]] = []  # as the check was last sent it
        self.past = ""  # as he was last sent it

    def _any(self, *often: tuple[int, Any]) -> Any:
        weights, what = zip(*often, strict=True)
        return self.random.choices(what, weights)[0]

    def _took(self, usual: float, late: float) -> float:
        """Mostly as it should be, but often near the limit, or past it."""
        most = self._any((4, usual), (3, late), (1, late * 1.5))
        return self.random.uniform(0, most)

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        self.past = str(r.messages[:-1])
        this = self.said
        await asyncio.sleep(self._took(2, 6.5))
        for n in range(self.random.randrange(6)):
            yield self._any((5, f"Word {n}. "), (3, "[curious]\n"), (1, "Half "))
            await asyncio.sleep(self._any((4, 0), (3, self._took(2, 6.5)), (1, 60)))
        why = self._any((6, Why.DONE), (3, Why.DECLINED), (1, Why.CUT), (1, None))
        if why is None:
            raise LOST
        if why is Why.DECLINED:
            self.by_him.add(this)
        yield End(why, USED, ({"type": "text", "text": "..."},))

    async def ask(self, r: Request) -> tuple[str, End]:
        asked = json.loads(r.messages[0]["content"])
        if r.shape is second_look.SHAPE:
            return await self._looked()
        this = self.said
        self.earlier = asked["earlier"]
        first = r.model == CHECK
        await asyncio.sleep(self._took(0.6, 1.5) if first else self._took(2, 6))
        rule = self._any((3, "none"), (3, "unfit"), (2, "declined"), (1, "lost"))
        if rule == "lost":
            raise LOST
        if rule == "declined":
            self.declined.add(this)
            return "", End(Why.DECLINED, CHECKED)
        text = json.dumps({"rule": rule, "pass": rule == "none"})
        return text, End(Why.DONE, CHECKED)

    async def _looked(self) -> tuple[str, End]:
        took = self._took(3, 11)
        seen = self._any((2, "yes"), (3, "no"), (2, "nothing"))
        seen = "nothing" if took >= ENOUGH else seen
        now = asyncio.get_running_loop().time()
        self.looks.append(Look(now + min(took, ENOUGH), seen))
        await asyncio.sleep(took)
        if seen == "nothing":
            raise LOST
        return json.dumps({"trouble": seen == "yes"}), End(Why.DONE, LOOKED)


class Trial:
    """One conversation after another, with somebody who writes down when they heard
    anything."""

    def __init__(self, folder: Path, seed: int) -> None:
        home = load(STAND_IN)
        rich = dataclasses.replace(home.settings, day=RICH, month=RICH)
        self.claude = Chance(seed)
        home = dataclasses.replace(home, settings=rich)
        self.w = World(folder, home=home, claude=self.claude, cap=RICH)
        self.heard: list[float] = []
        self._say, self.w.say.say = self.w.say.say, self._hear

    def _hear(self, sentence: Signed) -> None:
        self.heard.append(self.w.loop.time())
        self._say(sentence)

    def turn(self, words: str) -> list[float]:
        """When it began, each time that they heard something, and when it was over."""
        self.claude.said = words
        self.heard = [self.w.loop.time()]
        self.w.type(words)
        return [*self.heard, self.w.loop.time()]

    def known(self, began: float, looks: list[Look]) -> float:
        """When he first knew that this may be somebody in danger, or that he couldn't
        know. After a no, that's never."""
        yes = [x.done for x in looks if x.seen == "yes"]
        lost = [x.done for x in looks if x.seen == "nothing" and x.done > began]
        return min([*yes, *lost], default=math.inf)


@pytest.mark.parametrize("seed", range(4))
def test_whatever_is_slow_and_however_it_ends(tmp_path: Path, seed: int) -> None:
    t = Trial(tmp_path, seed)
    claude, in_danger, left_out = t.claude, 0, 0
    for c in range(CONVERSATIONS):
        past: list[str] = []
        claude.looks = []
        for n in range(TURNS):
            words = f"This is {c} and {n}."
            claude.earlier, claude.past = [], ""
            times = t.turn(words)
            known = t.known(times[0], claude.looks)
            for a, b in itertools.pairwise(times):
                assert b <= max(a + SILENT, known) + MOMENT, (words, times, known)
            if known <= times[-1]:
                in_danger += 1
                assert len(times) > 2, words  # they hear something, whatever happens
            # What was declined isn't sent again, but there's a line where it was.
            gone = claude.declined | claude.by_him
            left_out += words in gone
            if claude.earlier:
                sent = [x.get("they_said", x.get("left_out")) for x in claude.earlier]
                assert sent == [LEFT_OUT if x in gone else x for x in past]
            assert not any(x in claude.past for x in claude.by_him)
            past.append(words)
            t.w.wait(claude.random.uniform(0, 5))
        t.w.wait(CARRY_ON.total_seconds() + 1)
    t.w.close()
    every = CONVERSATIONS * TURNS
    assert in_danger > every / 3 and left_out > every / 5  # so it was worth trying
