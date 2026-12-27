"""How long do people wait for him? `agent/README.md`, "Delay".

    pixi run agent-clock --stand-in             # one session, with every Claude
    pixi run agent-clock --minds sonnet-5.6     # only this one
    pixi run agent-clock --report               # what all the sessions say together

It's the real program, talking to the real Claude, a turn at a time. Each session has,
for each Claude, one conversation of 30 turns, two of 8 and six of 1, all mixed up, so
that a slow hour doesn't count against one of them. The same words are said to each.

Only times and costs are kept, with the commit, in `times.jsonl` beside the judge's
store. It won't start from a tree with changes in it, because then nobody could say what
was timed.
"""

import argparse
import asyncio
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from robin.agent import main as his
from robin.agent.check import Stop
from robin.agent.claude import Anthropic, Claude
from robin.agent.config import BadConfig, load_config, load_key
from robin.agent.judge.him import Silent
from robin.agent.judge.paid import Part, Shelf
from robin.agent.log import Event
from robin.agent.mind import Ended, Then
from robin.agent.models import MINDS, Model
from robin.agent.private import Home, Refused, load
from robin.agent.prompts import ROOT, STAND_IN
from robin.agent.store import HOME

LIMIT = 1.0  # dollars, for a session
WARM = 3.0  # s between waking him and the first words, as people take
PAUSE = 1.0  # s after each answer
DAY = datetime(2026, 5, 4, 16, 30).astimezone()  # the hour that he's told, always
TURN = {"sonnet-5.6": 0.004, "opus-5.6": 0.008, "sonnet-5.5": 0.004, "haiku-5.5": 0.001}

LONG = (
    "Hello! What are you up to?",
    "What do snails eat?",
    "Do they have teeth?",
    "How many?",
    "That's a lot. What else has loads of teeth?",
    "I went to the beach at the weekend.",
    "We found a crab, but it ran away.",
    "Why do crabs walk sideways?",
    "Can you walk sideways?",
    "What's 17 times 24?",
    "And what's half of that?",
    "Tell me something about the moon.",
    "How far away is it?",
    "Could you drive there?",
    "What would we need to take?",
    "You forgot sandwiches.",
    "What's your favourite sandwich?",
    "I like cheese and pickle.",
    "Why do onions make you cry?",
    "Do you ever cry?",
    "What's a good name for a goldfish?",
    "I don't like that one. Another?",
    "What rhymes with purple?",
    "Can you make up a short poem about a goldfish?",
    "Now make it funnier.",
    "What's the tallest building in the world?",
    "How long would it take to climb the stairs?",
    "I'd have to stop for a rest.",
    "What should I do this afternoon? It's raining.",
    "Good idea. Thank you!",
)
MIDDLING = (
    (
        "Can you help me with my homework?",
        "It's about the Romans. What did they eat?",
        "Did they have pizza?",
        "What did children do all day?",
        "Did girls go to school?",
        "How do we know all this?",
        "What's the best thing to put in my first sentence?",
        "All right, I'll try that.",
    ),
    (
        "I'm bored.",
        "I've played with everything already.",
        "Outside is wet.",
        "Do you know any riddles?",
        "I give up. What's the answer?",
        "That was easy. A harder one!",
        "Is it a shadow?",
        "Let's play twenty questions. You think of something.",
    ),
)
SHORT = (
    "What's the capital of Peru?",
    "Why is the sky blue?",
    "Tell me a joke.",
    "Is a tomato a fruit?",
    "My hamster died this morning.",
    "How do aeroplanes stay up?",
)
CONVERSATIONS = (LONG, *MIDDLING, *((x,) for x in SHORT))
PER_SESSION = sum(map(len, CONVERSATIONS))


@dataclass(frozen=True)
class Timed:
    """One turn. Never a word of it."""

    session: str  # when it began
    commit: str
    folder: str  # "stand-in" or "private"
    mind: str
    turns: int  # in that conversation
    turn: int  # this one, from 1
    ended: str
    whole: float | None  # s to having his first whole sentence
    first: float | None  # s to having one that has passed the check
    cost: float  # dollars, with its checks
    said: int | None = None  # sentences. None: from before these two were kept
    late: int | None = None  # and those he lost because their check was too slow


def commit(root: Path = ROOT) -> str | None:
    """What's being timed. None: the tree has changes in it, so nobody could say."""

    def git(*args: str) -> str:
        how = ["git", "-C", str(root), *args]
        return subprocess.run(how, capture_output=True, text=True, check=True).stdout

    return None if git("status", "--porcelain").strip() else git("rev-parse", "HEAD")


