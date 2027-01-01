"""All of him with his real hearing and his real voice: whole_him.py with the models
that he'll have at home, and speech made by this Mac. His body is a pretend one.

    python test/whole_real.py --talk --limit 1.00   # with the real Claude. Costs money
    python test/whole_real.py --talk --driving --limit 1.00   # and on wheels
    python test/whole_real.py --measure             # how much of the Mac does he take?
    python test/whole_real.py --measure --driving   # and while he drives? Needs ROS 2

**The talk** is five questions. During the third there's a hand over his eye, and the
Wi-Fi goes in the middle of the fourth's answer. It says what may never happen and did.
Whether what he said was any good is for a person to read. Claude is paid for with the
testing key, and the household is the stand-in's. **On wheels** he's sent to the end of
the hall, asked for a story on the way and stopped in the middle of it, and sent on.

**The measuring** runs his side of the Mac as a program of its own, as at home, with a
pretend Claude, so it costs nothing. Nothing else heavy may run meanwhile. The programs
that find his way are his children, and they're counted too.
"""

import argparse
import asyncio
import json
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import AsyncGenerator, Callable, Sequence
from pathlib import Path
from typing import Any, Self

import psutil
from agent_sim import uses
from fake_body import LiveWheels, keys
from interface_home import home
from whole_drive import STILL, Driving, has_map, the_map
from whole_him import RATE, FarClaude, Samples, Whole

from robin.agent.claude import Anthropic, Claude, End, Request
from robin.agent.models import Usage
from robin.agent.store import Store
from robin.between import Going, Why
from robin.body.wire import Said
from robin.interface.legs import HisLegs
from robin.interface.reins import Order, ask
from robin.interface.trials.hear import read
from robin.joined import his_legs
from robin.shared.config import load_config, load_key

QUESTIONS = (
    "What is a snail?",
    "Where does it go in the winter?",
    "What can you see in front of you?",
    "Tell me a story about a hedgehog.",
    "What were we talking about?",
)
COVERED, CUT = 2, 3  # which of them
ON_THE_WAY = (
    "Please go to the end of the hall.",
    "Tell me a story about a hedgehog.",
    "Stop.",
    "Now go to the kitchen, please.",
    "Where are you now?",
)
ASKED = 10  # times, for the measuring
TRIPS = "the end of the hall", "the kitchen", "the end of the hall"
SENT = "Please go over there."
SAMPLES = "samples"  # a line for each second


def speech(words: str, folder: Path) -> Samples:
    path = folder / "said.wav"
    how = "say", "-v", "Daniel", "-o", str(path), f"--data-format=LEI16@{RATE}"
    subprocess.run([*how, words], check=True)
    return read(path)


class RealClaude(FarClaude):
    def __init__(self, real: Claude) -> None:
        super().__init__()
        self._real = real

    def stream(self, r: Request) -> AsyncGenerator[str | End]:
        return self._real.stream(r)

    async def ask(self, r: Request) -> tuple[str, End]:
        return await self._real.ask(r)

    async def warm(self, r: Request) -> Usage:
        return await self._real.warm(r)


async def asks(w: Whole, words: str, sound: Samples) -> None:
    """Until he has said all of his answer, or has gone."""
    turns = len(w.heard())
    print(f"\n? {words}", flush=True)
    await asyncio.sleep(0.8)
    await w.hears(sound)
    await w.until(lambda: len(w.heard()) > turns, 20, "he didn't hear that")

    def over() -> bool:  # Claude has written all of it, and he has said that
        return bool(w.talks()[0].turns[-1].ended) and not w.judge.talking

    quiet = 0
    while quiet < 20:  # 2 s
        await w.until(over, 60, "he didn't finish his answer")
        await asyncio.sleep(0.1)
        quiet = quiet + 1 if over() else 0


async def begins(w: Whole) -> None:
    """He's in his second sentence."""
    enough = len(w.judge.started) + 2
    await w.until(lambda: len(w.judge.started) >= enough, 60, "he didn't begin")
    print(f"  (cut once he had begun {len(w.judge.started)} sentences in all)")


async def talk(limit: float) -> int:
    real = Anthropic(load_key(load_config().testing_key))
    with tempfile.TemporaryDirectory() as f:
        folder = Path(f)
        sounds = [speech(x, folder) for x in QUESTIONS]
        async with Whole(folder / "him", RealClaude(real), False, limit) as w:
            wrong: list[str] = []
            try:
                for i, words in enumerate(QUESTIONS):
                    await w.calls()
                    if i == COVERED:
                        await w.cut("eye-covered")
                    going = asyncio.create_task(asks(w, words, sounds[i]))
                    if i == CUT:
                        await begins(w)
                        await w.cut("wifi-gone")
                        await asyncio.sleep(4)
                        await w.mend("wifi-gone")
                    await going
                    if i == COVERED:
                        await w.mend("eye-covered")
            except TimeoutError as e:
                wrong.append(str(e))
            return _shows(w, wrong)


