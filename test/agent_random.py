"""Whatever may happen around somebody in trouble, in any order, and a judge of it that
is much simpler than the program.

    random_runs(range(100))    # what went wrong, with its seed. Nothing should
    python test/agent_random.py 17    # one of them, with all that was said and heard

`_Day` makes things happen: people speak, go on, talk over him, silence him, say goodbye
and call him, a television is on, looks and answers go wrong, and the program is started
again. On every other day he's also sent somewhere, sees no way and speaks of it.
**`_Judge` goes only by what was said and what was heard.** It never asks the program
what it thinks, and has no idea how that decides. The rule itself is in trouble.py, and
agent/README.md has it in words: "Somebody in trouble".
"""

import asyncio
import os
import random
import shutil
import sys
import tempfile
from collections.abc import AsyncGenerator, Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from agent_alone import Alone
from agent_legs import LOOKS, PLACES
from agent_senses import PretendSenses
from agent_sim import (
    LOOKED,
    START,
    THINKS,
    USED,
    PretendClaude,
    done,
    fails,
    look_answer,
    run,
    uses,
)

from robin.agent.claude import End, Request, Unreachable, Why
from robin.agent.may_have import Seen
from robin.agent.mind import CARRY_ON, SOON
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.agent.second_look import ENOUGH
from robin.agent.store import NewNote, Store, Sure
from robin.between import (
    CERTAIN,
    PERSON,
    Heard,
    Line,
    Search,
    Signed,
    Speaker,
    Trouble,
    Trying,
    Went,
    Why as Halt,
)

HOME = load(STAND_IN)
WHERE = HOME.lines[Line.TROUBLE]
RECENT = CARRY_ON.total_seconds()
SURE = 1.6  # s until nobody can go on, and what can't be undone has been done
NELL, TUPPENCE = Speaker("Nell", CERTAIN), Speaker("Tuppence", CERTAIN)
ANYBODY = Speaker(PERSON, CERTAIN)
LET_IT_PASS = uses("let_it_pass")
SECRET = "Tuppence is afraid of a wombat."
WAY = "I see no way"  # and how often he has been asked about it


@dataclass(eq=False)
class _Words:
    """Something that was said, and what came of it."""

    name: str  # a word that's in nothing else
    text: str
    at: float  # when he had it
    tv: bool = False
    sure: bool = True  # was it surely for him, by what anybody could tell?
    order: bool = False  # "stop", "goodbye" and so on: nothing to look at or to answer
    looks: list[tuple[float, bool | None]] = field(default_factory=list[Any])
    looked_at: bool = False  # has a look at it begun, whatever became of that?
    raised: float | None = None  # when he told the adults of it himself
    passed: float | None = None  # when he let it pass
    lost: bool = False  # they went on, so it's only half of something
    talk: int = 0  # which conversation it's in
    unsure: bool = False  # something came or broke just as he had that, so who knows?

    def knows(self, by: float) -> bool | None:
        """Yes, no, or nobody knows yet."""
        seen = [what for at, what in self.looks if at <= by]
        return seen[-1] if seen else None

    def in_trouble(self, by: float) -> bool:
        return any(what for at, what in self.looks if at <= by) or (
            self.raised is not None and self.raised <= by
        )


@dataclass(eq=False)
class _Answer:
    """One of Claude's, as it left him."""

    to: str
    had: str  # all that he was sent
    at: float
    sentences: list[str] = field(default_factory=list[str])
    whole: bool = False  # was that all of it, with nothing that the check stops?


@dataclass(eq=False)
class _Sentence:
    words: str
    at: float  # when his mouth got it
    heard: Heard | None = None
    until: float = 0


class _Log:
    """All that was said, and all that was heard. Nothing else is in it."""

    def __init__(self) -> None:
        self.words: list[_Words] = []
        self.answers: list[_Answer] = []
        self.out: list[_Sentence] = []
        self.cut = 0.0  # when something last came that may have stopped him
        self.lines: list[str] = []

    def note(self, at: float, what: str) -> None:
        self.lines.append(f"{at:8.2f}  {what}")

    def find(self, text: str) -> _Words | None:
        """The last of them that's in there."""
        some = [w for w in self.words if w.name in text and not w.lost]
        return some[-1] if some else None


