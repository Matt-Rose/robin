"""How long do people wait for him? All of him as `agent-live` starts him, in real time:
his real ears and voice, on recordings from `pixi run interface-made-up`, and a pretend
body. He's made from the stand-in, in a folder that's thrown away.

    pixi run agent-delay FOLDER                     # with a pretend Claude, so only the
                                                    # rest is real. Costs nothing
    pixi run agent-delay FOLDER --real --limit 3 --keep THERE
                                                    # with the real one, by the testing
                                                    # key. All that's in THERE may cost
                                                    # $3 at most, with earlier runs

What isn't in it: the network to his body, and his real microphone and speaker. What's
counted is from the end of somebody's words, as body/README.md says: to the first sound
of any kind, which may be a "Hmm", and to the first sound of his answer. Beside each it
says how busy the Mac was: how many programs wanted a processor in the last minute. And
how much of the wait its own network was stalled, by pings to the router: stalls.py.
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import statistics
import sys
import tempfile
from collections import Counter
from collections.abc import AsyncGenerator, Callable, Generator, Sequence
from contextlib import aclosing, contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from agent_sim import PretendClaude
from clockwork import START
from interface_body import PretendBody
from interface_ears import Ears
from stalls import Stalls

from robin.agent.aside import at_most
from robin.agent.claude import Anthropic, Claude, End, Request, Unreachable
from robin.agent.meaning import load as load_meaning
from robin.agent.mind import Ended
from robin.agent.models import Usage, cost
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.agent.sight import LARGEST
from robin.agent.store import Store
from robin.between import Trouble
from robin.body.mac import Connected
from robin.body.wire import RATE
from robin.interface.awake import awake
from robin.interface.lines import ready as lines_ready
from robin.interface.real import real_parts
from robin.interface.trials.hear import Recording, ends, read, read_list
from robin.interface.voice import HIS
from robin.interface.voice_models import load_sounds, load_voice
from robin.joined import Him, fixed, run_him
from robin.shared.config import load_config, load_key

BODY = "robin-1"
ANSWER = "That sounds like a very good idea to me. Tell me more about it."
LEAST = 100  # exchanges that say something about 19 in 20
MOST = 3.0  # s, 19 times in 20: agent/README.md, "Delay"
HUM_FIRST = 0.3  # s, at least, from a "Hmm" to his answer
GAP = 1.5  # s of quiet before the next one, or it'd be taken for the rest
TALK = 10  # sentences, and then he's left until he falls asleep, and called again
ASLEEP = 90.0  # s that he has for that


@dataclass(frozen=True)
class Waited:
    any: float | None  # s to the first sound, a "Hmm" perhaps
    his: float | None  # and to that of his answer, as his mind was told
    ended: str
    busy: float = 0  # programs that wanted a processor, over the last minute
    # What the wait is made of, if all of it is known, in s: until Claude is asked, for
    # his first whole sentence, for its check, and until it's heard.
    parts: tuple[float, float, float, float] | None = None
    stalled: float = 0  # s of the wait for his answer that the network was


def show(text: str) -> None:
    print(text, flush=True)


def of(name: str, times: Sequence[float]) -> str:
    cuts = statistics.quantiles(times, n=20, method="inclusive")
    return (
        f"{name}: {statistics.median(times):.2f} s for half, {cuts[-1]:.2f} s or less "
        f"19 times in 20, {max(times):.2f} s at worst, of {len(times)}"
    )


def slow_claude(first: float, check: float) -> PretendClaude:
    """One that takes so long to its first words, and for each check."""
    claude = PretendClaude()
    for _ in range(1000):
        claude.answers(first, ANSWER)
    claude.checks_take = check
    return claude


def _at_most(r: Request) -> float:
    """A picture is written as letters, but isn't counted by them."""
    messages: list[Any] = []
    pictures = 0
    for m in r.messages:
        said = m["content"]
        if not isinstance(said, str):
            pictures += sum(b["type"] == "image" for b in said)
            said = [b for b in said if b["type"] != "image"]
        messages.append({**m, "content": said})
    tokens = LARGEST * pictures
    return at_most(replace(r, messages=messages)) + tokens * r.model.price.stored / 1e6


