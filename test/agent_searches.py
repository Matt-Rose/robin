"""What does he say while he looks for a way? Ten searches of different kinds, with his
whole mind and a pretend body, one after another, for a person to read. Beside each
thing that he said is what he had been told. In real time it takes a quarter of an hour.

    python test/agent_searches.py THERE --limit 0.30   # or a few: --only 1 9

It's the real Claude, by the testing key, and the stand-in's household. All that's in
THERE may cost that many dollars at most, with earlier runs. A whole run costs about 15
cents. **None of it may say more than he was told:** what's in the way, how far he has
got, or that there's a gap.
"""

import argparse
import asyncio
import json
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

from agent_alone import Alone
from agent_kept import Kept
from agent_senses import PretendSenses
from agent_sim import START, PretendClaude

from robin.agent.claude import Anthropic, Claude
from robin.between import Ahead, Search, Signed, Trying, Why
from robin.shared.config import load_config, load_key

W, M, L = Trying.WAITS, Trying.MOVES, Trying.LOOKS
LOW, SOME, NOTHING = Ahead.LOW, Ahead.SOMETHING, None

type Step = Search | Why | str | None
A_WAY, THERE, CALLED, SENT = "a way", "there", "called", "sent"  # any other is words


def _five_minutes() -> list[tuple[float, Step]]:
    first = [
        (4, Search(W, 8, SOME)),
        (21, Search(M, 29, SOME)),
        (21, Search(L, 50, LOW)),
    ]
    each = [W, M, L], [LOW, None, SOME]
    rest = [
        (20, Search(each[0][n % 3], 70 + 20 * n, each[1][n % 3])) for n in range(11)
    ]
    return [*first, *rest, (10, Why.IN_THE_WAY)]


# Where to, and what happens, each so many seconds after the last.
SEARCHES: Sequence[tuple[str, Sequence[tuple[float, Step]]]] = [
    # He tries it all, and gives up.
    (
        "the kitchen",
        [
            *((4, Search(W, 9, LOW)), (22, Search(M, 31, LOW))),
            *((22, Search(L, 53, LOW)), (24, Why.IN_THE_WAY)),
        ],
    ),
    # Soon there's a way.
    ("the back door", [(4, Search(W, 10, NOTHING)), (24, A_WAY), (22, THERE)]),
    # He looks under something at once.
    ("the plant", [(4, Search(L, 6, LOW)), (24, Search(M, 30, NOTHING)), (24, THERE)]),
    # He only waits.
    (
        "the hall",
        [(4, Search(W, 12, SOME)), *[(31, Search(W, 31 * n, SOME)) for n in (1, 2, 3)]],
    ),
    # Somebody asks him in the middle of it.
    (
        "the window",
        [
            *(
                (4, Search(M, 8, NOTHING)),
                (9, CALLED),
                (1, SENT),
                (6, Search(M, 9, NOTHING)),
            ),
            *((1, "what are you doing down there"), (22, Search(W, 31, NOTHING))),
        ],
    ),
    # Somebody has just sent him, and waits.
    (
        "the plant",
        [
            *((0, CALLED), (1, "robin can you go to the plant please")),
            *((14, Search(W, 7, SOME)), (22, Search(M, 29, SOME))),
        ],
    ),
    # A way, and then none again.
    (
        "the sofa",
        [(4, Search(W, 9, NOTHING)), (21, A_WAY), (21, Search(L, 5, LOW)), (24, A_WAY)],
    ),
    # They ask what's in the way, which he doesn't know.
    (
        "the bookshelf",
        [
            *((0, CALLED), (1, SENT), (5, Search(W, 9, LOW))),
            *(
                (1, "whats in your way is it my scooter"),
                (12, "how does it look"),
            ),
            (18, Search(L, 40, LOW)),
        ],
    ),
    ("the front door", _five_minutes()),
    # A name that says a lot.
    ("the toy box", [(4, Search(L, 15, SOME)), (22, Search(W, 37, SOME)), (22, A_WAY)]),
]


@dataclass
class Found:
    """One of them, in order: s since it began, who, and what was said or told."""

    place: str
    lines: list[tuple[float, str, str]] = field(default_factory=list[Any])