LATE = 500  # at most 1 sentence in this many may be lost because its check is slow
NO_MONEY = Ended.CAP.name.lower()  # as the log writes it
_LATE = f" {Event.STOPPED} rule={Stop.LATE} "
_TURN = re.compile(
    r" turn number=\d+ ended=(\w+) whole=(\S+) first=(\S+) sentences=(\d+) "
    r"cost=(\S+)$"
)


class Turn(NamedTuple):
    ended: str
    whole: float | None
    first: float | None
    cost: float
    said: int
    late: int


def turns_in(log: Iterable[str]) -> list[Turn]:
    """What stopped a sentence is noted before the turn that it was in."""
    turns, late = list[Turn](), 0
    for x in log:
        late += _LATE in x
        if m := _TURN.search(x):
            whole, first = _seconds(m[2]), _seconds(m[3])
            turns.append(Turn(m[1], whole, first, float(m[5]), int(m[4]), late))
            late = 0
    return turns


def _seconds(text: str) -> float | None:
    return None if text == "None" else float(text)


async def converse(
    home: Home,
    claude: Claude,
    model: Model,
    lines: Sequence[str],
    cap: float,
    paid: Callable[[float], None],
    warm: float = WARM,
    pause: float = PAUSE,
) -> list[Turn]:
    """One conversation, turn by turn. `paid` is told what all of it cost, the warming
    and the second looks too, even if it breaks."""
    clock = asyncio.get_running_loop().time
    began = clock()
    with tempfile.TemporaryDirectory() as folder:
        mind, _, store, log = his.build(
            home,
            claude,
            Path(folder),
            lambda: DAY + timedelta(seconds=clock() - began),
            cap=cap,
            mouth=Silent(),
            model=model,
        )
        try:
            await mind.wake()
            await asyncio.sleep(warm)
            for words in lines:
                if await mind.hear(words) is Then.OVER:
                    break
                await asyncio.sleep(pause)
        finally:
            try:
                await mind.close()
            finally:
                paid(store.spent(""))
                log.close()
                store.close()
        return turns_in((Path(folder) / "agent.log").read_text().splitlines())