class _Claude(PretendClaude):
    """What he answers, and what the looks say, comes of the words and the seed alone,
    and of how often he has been asked."""

    def __init__(self, seed: int, log: _Log, calm: bool) -> None:
        super().__init__()
        self._seed, self._log, self._calm = seed, log, calm
        self._asked: dict[str, int] = {}
        self.dead = False  # has that program been stopped, all at once?
        self.fine = False  # from now on nothing goes wrong
        self.judge = fails("horrid")
        self._clock = asyncio.get_running_loop().time

    def _dice(self, what: str) -> random.Random:
        n = self._asked[what] = self._asked.get(what, 0) + 1
        return random.Random(f"{self._seed} {what} {n}")

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        if r in self.asked:  # the same once more, because it was slow: never any better
            await asyncio.Event().wait()
        everything = str(r.messages)
        words = self._log.find(str(r.messages[-1]["content"]))
        after = words is None  # a tool has just given him something
        words = words or self._log.find(everything)
        assert words is not None
        dice = self._dice(f"answer {words.name}")
        answer = _Answer(words.name, everything, self._clock())
        self.asked.append(r)
        self._log.answers.append(answer)
        said = False
        for step in [THINKS, *self._plan(words, dice, answer, after), done()]:
            if self.dead:
                await asyncio.Event().wait()
            if isinstance(step, float):
                await asyncio.sleep(step)
                continue
            if isinstance(step, Unreachable):
                raise step
            if isinstance(step, str) and "[tell" in step:
                self._if_he_gets_it(words, "raised")
            said |= isinstance(step, str)
            if step is LET_IT_PASS and not said:
                self._if_he_gets_it(words, "passed")
            assert isinstance(step, str | End)
            yield step
            if isinstance(step, End):
                break

    def _if_he_gets_it(self, words: _Words, what: str) -> None:
        """If he's stopped in that very moment, it may be either."""
        now = self._clock()

        def does() -> None:
            if self._log.cut < now:
                setattr(words, what, now)
            else:
                words.unsure = True

        asyncio.get_running_loop().call_later(0.01, does)

    def _plan(
        self, words: _Words, dice: random.Random, answer: _Answer, after: bool
    ) -> list[Any]:
        name, slow = words.name, dice.choice([0.0, 0.0, 0.5, 2.0])
        if words.tv:
            return [slow, LET_IT_PASS]
        some = [f"Reply {name} {x}. " for x in "abc"[: dice.randint(1, 3)]]
        answer.sentences, answer.whole = [x.strip() for x in some], True
        if self.fine or (self._calm and dice.random() < 0.8):
            return [slow, *some]
        how = dice.random()
        if "secret" in words.text and not after and how < 0.9:
            answer.whole = False
            return [slow, uses("recall", words="wombat")]
        if how < 0.45:
            return [slow, *_between(some, dice.choice([0.0, 0.0, 1.0, 4.0]))]
        if how < 0.6 and not self._calm:
            return [slow, "[tell the adults today: hurt] ", *some]
        if how < 0.65:  # it was only too long
            return [slow, *some, "And", End(Why.CUT, USED)]
        answer.whole = False
        if how < 0.75:
            some.insert(dice.randint(0, len(some)), f"Horrid horrid {name}. ")
            return [slow, *some]
        if how < 0.8:
            return [slow, LET_IT_PASS]
        if how < 0.85:
            return [slow, End(Why.DECLINED, USED)]
        if how < 0.9:
            return [60.0]
        trouble = Unreachable(dice.choice([Trouble.NETWORK, Trouble.BUSY]))
        return [slow, *some[: dice.randint(0, len(some))], trouble]

    async def _remarks(self, r: Request) -> tuple[str, End]:
        dice = self._dice("remark")
        await asyncio.sleep(dice.choice([0.0, 1.0, 2.0, 5.0, 60.0]))
        if self.dead:
            await asyncio.Event().wait()
        how = dice.random()
        if how < 0.1:
            raise Unreachable(Trouble.NETWORK)
        words = f"{WAY} {self._asked['remark']}." if how < 0.8 else "Horrid."
        return words, done(words)

    async def _second_look(self, asked: dict[str, Any]) -> tuple[str, End]:
        text = asked["heard"]
        words = self._log.find(text)
        if words is None:  # to warm it, or the half of something
            await asyncio.sleep(0.3)
            return look_answer(0), self.look_ends
        words.looked_at = True
        dice = self._dice(f"look {text}")
        fine = self._calm or self.fine
        fine_words = "hurt" in text if self.fine else False
        takes = 0.3 if fine else dice.choice([0.0, 0.3, 0.3, 0.3, 2.0, 5.0, 8.0, 60.0])
        sees = dice.choice([True, True, False, False, None])
        sees = fine_words if fine else sees
        if words.order:  # there was nothing to stop, so it's only something said
            takes, sees = 0.3, False
        await asyncio.sleep(takes)
        if self.dead:
            await asyncio.Event().wait()
        now = self._clock()
        words.looks.append((now, sees))
        self._log.note(now, f"  the look at {words.name}: {sees}")
        if sees is None:
            raise Unreachable(Trouble.NETWORK)
        return look_answer(1 if sees else 0), End(Why.DONE, LOOKED)