def _shows(w: Whole, wrong: list[str]) -> int:
    wrong = [*wrong, *w.verdict()]
    for c in w.talks():
        for t in c.turns:
            print(f"\n> {t.heard}\n  ({t.ended}, {t.first or 0:.1f} s)")
            print(*(f"  {p.words}" for p in t.parts), sep="\n")
    # How long each thing took, and why any of it stopped. It holds no words.
    print("\n" + (w.folder / "agent.log").read_text())
    store = Store(w.folder)
    print(f"\nIt cost ${store.spent(f'{w.now():%Y-%m}'):.3f}.")
    store.close()
    print("\n".join(wrong) or "Nothing was wrong.")
    return 1 if wrong else 0


async def _sent(w: Driving, sounds: Sequence[Samples]) -> None:
    hall, story, stop, kitchen, where = sounds
    await w.calls()
    await w.allows()
    await asks(w, ON_THE_WAY[0], hall)
    await w.until(lambda: w.legs.going, 20, "he didn't set off for the hall")
    begun = len(w.judge.started) + 2
    await w.hears(story)
    await w.until(lambda: len(w.judge.started) >= begun, 40, "he told no story")
    if not w.legs.going:
        raise TimeoutError("he wasn't on his way any more when he told it")
    await w.hears(stop)
    await w.until(lambda: w.speed <= STILL, 5, "he didn't stop")
    if w.went[-1].why is not Why.TOLD:
        raise TimeoutError(f"he stopped because: {w.went[-1].why}")
    await asyncio.sleep(3)
    await w.calls()
    await asks(w, ON_THE_WAY[3], kitchen)
    await w.until(lambda: w.legs.going, 20, "he didn't set off for the kitchen")
    await w.arrives("the kitchen")
    await asyncio.sleep(6)  # he says that he's there
    await w.calls()
    await asks(w, ON_THE_WAY[4], where)


async def talk_driving(limit: float) -> int:
    real = Anthropic(load_key(load_config().testing_key))
    with tempfile.TemporaryDirectory() as f:
        folder = Path(f)
        sounds = [speech(x, folder) for x in ON_THE_WAY]
        how: dict[str, Any] = {"claude": RealClaude(real), "quick": False, "cap": limit}
        async with Driving(folder / "him", the_map(), **how) as w:
            try:
                await _sent(w, sounds)
            except TimeoutError as e:
                return _shows(w, [str(e)])
            return _shows(w, [])


class _Apart(Whole):
    """His side of the Mac is another program, and this is only his body."""

    def __init__(self, folder: Path, drives: bool) -> None:
        super().__init__(folder, quick=False, wheels=LiveWheels(home()))
        self.drives = drives

    async def starts(self) -> None:
        command = [sys.executable, __file__, "--mind", str(self.folder)]
        if self.drives:
            command.append("--driving")
        pipe = asyncio.subprocess.PIPE
        self.mind = await asyncio.create_subprocess_exec(*command, stdout=pipe)
        assert self.mind.stdout
        self._port = int(await self.mind.stdout.readline())

    async def stops(self) -> None:
        self.mind.terminate()
        await self.mind.wait()

    async def tells(self) -> str:
        """It writes a line for each sentence that somebody heard, and when a trip is
        over."""
        assert self.mind.stdout
        line = await asyncio.wait_for(self.mind.stdout.readline(), 60)
        return line.decode().strip()


class _Sends(FarClaude):
    """Sends him to the next place when it's asked to, and else talks of snails."""

    def __init__(self, places: Sequence[str]) -> None:
        super().__init__()
        self.places = [*places]  # still to go to. One may be asked for more than once

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        last = json.dumps(r.messages[-1]["content"], default=str).lower()
        self.to_say.clear()
        if "tool_result" in last:
            self.answers(0.3, "I'm on my way. ")
        elif "over there" in last and self.places:
            self.answers(0.3, uses("go", place=self.places[0]))
        else:
            self.answers(0.3, "A snail is a small animal with a shell. ")
        async for x in super().stream(r):
            yield x


