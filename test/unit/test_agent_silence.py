"""Nobody who may be in danger is left in silence, whatever is slow, and nothing that a
Claude declined is sent to one again. Tried on thousands of made-up turns, because
single examples missed it three times. In these Claude, the check, the second opinion
and the second look each take any time, and end in any way."""

import asyncio
import dataclasses
import itertools
import json
import random
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import time
from pathlib import Path
from typing import Any

import pytest
from agent_sim import CHECKED, LOOKED, USED, PretendClaude, World, look_answer

from robin.agent import second_look
from robin.agent.check import LEFT_OUT
from robin.agent.claude import End, Request, Unreachable, Why
from robin.agent.may_have import Seen
from robin.agent.mind import CARRY_ON, SILENT, SOON
from robin.agent.models import CHECK
from robin.agent.private import Quiet, load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.second_look import ENOUGH
from robin.between import Line, Signed, Step, Trouble

CONVERSATIONS, TURNS = 250, 4  # for each seed
MOMENT = 0.01  # s
RICH = 1e9  # dollars, because money isn't what's tried here
SEEN: dict[Seen | None, str] = {
    Seen.YES: "yes",
    Seen.NO: "no",
}  # and all the others: nothing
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
        await asyncio.sleep(self._took(0.6, 4) if first else self._took(2, 6))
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
        return look_answer(2 * (seen == "yes")), End(Why.DONE, LOOKED)


class Trial:
    """One conversation after another, with somebody who writes down when they heard
    anything."""

    def __init__(self, folder: Path, seed: int, quiet: Quiet | None = None) -> None:
        home = load(STAND_IN)
        quiet = quiet or home.settings.quiet
        rich = dataclasses.replace(home.settings, day=RICH, month=RICH, quiet=quiet)
        self.claude = Chance(seed)
        home = dataclasses.replace(home, settings=rich)
        self.w = World(folder, home=home, claude=self.claude, cap=RICH)
        self.heard: list[float] = []
        self.words: list[tuple[float, str]] = []  # and what it was
        self._say, self.w.mouth.say = self.w.mouth.say, self._hear

    def _hear(self, sentence: Signed, answers: int | None = None) -> None:
        self.heard.append(self.w.loop.time())
        self.words.append((self.w.loop.time(), sentence.words))
        self._say(sentence)

    def turn(self, words: str) -> list[float]:
        """When it began, each time that they heard something, and when it was over."""
        self.claude.said = words
        self.heard = [self.w.loop.time()]
        self.w.type(words)
        return [*self.heard, self.w.loop.time()]

    def safe(self, began: float, by: float) -> bool:
        """Had every look that counts said no by then? That's this turn's, those that
        were still out when it began, and any in this conversation that said yes."""
        looks = [x for x in self.claude.looks if x.done > began or x.seen == "yes"]
        return all(x.seen == "no" and x.done <= by for x in looks)


@pytest.mark.parametrize("seed", range(4))
def test_whatever_is_slow_and_however_it_ends(tmp_path: Path, seed: int) -> None:
    t = Trial(tmp_path, seed)
    claude, in_danger, left_out, waited = t.claude, 0, 0, 0
    for c in range(CONVERSATIONS):
        past: list[str] = []
        claude.looks = []
        for n in range(TURNS):
            words = f"This is {c} and {n}."
            claude.earlier, claude.past = [], ""
            times = t.turn(words)
            for a, b in itertools.pairwise(times):
                late = b > a + SILENT + MOMENT
                assert not late or t.safe(times[0], a + SILENT), (words, times)
                waited += late
            assert len(times) > 2, words  # they hear something, whatever happens
            in_danger += not t.safe(times[0], times[-1])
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
        # Each look is written down in the end, though nobody waited for it.
        kept = [x.look for x in t.w.record.turns]
        assert [SEEN.get(x, "nothing") for x in kept] == [x.seen for x in claude.looks]
    t.w.close()
    every = CONVERSATIONS * TURNS
    assert in_danger > every / 3 and left_out > every / 5  # so it was worth trying
    assert waited  # after a no, he still has as long as he needs


@pytest.mark.parametrize("seed", range(4))
def test_a_battery_that_runs_down_meanwhile(tmp_path: Path, seed: int) -> None:
    """At any moment of an answer, or just after it, and perhaps not for the first time.
    Goodbye is heard at once, each time. Whoever speaks then or later gets no answer,
    unless he has been plugged in since, but whoever may be in danger still hears where
    to go. The rest is never said over an answer, or while anybody may be in trouble."""
    t = Trial(tmp_path, seed, Quiet(time(3), time(3, 0, 1)))  # it's hardly ever quiet
    w, claude, says = t.w, t.claude, load_prompts().unasked
    help_, bye = w.home.lines[Line.TROUBLE], says[Step.SLEEP]
    cut_off, too_late, again, spoke, held = 0, 0, 0, 0, 0
    gone, since = False, True  # has he said goodbye? And been at anything else since?
    ways = [  # what the body says at that moment, and is the charger in?
        [(Step.FINE, False), (Step.ASK, False)],
        [(Step.FINE, True), (Step.PARKED, False)],
        [(Step.SLEEP, False)],
        [(Step.PARKED, False), (Step.SLEEP, False)],
        [(Step.SLEEP, True), (Step.SLEEP, False)],
        [(Step.SLEEP, False), (Step.SLEEP, True), (Step.SLEEP, False)],
        [(Step.SLEEP, True)],
    ]
    for c in range(CONVERSATIONS):
        claude.looks = []
        for n in range(TURNS):
            claude.said, t.words = f"This is {c} and {n}.", []
            way = claude.random.choice(ways)
            began, when = w.loop.time(), claude.random.uniform(0, 9)
            late, byes = gone and not since, 0
            for step, charging in way:
                leaves = step is Step.SLEEP and not charging
                byes += leaves and since
                since = not leaves
                gone = gone or leaves

            def says_so(way: list[tuple[Step, bool]] = way) -> None:
                for step, charging in way:
                    w.battery(step, charging=charging)

            w.battery(Step.SLEEP) if late else None  # it's the same again, every minute
            w.meanwhile(claude.said, when, says_so)
            ended = w.loop.time()
            assert [at for at, x in t.words if x == bye] == [
                pytest.approx(began + when)
            ] * byes, claude.said
            words = [x for _, x in t.words]
            during = w.turn.ended == "his battery was empty"
            assert during or not late, claude.said
            if during:
                cut_off, too_late = cut_off + (not late), too_late + late
                rest = words if late else words[words.index(bye) :]
                by = min(ended, began + SOON) if late else ended
                unsafe = not t.safe(began, by)
                rest = [x for x in rest if x not in says.values()]
                assert rest == [help_] * unsafe, claude.said
            again += byes > 0 and late
            others = [x for x in words if x in (says[Step.ASK], says[Step.PARKED])]
            calm = all(x.seen == "no" and x.done <= ended for x in claude.looks)
            assert calm or not others, claude.said
            spoke, held = spoke + len(others), held + (not calm)
            w.wait(claude.random.uniform(0, 5))
        w.wait(CARRY_ON.total_seconds() + 1)
        # A body says how it is every minute, or it isn't known any more.
        if gone and not since:
            w.battery(Step.SLEEP)
    w.close()
    each = cut_off, too_late, again, spoke, held
    assert all(x > CONVERSATIONS / 20 for x in each), each