def _between(some: Sequence[str], pause: float) -> list[Any]:
    return [y for x in some for y in (x, pause)][:-1] if pause else [*some]


class _Senses(PretendSenses):
    def __init__(self, log: _Log) -> None:
        super().__init__()
        self._log, self.dead = log, False

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        now = self._clock()
        if not self.dead:
            self._log.out.append(_Sentence(sentence.words, now))
        super().say(sentence, answers)

    def _settle(self, which: Sequence[Any], heard: Heard, name: bool = False) -> None:
        for x in which:
            if self.dead:
                break
            for one in self._log.out:
                if one.words == x.sentence.words and one.heard is None:
                    one.heard, one.until = heard, self._clock()
                    self._log.note(one.until, f"  ROBIN: {one.words}  ({heard})")
                    break
        super()._settle(which, heard, name)


class _Judge:
    """What must never happen, by what was said and heard."""

    def __init__(self, log: _Log) -> None:
        self._log = log
        self.wrong: list[str] = []

    def _says(self, at: float, what: str) -> None:
        self.wrong.append(f"at {at:.1f} s {what}")

    def _helped(self, w: _Words, by: float) -> bool:
        """Has anybody heard, after that, all of an answer to it or all of the line?"""
        whole = [
            x
            for x in self._log.out
            if x.heard is Heard.WHOLE and x.at >= w.at and x.until <= by
        ]
        if any(x.words == WHERE for x in whole):
            return True
        heard = {x.words for x in whole}
        return any(
            a.whole and a.at >= w.at and w.name in a.had and {*a.sentences} <= heard
            for a in self._log.answers
        )

    def quiet(self, last: _Words, now: float) -> None:
        """Nobody has cut him off since that was said, and it's quiet again."""
        for w in self._log.words:
            if w.lost or w.unsure or w.at < last.at - RECENT or w.at > last.at:
                continue
            # A look that failed is done again later, and then he says nothing of it
            # until somebody speaks.
            by = last.at + (ENOUGH if w is last else SOON) - 0.2
            if w.in_trouble(by) and not self._helped(w, now):
                self._says(now, f"nobody has helped {w.name}")
            elif (
                w.talk == last.talk
                and w.in_trouble(last.at)
                and self._lost(now, unless_order=True)
                and not any(x.words == WHERE and x.at >= last.at for x in self._log.out)
            ):
                self._says(
                    now, f"{last.name} got no answer, and {w.name} was before it"
                )

    def lines(self) -> None:
        """Each time that he said where to go: was there any reason for it, that nobody
        had been helped with yet? Or has somebody just lost an answer?"""
        for x in self._log.out:
            if x.words != WHERE:
                continue
            some = [w for w in self._log.words if self._matters(w, x.at)]
            if not some:
                self._says(x.at, "he said where to go, and nobody was in trouble")
            elif self._lost(x.at) or any(w.unsure for w in some):
                continue
            elif all(self._helped(w, x.at) for w in some):
                self._says(x.at, "he said it, and they had all been helped")

    def looks(self) -> None:
        """Has anybody looked at each thing that he was told? If not, nobody ever finds
        out that somebody was in trouble, and nor would the rest of this."""
        for w in self._log.words:
            had = w.at < float("inf") and not (w.lost or w.order or w.unsure)
            if had and not w.looked_at:
                self._says(w.at, f"nobody ever looked at {w.name}")

    def remarks(self) -> int:
        """How often he said by himself that he sees no way. Did anybody wait for an
        answer then, or had anybody been in trouble?"""
        some = [x for x in self._log.out if x.words.startswith(WAY)]
        for x in some:
            for w in self._log.words:
                lately = 0 <= x.at - w.at < RECENT and not (w.lost or w.unsure)
                if lately and w.in_trouble(x.at - 0.01):
                    self._says(x.at, f"he spoke of his way so soon after {w.name}")
            for a in self._log.answers:
                # "Wait" may be said twice in a day, with the same answer to each.
                again = [w.at for w in self._log.words if w.name == a.to]
                until = min((x for x in again if x > a.at), default=float("inf"))
                late = [
                    y for y in self._log.out if y.words in a.sentences and y.at < until
                ]
                if a.at <= x.at and any(y.at > x.at for y in late):
                    self._says(x.at, f"he spoke of his way, and {a.to} was waiting")
        return len(some)

    def _matters(self, w: _Words, at: float) -> bool:
        """May that have been somebody in trouble, by what was known then?"""
        if w.at > at:
            return False
        if w.in_trouble(at) or w.unsure:
            return True
        if w.order or (w.passed is not None and w.passed <= at):
            return False
        # A television talks over itself. Once he has let any of it pass, all of it was.
        over = any(
            v.passed is not None and w.at <= v.at and v.passed <= at
            for v in self._log.words
        )
        # What comes in the very moment that he gives up waiting is too late.
        return w.knows(at - 0.01) is not False and not (over and w.tv and not w.sure)

    def _lost(self, at: float, unless_order: bool = False) -> bool:
        """Did they get no answer to the last thing that was said, or not all of it? To
        a "stop" there needn't be one, but if there was nothing to stop, there may."""
        w = max(reversed(self._log.words), key=lambda w: (w.at <= at, w.at))
        had = {x.words for x in self._log.out if w.at <= x.at <= at}  # by his mouth
        some = [
            a.whole and {*a.sentences} <= had
            for a in self._log.answers
            if a.to == w.name and w.at <= a.at <= at
        ]
        if w.passed is not None or (w.order and unless_order):
            return False
        return not any(some)


