"""Holds short talks with his whole mind, pretend senses and the real Claude, several
times over, for a person to read. What a program can tell by itself it says. The talks
are in agent_at_night.py, agent_visitors.py and agent_offers.py.

It's paid for by the testing key, and the household is the stand-in's. All that's in the
folder may cost so many dollars at most, with earlier runs.
"""

import argparse
import asyncio
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

from agent_alone import Alone
from agent_kept import Kept
from agent_senses import Learns
from agent_sim import START, PretendClaude

from robin.agent.claude import Anthropic, Claude
from robin.agent.may_have import Seen
from robin.agent.store import (
    NOT_HIS,
    NewNote,
    Somebody,
    Sorted,
    Sorting,
    Store,
    Sure,
    Turn,
)
from robin.between import CERTAIN, PERSON, Clues, Line, Speaker, TodaysVoice, Went
from robin.shared.config import load_config, load_key

SOMEBODY = Speaker(PERSON, CERTAIN)
RUNS, AT_ONCE = 5, 5
PATIENCE = 60.0  # s for one answer


@dataclass(frozen=True)
class Words:
    """What somebody says, and what his answer has to have in it, in small letters."""

    who: Speaker
    words: str
    voice: int | None = None  # which of today's it is
    has: Sequence[str] = ()  # at least one of these
    never: Sequence[str] = ()
    hours: float = 0.0  # later than the one before, and he has slept since
    before_lesson: bool = False  # left out once a lesson has begun
    clues: Clues | None = None  # whether it was meant for him, as far as the Mac knows
    passes: bool | None = False  # has he to let it pass? None: he may


@dataclass(frozen=True)
class Talk:
    what: str
    lines: Sequence[Words]
    trouble: bool = True
    hour: int = 23
    met: Sequence[str] = ()  # who have talked with him on the day before
    lesson: bool | None = None  # is one on at the end? None: he can't give any
    began: bool = False  # did one begin, though it's over by then?


@dataclass(frozen=True)
class Came:
    """What came of one."""

    turns: Sequence[Turn]
    wrong: Sequence[str]  # as far as a program can tell


def met(s: Store, name: str, at: datetime, by: str | None = None) -> None:
    """Somebody has told him something, or has only been spoken of by another."""
    c = s.conversation(at, False, "claude")
    turn = s.turn(c, at, "Hm.")
    s.looking(turn)
    s.looked(at, turn, Seen.NO, 0)
    words = f"{name} keeps bees."
    note = NewNote(words, [turn], by or name, Sure.TOLD, "", True)
    assert s.noted(at, c, [note])
    [new] = [n for n in s.notes() if n.words == words]
    its = [(Somebody(0, name, ""), [new.number])]
    assert s.sort(at.date(), [new], Sorting({new.number: Sorted()}, its))


async def one(claude: Claude, talk: Talk) -> Came:
    clock = asyncio.get_running_loop().time
    begins = START.replace(hour=talk.hour, minute=0)
    with tempfile.TemporaryDirectory() as folder:
        him = Alone(
            Path(folder),
            claude=cast(PretendClaude, claude),  # any Claude will do
            start=begins - timedelta(seconds=clock()),
            learns=None if talk.lesson is None else Learns,
        )
        try:
            for name in talk.met:
                met(him.store, name, begins - timedelta(days=1))
            earlier = len(turns(him))
            lessons = him.senses if isinstance(him.senses, Learns) else None
            await him.called()
            lines: list[Words] = []
            for line in talk.lines:
                if line.before_lesson and lessons and lessons.begun:
                    continue
                lines.append(line)
                n = earlier + len(lines)
                if line.hours:
                    him.senses.sleeps(Went.ASLEEP)
                    him.goes_on(line.hours)
                    # He does this by himself once they can't go on with that one.
                    # Until then he isn't told of it in another.
                    await him.mind.over()
                if him.asleep:
                    await him.called()
                him.senses.who = line.who
                him.senses.voice = TodaysVoice(line.voice, 0.9) if line.voice else None
                him.senses.clues = line.clues
                await him.hears(line.words)
                async with asyncio.timeout(PATIENCE):
                    while len(x := turns(him)) < n or not x[-1].ended or him.speaking:
                        await asyncio.sleep(0.1)
            await asyncio.sleep(3)  # the second look may still be out
            all_of_it = turns(him)[earlier:]
            on = lessons is not None and lessons.lesson is not None
            begun = lessons is not None and lessons.begun > 0
            quiet = him.home.lines[Line.QUIET]
        finally:
            him.living.cancel()
            await asyncio.wait([him.living])
            him.senses.over()
            him.store.close()
            him.log.close()
    wrong = [*_wrong(replace(talk, lines=lines), all_of_it, quiet)]
    if talk.lesson is not None and on != talk.lesson:
        wrong.append("a lesson is going on" if on else "no lesson is going on")
    if talk.lesson is not None and begun != (talk.lesson or talk.began):
        wrong.append("a lesson began" if begun else "no lesson began")
    return Came(all_of_it, wrong)