class Kept:
    """A Claude, with all that's asked and answered written to a file, and a limit on
    what the whole of it costs, however many runs it's from."""

    def __init__(self, claude: Claude, folder: Path, limit: float) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self._claude, self._folder, self._limit = claude, folder, limit
        self._file = folder / "calls.jsonl"
        old = self._file.read_text().splitlines() if self._file.exists() else []
        self.spent = sum(json.loads(x)["dollars"] for x in old)
        self.calls: list[dict[str, Any]] = []  # of this run
        self._held = 0.0

    @contextmanager
    def _call(self, kind: str, r: Request) -> Generator[dict[str, Any]]:
        most = _at_most(r)
        if self.spent + self._held + most > self._limit:
            show(f"No more is asked: ${self.spent:.2f} of ${self._limit:.2f} is spent.")
            raise Unreachable(Trouble.CREDIT, billed=False)
        clock = asyncio.get_running_loop().time
        system = hashlib.sha256(r.system.encode()).hexdigest()[:16]
        (self._folder / f"system-{system}.txt").write_text(r.system)
        one: dict[str, Any] = {"at": datetime.now(UTC).isoformat(), "kind": kind}
        one |= {"begun": clock(), "model": r.model.name, "system": system}
        one |= {"messages": r.messages, "words": "", "dollars": most}  # till it's known
        self._held += most
        try:
            yield one
        except Exception as e:
            one["failed"] = repr(e)
            raise
        finally:
            one["took"] = clock() - one["begun"]
            self._held -= most
            self.spent += one["dollars"]
            self.calls.append(one)
            with self._file.open("a") as f:
                f.write(json.dumps(one, default=str) + "\n")

    def _ends(self, one: dict[str, Any], r: Request, end: End) -> None:
        one |= {"why": end.why, "content": end.content, "usage": asdict(end.usage)}
        one["dollars"] = cost(r.model, end.usage)

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        with self._call("him", r) as one:
            async with aclosing(self._claude.stream(r)) as pieces:
                async for x in pieces:
                    if isinstance(x, End):
                        self._ends(one, r, x)
                    else:
                        now = asyncio.get_running_loop().time()
                        one.setdefault("first", now - one["begun"])
                        one["words"] += x
                    yield x

    async def ask(self, r: Request) -> tuple[str, End]:
        with self._call("ask", r) as one:
            text, end = await self._claude.ask(r)
            one["words"] = text
            self._ends(one, r, end)
            return text, end

    async def warm(self, r: Request) -> Usage:
        with self._call("warm", r) as one:
            usage = await self._claude.warm(r)
            one |= {"usage": asdict(usage), "dollars": cost(r.model, usage)}
            return usage


class Trial:
    def __init__(self, folder: Path, claude: Kept, dollars: float) -> None:
        self._folder, self._claude, self._dollars = folder, claude, dollars
        self._loop = asyncio.get_running_loop()
        self._since = self._loop.time()
        self._calls: asyncio.Queue[Connected] = asyncio.Queue()
        self.body = PretendBody(Ears(), BODY)
        self.stalls = Stalls(self._loop.time)

    def _now(self) -> datetime:
        """In the daytime, whenever this is run, because it's never quiet then."""
        return START + timedelta(seconds=self._loop.time() - self._since)

    async def run(self, folder: Path, todo: Sequence[Recording]) -> list[Waited]:
        home, ready = load(STAND_IN), asyncio.Event()
        names = {x.name: x.sounds for x in home.names}
        voice = partial(load_voice, HIS, load_sounds(names))
        made = lines_ready(fixed(home), names, HIS, self._folder / "lines", voice)
        him = Him(
            *(home, self._claude, self._folder, self._now, self._calls.get, [BODY]),
            lambda crashed: real_parts(home.names, HIS, crashed),
            made,
            meaning=load_meaning(),
        )
        running = asyncio.create_task(run_him(him, cap=self._dollars, ready=ready.set))
        begun = asyncio.create_task(ready.wait())
        await asyncio.wait([running, begun], return_when=asyncio.FIRST_COMPLETED)
        pinging = asyncio.create_task(self.stalls.watch())
        found: list[Waited] = []
        try:
            self._calls.put_nowait(self.body.connected)
            await asyncio.sleep(0.5)
            for n, r in enumerate(todo):
                if running.done():
                    break
                if n and n % TALK == 0:
                    await self._falls_asleep()
                one = await self._one(folder, r)
                found.append(one)
                show(f"  {one}")
                if one.ended == Ended.CAP:
                    break
        finally:
            running.cancel()
            pinging.cancel()
            await asyncio.wait([running, begun, pinging], timeout=30)
        if running.done() and not running.cancelled() and running.result():
            show(f"He stopped: {running.result()}")
        return found

    async def _falls_asleep(self) -> None:
        until = self._loop.time() + ASLEEP
        while self.body.attention.state.name == "AWAKE" and self._loop.time() < until:
            await asyncio.sleep(0.5)

    async def _one(self, folder: Path, r: Recording) -> Waited:
        if self.body.attention.state.name != "AWAKE":
            self.body.call()
            await asyncio.sleep(1)
        asked = len(self._claude.calls)
        before, spoke = self._last()[0], len(self.body.started)
        clip = read(folder / r.file)
        began = self._loop.time()
        over = began + (ends(clip) if r.ends is None else r.ends)
        self.body.play(clip)
        await asyncio.sleep(len(clip) / RATE)
        silent, until = 0.0, self._loop.time() + 40
        while silent < GAP and self._loop.time() < until:
            await asyncio.sleep(0.05)
            number, ended, _ = self._last()
            done = number != before and ended and not self.body.mouth.busy
            silent = silent + 0.05 if done else 0.0
        number, ended, after = self._last()
        starts = [x - over for x in self.body.started[spoke:]]
        busy = os.getloadavg()[0]
        if number == before:
            return Waited(None, None, "not heard", busy)
        his = after if ended in (Ended.ANSWERED, Ended.CUT, Ended.PARTLY) else None
        first = starts[0] if starts else None
        if first is not None and his is not None and first > his - HUM_FIRST:
            first = his  # the pretend body's sound runs a little late, so this is right
        # One that was dropped, because they went on, has no usage. And one that wasn't
        # used may be of the turn before.
        calls = [
            x["begun"]
            for x in self._claude.calls[asked:]
            if x["kind"] == "him" and "usage" in x and x["begun"] >= began
        ]
        parts = self._parts(number, min(calls) - over if calls else None)
        stalled = self.stalls.between(over, over + (his or first or 0))
        return Waited(first, his, str(ended), busy, parts, stalled)

    def _parts(
        self, number: int, asked: float | None
    ) -> tuple[float, float, float, float] | None:
        """From his log. It counts his sound from the end of their words, and the rest
        from when he had them."""
        log = (self._folder / "agent.log").read_text()
        turn = re.search(rf" turn number={number} .*whole=([\d.]+) first=([\d.]+)", log)
        heard = re.search(rf" heard number={number} after=([\d.]+)", log)
        if asked is None or turn is None or heard is None:
            return None
        whole, passed, sound = float(turn[1]), float(turn[2]), float(heard[1])
        return asked, whole, passed - whole, sound - asked - passed

    def _last(self) -> tuple[int, str | None, float | None]:
        """The number of the last turn, how it ended, and s to the answer's sound."""
        store = Store(self._folder)
        try:
            for number, *_ in reversed(store.list()):
                c = store.read(number)
                if c is not None and c.turns:
                    turn = c.turns[-1]
                    return turn.number, turn.ended, turn.first
            return 0, None, None
        finally:
            store.close()