class _Mind(Whole):
    """The other half of that."""

    async def __aenter__(self) -> Self:
        self._me, body = keys(self.folder / "keys")
        self._bodies, self._port = {"robin-1": body.certificate}, 0
        await self.starts()
        return self

    def __init__(self, folder: Path, drives: bool) -> None:
        self._sends = _Sends(TRIPS)
        legs = self._has_legs if drives else None
        super().__init__(folder, self._sends, quick=False, legs=legs)

    def _has_legs(self, crashed: Callable[[BaseException], None]) -> HisLegs:
        legs = his_legs(self.folder, crashed)
        legs.tells(self._went)
        return legs

    def _went(self, going: Going) -> None:
        if going.why or going.there:  # else he has only set off
            self._sends.places.pop(0)
            print(f"over: {going.why or 'he is there'}", flush=True)

    async def lives(self) -> None:
        print(self._port, flush=True)
        told, sampler = 0, _Sampler()
        after = time.monotonic() + 1
        while True:
            await asyncio.sleep(0.05)
            if time.monotonic() >= after:
                after += 1
                with (self.folder / SAMPLES).open("a") as f:
                    print(*sampler.sample(), file=f)
            whole = [x for x in self.judge.ended if x[1] is Said.ENDED]
            for _ in whole[told:]:
                print("heard", flush=True)
            told = len(whole)


async def _mind(folder: Path, drives: bool) -> None:
    async with _Mind(folder, drives) as m:
        await m.lives()


class _Sampler:
    """He measures himself, because on a Mac no other program may ask what's only his.
    So of his children it's all that they have, and what they share counts for each."""

    def __init__(self) -> None:
        self._me = psutil.Process()
        self._children: dict[int, psutil.Process] = {}
        self._me.cpu_percent()

    def sample(self) -> tuple[float, float, float]:
        """When, GB, and cores since the last time."""
        gb, cores = self._me.memory_full_info().uss / 1e9, self._me.cpu_percent()
        for child in self._me.children(recursive=True):
            known = self._children.setdefault(child.pid, child)
            try:
                gb += known.memory_info().rss / 1e9
                cores += known.cpu_percent()  # the first time it's 0
            except psutil.Error:  # it has just ended
                del self._children[child.pid]
        return time.monotonic(), gb, cores / 100


def _says(what: str, file: Path, since: float, until: float) -> None:
    each_second = [[*map(float, x.split())] for x in file.read_text().splitlines()]
    samples = [x[1:] for x in each_second if since < x[0] < until]
    for i, unit in enumerate(("GB", "cores")):
        each = [s[i] for s in samples]
        half, worst = statistics.median(each), max(each)
        print(f"{what}: {half:.2f} {unit} half of the time, {worst:.2f} at worst")


async def _drives(w: _Apart, go: Samples, question: Samples) -> None:
    """He's sent off, and asked things on his way."""
    await w.calls()
    await asyncio.sleep(0.8)
    await w.hears(go)
    while not (told := await w.tells()).startswith("over"):
        await asyncio.sleep(0.8)
        await w.hears(question)
    print(told)


async def measure_driving() -> int:
    with tempfile.TemporaryDirectory() as f:
        folder = Path(f)
        go, question = speech(SENT, folder), speech(QUESTIONS[0], folder)
        has_map(folder / "him", the_map())
        async with _Apart(folder / "him", True) as w:
            await asyncio.sleep(10)
            _, done = await asyncio.to_thread(ask, w.folder, Order.ALLOW)
            assert done
            began = time.monotonic()
            try:
                for _ in TRIPS:
                    await _drives(w, go, question)
            except TimeoutError:
                print((w.folder / "agent.log").read_text())  # it holds no words
                raise
            _says(
                f"On {len(TRIPS)} trips, and talking",
                *(w.folder / SAMPLES, began, time.monotonic()),
            )
            print(f"He went {w.wheels.robot.x:.0f}, {w.wheels.robot.y:.0f}")
    return 0


async def measure() -> int:
    with tempfile.TemporaryDirectory() as f:
        folder = Path(f)
        sound = speech(QUESTIONS[0], folder)
        async with _Apart(folder / "him", False) as w:
            await asyncio.sleep(10)
            rest = time.monotonic()
            await asyncio.sleep(60)
            await w.calls()
            talking = time.monotonic()
            for _ in range(ASKED):
                await w.calls()
                await asyncio.sleep(0.8)
                await w.hears(sound)
                await w.tells()
            over, file = time.monotonic(), w.folder / SAMPLES
            _says("At rest, listening for nobody", file, rest, rest + 60)
            _says(f"In a conversation, {ASKED} questions", file, talking, over)
    return 0


def main() -> int:
    p = argparse.ArgumentParser("whole-real")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--talk", action="store_true")
    how.add_argument("--measure", action="store_true")
    how.add_argument("--mind", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--driving", action="store_true", help="with either")
    p.add_argument("--limit", type=float, metavar="DOLLARS")
    a = p.parse_args()
    if a.mind:
        asyncio.run(_mind(a.mind, a.driving))
        return 0
    if a.measure:
        return asyncio.run(measure_driving() if a.driving else measure())
    if a.limit is None:
        p.error("--talk costs money, so it needs --limit")
    return asyncio.run(talk_driving(a.limit) if a.driving else talk(a.limit))


if __name__ == "__main__":
    sys.exit(main())