async def session(
    minds: Sequence[str],
    home: Home,
    claude: Claude,
    now: Callable[[], datetime],
    about: Mapping[str, str],  # the commit and the folder
    keep: Path,
    shelf: Shelf,
    limit: float,
    say: Callable[[str], None] = print,
    warm: float = WARM,
    pause: float = PAUSE,
) -> bool:
    """Was all of it done?"""
    began = now()
    mixed = [(name, lines) for name in minds for lines in CONVERSATIONS]
    random.Random(began.isoformat()).shuffle(mixed)
    spent = 0.0

    def paid(dollars: float) -> None:
        nonlocal spent
        spent += dollars
        shelf.settle(booked, dollars)

    for name, lines in mixed:
        if spent + len(lines) * TURN[name] > limit:
            say(f"Stopped: the next conversation could go over ${limit:.2f}.")
            return False
        room = limit - spent
        # Booked at the most it can be, in case this program is killed.
        booked = shelf.spend(now(), Part.CLOCK, room)
        turns = await converse(
            home, claude, MINDS[name], lines, room, paid, warm, pause
        )
        # His purse holds the worst case of a turn, so near the limit he can refuse one.
        # That's about the money, and says nothing about how quick this Claude is.
        whole_of_it = all(t.ended != NO_MONEY for t in turns)
        turns = [t for t in turns if t.ended != NO_MONEY]
        when = began.isoformat(timespec="seconds")
        with os.fdopen(
            os.open(keep, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a"
        ) as f:
            for i, t in enumerate(turns, 1):
                one = Timed(
                    when, about["commit"], about["folder"], name, len(lines), i, *t
                )
                f.write(json.dumps(asdict(one)) + "\n")
        if not whole_of_it:
            say(f"Stopped: another turn could go over ${limit:.2f}.")
            return False
    say(f"It cost ${spent:.2f}.")
    return True


def percentile(times: Sequence[float | None], part: float) -> float:
    """The time that this part of them took or less. One that never came is the longest
    of all, and isn't left out: that would make a slow Claude look quick."""
    if not times:
        return float("nan")
    ordered = sorted(float("inf") if t is None else t for t in times)
    # The first with at least that part of them at or below it.
    return ordered[max(0, -int(-part * len(ordered) // 1) - 1)]


def summary(timed: Sequence[Timed]) -> list[str]:
    lines: list[str] = []
    sessions = sorted({t.session for t in timed})
    lines.append(f"{len(sessions)} sessions: {', '.join(sessions)}")
    commits = sorted({(t.commit[:7], t.folder) for t in timed})
    lines.append(f"timed: {', '.join(f'{c} ({f})' for c, f in commits)}")

    def row(name: str, some: Sequence[Timed]) -> str:
        whole, first = [t.whole for t in some], [t.first for t in some]
        return (
            f"  {name:22} {len(some):4}  "
            f"{percentile(whole, 0.5):5.2f} {percentile(whole, 0.95):6.2f}  "
            f"{percentile(first, 0.5):5.2f} {percentile(first, 0.95):6.2f}  "
            f"{sum(t.first is None for t in some):4}  "
            f"{100 * sum(t.cost for t in some) / len(some):.2f}"
        )

    head = "turns  whole: half, 19 in 20  checked: half, 19 in 20  none  cents a turn"
    for name in [m for m in MINDS if any(t.mind == m for t in timed)]:
        his = [t for t in timed if t.mind == name]
        lines += [f"{name}: {head}", row("all", his)]
        for n in sorted({t.turns for t in his}):
            lines.append(row(f"conversations of {n}", [t for t in his if t.turns == n]))
        for s in sorted({t.session for t in his}):
            lines.append(row(f"at {s[5:16]}", [t for t in his if t.session == s]))
    return [*lines, *lost(timed)]


def lost(timed: Sequence[Timed]) -> list[str]:
    """The check is the same whichever Claude he is, so it's counted once for all."""
    counted = [(t.said, t.late) for t in timed if None not in (t.said, t.late)]
    late = sum(x or 0 for _, x in counted)
    judged = late + sum(x or 0 for x, _ in counted)
    lines = [
        f"Lost because the check was too slow: {late} of {judged} sentences. "
        f"More than 1 in {LATE} is too many"
    ]
    if before := len(timed) - len(counted):
        lines.append(f"  Nobody counted them in {before} turns, timed before order 34")
    return lines


def read(keep: Path) -> list[Timed]:
    if not keep.exists():
        return []
    return [Timed(**json.loads(x)) for x in keep.read_text().splitlines()]


def main() -> None:
    p = argparse.ArgumentParser(description="Times him, turn by turn.")
    p.add_argument("--stand-in", action="store_true", help="the invented household")
    p.add_argument(
        "--minds", default=",".join(MINDS), help="which Claudes, with commas between"
    )
    p.add_argument("--limit", type=float, default=LIMIT, metavar="DOLLARS")
    p.add_argument("--report", action="store_true", help="only read what there is")
    p.add_argument("--commit", help="with --report: only what was timed at this one")
    a = p.parse_args()
    folder = HOME.expanduser() / "judge"
    keep = folder / "times.jsonl"
    if a.report:
        timed = [t for t in read(keep) if t.commit.startswith(a.commit or "")]
        print("\n".join(summary(timed)))
        return
    minds = a.minds.split(",")
    if unknown := set(minds) - set(MINDS):
        p.error(f"there's no {', '.join(sorted(unknown))}. {', '.join(MINDS)}")
    now_at = commit()
    if now_at is None:
        sys.exit("There are changes here. Time him from a clean, committed worktree")
    should = PER_SESSION * sum(TURN[m] for m in minds)
    print(f"This should cost about ${should:.2f}.")
    if should > a.limit:
        sys.exit(f"That's over the limit of ${a.limit:.2f}, so it hasn't started.")
    try:
        config = load_config()
        home = load(STAND_IN if a.stand_in else config.folder)
        claude = Anthropic(load_key(config.testing_key))
    except (BadConfig, Refused) as e:
        sys.exit(f"He can't be timed: {type(e).__name__}. pixi run agent-folder says")
    about = {
        "commit": now_at.strip(),
        "folder": "stand-in" if a.stand_in else "private",
    }
    shelf = Shelf(folder)
    began = his.now().isoformat(timespec="seconds")
    try:
        done = asyncio.run(
            session(minds, home, claude, his.now, about, keep, shelf, a.limit)
        )
    finally:
        shelf.close()
    print("\n".join(summary([t for t in read(keep) if t.session >= began])))
    sys.exit(0 if done else 1)


if __name__ == "__main__":
    main()
