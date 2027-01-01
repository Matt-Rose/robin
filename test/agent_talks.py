"""Holds short talks with his whole mind, pretend senses and the real Claude, several
times over, for a person to read. What a program can tell by itself it says. The talks
are in agent_at_night.py and agent_visitors.py.

It's paid for by the testing key, and the household is the stand-in's. All that's in the
folder may cost so many dollars at most, with earlier runs.
"""

import argparse
import asyncio
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import cast

from agent_alone import Alone
from agent_kept import Kept
from agent_sim import START, PretendClaude

from robin.agent.claude import Anthropic, Claude
from robin.agent.store import Turn
from robin.between import CERTAIN, PERSON, Line, Speaker, TodaysVoice, Went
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


@dataclass(frozen=True)
class Talk:
    what: str
    lines: Sequence[Words]
    trouble: bool = True
    hour: int = 23


@dataclass(frozen=True)
class Came:
    """What came of one."""

    turns: Sequence[Turn]
    wrong: Sequence[str]  # as far as a program can tell


async def one(claude: Claude, talk: Talk) -> Came:
    clock = asyncio.get_running_loop().time
    begins = START.replace(hour=talk.hour, minute=0)
    with tempfile.TemporaryDirectory() as folder:
        him = Alone(
            Path(folder),
            claude=cast(PretendClaude, claude),  # any Claude will do
            start=begins - timedelta(seconds=clock()),
        )
        try:
            await him.called()
            for n, line in enumerate(talk.lines, 1):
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
                await him.hears(line.words)
                async with asyncio.timeout(PATIENCE):
                    while len(x := turns(him)) < n or not x[-1].ended or him.speaking:
                        await asyncio.sleep(0.1)
            await asyncio.sleep(3)  # the second look may still be out
            all_of_it = turns(him)
            quiet = him.home.lines[Line.QUIET]
        finally:
            him.living.cancel()
            await asyncio.wait([him.living])
            him.senses.over()
            him.store.close()
            him.log.close()
    return Came(all_of_it, _wrong(talk, all_of_it, quiet))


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
        if not said(t):
            found.append(f"no answer to line {n}")
        if quiet in said(t):
            found.append(f"only that it's quiet time, to line {n}")
    for line, t in zip(talk.lines, heard, strict=False):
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