PARTS = (
    "Until Claude is asked",
    "Claude's first whole sentence",
    "Its check",
    "Until it's heard",
)


async def measure(folder: Path, most: int, claude: Kept, dollars: float) -> int:
    listed, _ = read_list(folder)
    todo = listed[:: max(1, len(listed) // most)][:most]
    with tempfile.TemporaryDirectory() as scratch:
        trial = Trial(Path(scratch), claude, dollars)
        found = await trial.run(folder, todo)
    show(", ".join(f"{n} {how}" for how, n in Counter(x.ended for x in found).items()))
    his = [x.his for x in found if x.his is not None]
    sounds = [x.any for x in found if x.any is not None and x.his is not None]
    if len(his) < 2:
        show("He answered too few to say anything.")
        return 1
    show(of("To the first sound of his answer", his))
    show(of('To any sound, "Hmm" included', sounds))
    if given_up := sum(x.ended == Ended.SLOW for x in found):
        show(
            f"  Not in those: {given_up} that he gave up, because Claude was too slow."
        )
    show(str(trial.stalls))
    clear = [x.his for x in found if x.his is not None and not x.stalled]
    if len(his) > len(clear) > 1:
        show("  " + of("His answer, with no stall in the wait", clear))
    known = [x.parts for x in found if x.parts is not None]
    if len(known) > 1:
        for name, times in zip(PARTS, zip(*known, strict=True), strict=True):
            show("  " + of(name, times))
        show("  " + of("The interface's own part", [x[0] + x[3] for x in known]))
        show("  " + of("Claude and the check", [x[1] + x[2] for x in known]))
    busy = [x.busy for x in found]
    show(f"The Mac: {min(busy):.1f} to {max(busy):.1f} busy, of {os.cpu_count()}.")
    show(f"It cost ${sum(x['dollars'] for x in claude.calls):.2f} at most.")
    if len(his) < LEAST:
        show(f"That's fewer than the {LEAST} that say something.")
        return 1
    cuts = statistics.quantiles(his, n=20, method="inclusive")
    return 0 if cuts[-1] <= MOST else 1


def testing() -> Claude:
    return Anthropic(load_key(load_config().testing_key))


def main(claude: Callable[[], Claude] = testing) -> int:
    p = argparse.ArgumentParser("agent-delay", description="How long is the wait?")
    p.add_argument("folder", type=Path, help="recordings from interface-made-up")
    p.add_argument("--most", type=int, default=120, help="how many of those")
    p.add_argument("--real", action="store_true", help="the real Claude. Costs money")
    p.add_argument("--limit", type=float, default=1.0, metavar="DOLLARS")
    p.add_argument("--keep", type=Path, metavar="FOLDER", help="for the answers")
    p.add_argument("--first", type=float, default=1.0, help="s, of the pretend Claude")
    p.add_argument("--check", type=float, default=0.6, help="s, for its checks")
    a = p.parse_args()
    if a.real and a.keep is None:
        p.error("--keep says where its answers go, so that nothing is bought twice")

    async def run() -> int:
        which = claude() if a.real else slow_claude(a.first, a.check)
        with tempfile.TemporaryDirectory() as scratch:
            keep = a.keep.expanduser() if a.real else Path(scratch)
            kept = Kept(which, keep, a.limit)
            return await measure(a.folder.expanduser(), a.most, kept, a.limit)

    with awake():
        return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