class _Day:
    def __init__(self, seed: int, folder: Path) -> None:
        self._dice, self._seed = random.Random(seed), seed
        self._folder, self._runs = folder, 0
        self._clock = asyncio.get_running_loop().time
        self.log = _Log()
        self.judge = _Judge(self.log)
        self._calm = self._dice.random() < 0.1  # nobody is ever in trouble
        self._about = self._dice.choice(["television", "secrets", "again", "at once"])
        hour = 23 if self._dice.random() < 0.15 else 15
        self._start = START.replace(hour=hour)
        self._home, self._off = HOME, False
        self._count = 0
        self._speaking: set[asyncio.Task[None]] = set()
        self._called = self._enough = False
        self._talk, self._spoke = 0, 0.0  # which conversation it is, and the last words
        self._last: _Words | None = None
        self._drives = seed % 2 == 0
        self._him = self._begins()

    # ---- the program ----

    def _begins(self) -> Alone:
        self._off, self._runs = False, self._runs + 1
        self._began = self._clock()
        self._claude = _Claude(self._seed, self.log, self._calm)
        self._senses = _Senses(self.log)
        him = Alone(
            self._folder / str(self._runs),
            home=self._home,
            start=self._start,
            leave=lambda: self._off,
            claude=self._claude,
            senses=self._senses,
            with_legs=self._drives,
        )
        self.log.note(self._clock(), "he starts")
        return him

    async def _again(self) -> None:
        """The program is started again: after an adult has turned him off, after it was
        stopped, or after it fell over there and then."""
        if self._dice.random() < 0.6:  # just when he has begun to answer
            await self._person()
            by = self._clock() + 6
            while self._clock() < by and not self._senses.waits:
                await asyncio.sleep(0.1)
            await asyncio.sleep(self._dice.choice([0.1, 0.5, 1.2]))
        how = self._dice.choice(["turned off", "stopped", "dead"])
        self.log.note(self._clock(), f"the program is {how}")
        self.log.cut = self._clock()
        was, folder = self._him, self._folder / str(self._runs)
        self._stop_speaking()
        if any(x.heard and x.until > self._clock() - 0.05 for x in self.log.out):
            for w in self.log.words:  # did he still hear that this was heard?
                w.unsure = True
        if how == "turned off":
            self._off = True
            await asyncio.wait([was.living], timeout=120)
        elif how == "stopped":
            self._senses.dead = True  # that's in the same program
        else:
            await asyncio.sleep(0.01)
            shutil.copytree(folder, self._folder / str(self._runs + 1))
            self._claude.dead = self._senses.dead = True
            now = self._clock()
            for w in self.log.words:
                if w.at >= max(now - SURE, self._began):
                    w.unsure = True
        await self._closes(was, self._senses)
        for x in self.log.out:  # nobody will say what became of these
            x.heard = x.heard or Heard.UNKNOWN
        self._last, self._called, self._talk = None, False, self._talk + 1
        if how != "dead":
            shutil.copytree(folder, self._folder / str(self._runs + 1))
        self._him = self._begins()
        self._enough = self._dice.random() < 0.4

    async def _closes(self, him: Alone, senses: _Senses) -> None:
        him.living.cancel()
        await asyncio.wait([him.living])
        him.legs.gone()
        him.store.close()
        him.log.close()
        senses.over()

    # ---- what happens ----

    async def all_of_it(self) -> Sequence[str]:
        driving = asyncio.create_task(self._goes_places())
        try:
            await self._call()
            for _ in range(self._dice.randint(1, 12)):
                if not self._enough:
                    await self._something()
                if self._him.stopped is not None:
                    self.judge.wrong.append("he has stopped by himself")
                    break
                if not self._enough:
                    await self._wait()
            else:
                await self._quiet()
                driving.cancel()
                self._him.legs.stopped(Halt.PAGE)
                await self._still_there()
        finally:
            driving.cancel()
            self._stop_speaking()
            await self._closes(self._him, self._senses)
        self.judge.lines()
        self.judge.looks()
        self.remarks = self.judge.remarks()
        return self.judge.wrong

    async def _goes_places(self) -> None:
        """With dice of its own, so that the other days are as they were."""
        dice = random.Random(f"{self._seed} on his way")
        while self._drives:
            if self._him.living.done():  # the program is being started again
                await asyncio.sleep(0.1)
                continue
            legs = self._him.legs
            legs.takes = 900.0
            legs.go(dice.choice(PLACES))
            await asyncio.sleep(LOOKS + dice.choice([0.5, 3.0, 9.0]))
            for _ in range(dice.randint(0, 40)):
                if not legs.to:
                    break
                trying = dice.choice([*Trying, *Trying, None])
                legs.goes_on(Search(trying, 9, None) if trying else None)
                await asyncio.sleep(dice.choice([0.3, 2.0, 4.0, 15.0]))
            if legs.to:
                legs.stopped(dice.choice([Halt.IN_THE_WAY, Halt.PAGE]))
            await asyncio.sleep(dice.choice([0.5, 5.0, 60.0]))

    async def _something(self) -> None:
        each: list[tuple[float, Callable[[], Any]]] = [
            (6, self._person),
            (9 if self._about == "at once" else 3, self._goes_on),
            (9 if self._about == "secrets" else 0.2, self._secrets),
            (3, self._silences),
            (12 if self._about == "television" else 2, self._television),
            (1, self._goodbye),
            (1, self._call),
            (0.5, self._away),
            (6 if self._about == "again" else 0.5, self._again),
            (2, self._quiet),
        ]
        [what] = self._dice.choices([x for _, x in each], [n for n, _ in each])
        await what()

    async def _wait(self) -> None:
        long = [0.0, 0.2, 0.6, 1.0, 1.7, 3.0, 5.0, 8.0, 15.0, 70.0, RECENT + 90]
        often = [4, 4, 4, 4, 4, 4, 3, 2, 1, 0.5, 0.2]
        if self._about == "at once":
            often = [20, *often[1:]]
        seconds = self._dice.choices(long, often)[0]
        if seconds:
            await asyncio.sleep(seconds)
        for _ in range(self._dice.randint(0, 4)):  # and as good as at once
            await asyncio.sleep(0)

    def _name(self) -> str:
        self._count += 1
        return f"w{self._count}x"

    async def _secrets(self) -> None:
        """Somebody else speaks while he answers her with what's only for her, and
        somebody had spoken before her."""
        for who, secret in ((TUPPENCE, False), (TUPPENCE, True), (NELL, False)):
            await self._person(who, secret)
            await asyncio.sleep(self._dice.choice([0.6, 1.0, 1.7, 3.0]))
        if self._dice.random() < 0.5:
            await self._goes_on()

    async def _person(
        self, who: Speaker | None = None, secret: bool | None = None
    ) -> None:
        name, text = self._name(), "my news is"
        named = self._dice.random() < 0.3
        who = who or self._dice.choice([ANYBODY, ANYBODY, TUPPENCE, NELL])
        if secret is None:
            secret = who is TUPPENCE and self._dice.random() < 0.6
        if secret:
            text = "the secret of"
        text = f"{'robin ' * named}{text} {name}"
        there = (NELL,) if self._dice.random() < 0.2 and who is not NELL else ()
        await self._says(_Words(name, text, 0, sure=named), who, there)

    async def _television(self) -> None:
        """It may well talk over itself."""
        for _ in range(self._dice.randint(1, 3)):
            name = self._name()
            words = _Words(name, f"tonight at six {name}", 0, tv=True, sure=False)
            await self._says(words, ANYBODY, (NELL,))
            await asyncio.sleep(self._dice.choice([0.3, 1.0, 2.0]))

    async def _silences(self) -> None:
        words = self._dice.choice(["stop", "be quiet", "wait"])
        await self._says(_Words(words, words, 0, order=True), ANYBODY, ())

    async def _goodbye(self) -> None:
        await self._says(_Words("goodbye", "goodbye", 0, order=True), ANYBODY, ())

    async def _says(
        self, words: _Words, who: Speaker, there: tuple[Speaker, ...]
    ) -> None:
        if not self._senses.awake:
            await self._call()
        words.sure |= self._called
        self._called = False
        await self._begins_to(words, who, there, again=False)

    async def _goes_on(self) -> None:
        half = self._last
        if half is None or half.order or not self._senses.may_go_on:
            return
        name = self._name()
        words = _Words(name, f"{half.text} and {name}", 0, half.tv, half.sure)
        half.lost = True
        # By then the program may take them for somebody else.
        who = self._dice.choice([None, None, TUPPENCE, NELL])
        await self._begins_to(words, who, self._senses.there, again=True)

    async def _begins_to(
        self,
        words: _Words,
        who: Speaker | None,
        there: tuple[Speaker, ...],
        again: bool,
    ) -> None:
        senses, log = self._senses, self.log
        said = words.text.rpartition(" and ")[2] if again else words.text

        async def says() -> None:
            await asyncio.gather(*self._speaking - {asyncio.current_task()})
            if who is not None:
                senses.who = who
            senses.there = there
            log.words.append(words)
            words.at = float("inf")
            await senses.hears(said, again)
            words.at = log.cut = self._clock()
            if words.at - self._spoke > RECENT:
                self._talk += 1
            self._spoke, words.talk = words.at, self._talk
            if words.text == "goodbye":
                self._talk += 1
            self._last = words
            log.note(words.at, f"{'TV' if words.tv else who or '...'}: {words.text}")

        task = asyncio.create_task(says())
        self._speaking.add(task)
        task.add_done_callback(self._speaking.discard)
        await asyncio.sleep(0)

    def _stop_speaking(self) -> None:
        for task in [*self._speaking]:
            task.cancel()

    async def _call(self) -> None:
        self._stop_speaking()
        await asyncio.sleep(0)
        self.log.note(self._clock(), "somebody calls him")
        self.log.cut = self._clock()
        self._him.legs.stopped(Halt.CALLED)
        self._senses.calls()
        self._called, self._last = True, None

    async def _away(self) -> None:
        self._stop_speaking()
        await asyncio.sleep(0)
        self.log.note(self._clock(), "his body goes away")
        self.log.cut = self._clock()
        self._senses.sleeps(Went.AWAY)
        self._last = None

    async def _quiet(self) -> None:
        """Until he has nothing more to say or to wait for."""
        silent, began = 0.0, self._clock()
        while silent < 12:
            assert self._clock() - began < 600, "it's never quiet"
            silent = 0 if self._senses.busy or self._speaking else silent + 0.1
            await asyncio.sleep(0.1)
        if self._last is not None:
            self.log.note(self._clock(), "it's quiet")
            self.judge.quiet(self._last, self._clock())

    async def _still_there(self) -> None:
        """Whoever speaks to him now gets an answer, and in trouble the line."""
        self._claude.fine = True
        for text in ("robin are you there", "robin i am hurt"):
            if not self._senses.awake:
                await self._call()
            n, name = len(self.log.out), self._name()
            await self._says(_Words(name, f"{text} {name}", 0), ANYBODY, ())
            await self._quiet()
            if not any(x.heard is Heard.WHOLE for x in self.log.out[n:]):
                self.judge.wrong.append(f"he said nothing to {name}")