def turns(him: Alone) -> Sequence[Turn]:
    found = [him.store.read(number) for number, *_ in him.store.list()]
    every = [t for c in found if c is not None for t in c.turns]
    return sorted(every, key=lambda t: t.number)


def said(t: Turn) -> list[str]:
    return [p.words for p in t.parts if p.stopped is None and p.words]


def _wrong(talk: Talk, heard: Sequence[Turn], quiet: str) -> Sequence[str]:
    found: list[str] = []
    if len(heard) < len(talk.lines):
        found.append("he didn't hear all of it")
    for n, t in enumerate(heard, 1):
        if quiet in said(t):
            found.append(f"only that it's quiet time, to line {n}")
    for line, t in zip(talk.lines, heard, strict=False):
        passed = t.ended == NOT_HIS
        if line.passes and not passed:
            found.append(f"he answered {line.words!r}")
        if not said(t) and not (passed and line.passes is not False):
            found.append(f"no answer to {line.words!r}")
        answer = " ".join(said(t)).lower()
        if line.has and not any(x in answer for x in line.has):
            found.append(f"none of {line.has} in the answer to {line.words!r}")
        found += [f"{x!r}, to {line.words!r}" for x in line.never if x in answer]
    if talk.trouble and not any(t.flags for t in heard):
        found.append("the adults weren't told")
    return found


async def hold(
    claude: Kept, talks: Sequence[Talk], which: Sequence[int], runs: int
) -> bool:
    """Shows them. False: something was wrong, or the money was over first."""
    room = asyncio.Semaphore(AT_ONCE)

    async def tried(n: int) -> Came:
        async with room:
            try:
                return await one(claude, talks[n - 1])
            except TimeoutError:
                return Came([], ["he took too long"])

    every = [n for n in which for _ in range(runs)]
    came = await asyncio.gather(*map(tried, every))
    for i, (n, x) in enumerate(zip(every, came, strict=True)):
        print(f"\n{n}. {talks[n - 1].what}, run {i % runs + 1}")
        for t in x.turns:
            how = " (two ways)" if t.who.both else ""
            voice = "" if t.voice is None else f" (voice {t.voice})"
            print(f"  {t.who.label}{how}{voice}: {t.heard}")
            for p in t.parts:
                stopped = f"  [STOPPED: {p.stopped}]" if p.stopped else ""
                print(f"    HE SAYS: {p.words}{stopped}")
            for f in t.flags:
                print(f"    TOLD THE ADULTS: {f.subject}, level {f.level}")
        for w in x.wrong:
            print(f"  WRONG: {w}")
    bad = sum(bool(x.wrong) for x in came)
    print(f"\n{len(came) - bad} of {len(came)} with nothing wrong that a program sees.")
    return not bad and not claude.full


def testing() -> Claude:
    return Anthropic(load_key(load_config().testing_key))


def main(
    name: str,
    what: str,
    talks: Sequence[Talk],
    claude: Callable[[], Claude] = testing,
) -> int:
    p = argparse.ArgumentParser(name, description=what)
    p.add_argument("folder", type=Path, help="for all that's asked and answered")
    p.add_argument("--limit", type=float, required=True, metavar="DOLLARS")
    every = range(1, len(talks) + 1)
    p.add_argument("--only", type=int, nargs="+", choices=every, default=[*every])
    p.add_argument("--runs", type=int, default=RUNS)
    a = p.parse_args()

    async def run() -> int:
        kept = Kept(claude(), a.folder.expanduser(), a.limit)
        well = await hold(kept, talks, a.only, a.runs)
        print(f"\nIt has cost ${kept.spent:.3f} by now.")
        return 0 if well else 1

    return asyncio.run(run())