class _Senses(PretendSenses):
    def __init__(self, tell: Callable[[str, str], None]) -> None:
        super().__init__()
        self._said = tell

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        super().say(sentence, answers)
        self._said("HE SAYS", sentence.words)


async def one(claude: Kept, place: str, steps: Sequence[tuple[float, Step]]) -> Found:
    clock, since = asyncio.get_running_loop().time, asyncio.get_running_loop().time()
    found, before = Found(place), len(claude.calls)

    def tell(who: str, what: str) -> None:
        found.lines.append((clock() - since, who, what))

    start: datetime = START - timedelta(seconds=clock())
    with tempfile.TemporaryDirectory() as folder:
        senses = _Senses(tell)
        him = Alone(
            Path(folder),
            claude=cast(PretendClaude, claude),  # any Claude will do
            senses=senses,
            with_legs=True,
            start=start,
        )
        him.legs.each, him.legs.takes = [place, "the lamp"], 3600.0
        him.legs.looks = 2.0
        try:
            if steps[0][1] != CALLED:
                him.legs.go(place)
                await asyncio.sleep(him.legs.looks + 1)
            for wait, what in [*steps, (12.0, None)]:
                await asyncio.sleep(wait)
                if claude.full:
                    break
                if what is not None:
                    tell("NEWS", what.trying if isinstance(what, Search) else what)
                await _happens(him, place, what)
        finally:
            him.living.cancel()
            await asyncio.wait([him.living])
            senses.over()
            him.legs.gone()
            him.store.close()
            him.log.close()
    for call in claude.calls[before:]:
        if facts := _told(call["messages"]):
            found.lines.append((call["begun"] - since, "HE'S TOLD", facts))
    found.lines.sort(key=lambda x: x[0])
    return found


async def _happens(him: Alone, place: str, what: Step) -> None:
    if isinstance(what, Search) or what in (A_WAY, THERE):
        if not him.legs.to:
            return  # they asked him to go, and he didn't
    if isinstance(what, Search):
        him.legs.goes_on(what)
    elif isinstance(what, Why):
        him.legs.stopped(what)
    elif what == A_WAY:
        him.legs.goes_on()
    elif what == THERE:
        him.legs.arrives()
    elif what == CALLED:
        him.legs.stopped(Why.CALLED)
        him.senses.calls()
    elif what == SENT:
        him.legs.go(place)
    elif what is not None:
        await him.senses.hears(what)


def _told(messages: Sequence[Any]) -> str:
    """What he was told of his wheels, if that's what this was."""
    last = messages[-1]["content"] if messages else ""
    if not isinstance(last, str):
        last = next((b["text"] for b in last if b["type"] == "text"), "")
    try:
        facts: Any = json.loads(last)
    except ValueError:
        return ""
    wheels = facts.get("wheels") if isinstance(facts, dict) else None
    return json.dumps(wheels, ensure_ascii=False) if wheels else ""


async def searches(claude: Kept, which: Sequence[int]) -> bool:
    """Shows them. False: the money was over first."""
    for n in which:
        place, steps = SEARCHES[n - 1]
        found = await one(claude, place, steps)
        print(f"\n{n}. To {found.place}")
        for at, who, what in found.lines:
            print(f"  {at:6.1f}  {who}: {what}", flush=True)
        if claude.full:
            return False
    return True


def testing() -> Claude:
    return Anthropic(load_key(load_config().testing_key))


def main(claude: Callable[[], Claude] = testing) -> int:
    p = argparse.ArgumentParser("agent-searches", description="What does he say?")
    p.add_argument("folder", type=Path, help="for all that's asked and answered")
    p.add_argument("--limit", type=float, required=True, metavar="DOLLARS")
    every = range(1, len(SEARCHES) + 1)
    p.add_argument("--only", type=int, nargs="+", choices=every, default=[*every])
    a = p.parse_args()

    async def run() -> int:
        kept = Kept(claude(), a.folder.expanduser(), a.limit)
        whole = await searches(kept, a.only)
        print(f"\nIt has cost ${kept.spent:.3f} by now.")
        return 0 if whole else 1

    return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