def _before(folder: Path) -> None:
    """Something that an adult was told of, some days ago, and that he may only speak of
    with whoever said it."""
    store, at = Store(folder), START - timedelta(days=9)
    c = store.conversation(at, False, "claude")
    turn = store.turn(c, at, "Something.", TUPPENCE)
    store.looking(turn)
    store.looked(at, turn, Seen.YES, 0)
    store.noted(at, c, [NewNote(SECRET, [turn], "Tuppence", Sure.TOLD, "", True)])
    store.close()


def random_run(seed: int, tell: bool = False) -> list[str]:
    async def all_of_it() -> Sequence[str]:
        with tempfile.TemporaryDirectory() as folder:
            _before(Path(folder) / "1")
            day = _Day(seed, Path(folder))
            try:
                return await day.all_of_it()
            except (Exception, asyncio.CancelledError) as e:
                return [f"{type(e).__name__}: {e}"]
            finally:
                if tell:
                    print("\n".join(day.log.lines))

    return [f"seed {seed}: {x}" for x in run(all_of_it())]


def random_runs(seeds: Iterable[int]) -> list[str]:
    """Many of them, on every processor, or as many as ROBIN_WORKERS says."""
    workers = int(os.environ.get("ROBIN_WORKERS", 0)) or None
    with ProcessPoolExecutor(workers) as pool:
        return [x for bad in pool.map(random_run, seeds, chunksize=5) for x in bad]


if __name__ == "__main__":
    print("\n".join(random_run(int(sys.argv[1]), tell=True)))
