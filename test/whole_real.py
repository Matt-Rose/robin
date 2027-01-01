"""All of him with his real hearing and his real voice: whole_him.py with the models
that he'll have at home, and speech made by this Mac. His body is a pretend one.

    python test/whole_real.py --talk --limit 1.00   # with the real Claude. Costs money
    python test/whole_real.py --measure             # how much of the Mac does he take?

**The talk** is five questions. During the third there's a hand over his eye, and the
Wi-Fi goes in the middle of the fourth's answer. It says what may never happen and did.
Whether what he said was any good is for a person to read. Claude is paid for with the
testing key, and the household is the stand-in's.

**The measuring** runs his side of the Mac as a program of its own, as at home, with a
pretend Claude, so it costs nothing. Nothing else heavy may run meanwhile.
"""

import argparse
import asyncio
import statistics
import subprocess
import sys
import tempfile
from collections.abc import AsyncGenerator, Sequence
from pathlib import Path
from typing import Self

import psutil
from fake_body import keys
from whole_him import RATE, FarClaude, Samples, Whole

from robin.agent.claude import Anthropic, Claude, End, Request
from robin.agent.models import Usage
from robin.agent.store import Store
from robin.body.wire import Said
from robin.interface.trials.hear import read
from robin.shared.config import load_config, load_key

QUESTIONS = (
    "What is a snail?",
    "Where does it go in the winter?",
    "What can you see in front of you?",
    "Tell me a story about a hedgehog.",
    "What were we talking about?",
)
COVERED, CUT = 2, 3  # which of them
ASKED = 10  # times, for the measuring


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
            wrong += w.verdict()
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


class _Apart(Whole):
    """His side of the Mac is another program, and this is only his body."""

    async def starts(self) -> None:
        command = sys.executable, __file__, "--mind", str(self.folder)
        pipe = asyncio.subprocess.PIPE
        self.mind = await asyncio.create_subprocess_exec(*command, stdout=pipe)
        assert self.mind.stdout
        self._port = int(await self.mind.stdout.readline())

    async def stops(self) -> None:
        self.mind.terminate()
        await self.mind.wait()

    async def answered(self) -> None:
        """It writes a line for each sentence that was heard."""
        assert self.mind.stdout
        await asyncio.wait_for(self.mind.stdout.readline(), 30)


class _Mind(Whole):
    """The other half of that."""

    async def __aenter__(self) -> Self:
        self._me, body = keys(self.folder / "keys")
        self._bodies, self._port = {"robin-1": body.certificate}, 0
        await self.starts()
        return self

    async def lives(self) -> None:
        print(self._port, flush=True)
        for _ in range(ASKED * 2):
            self.claude.answers(0.3, "A snail is a small animal with a shell. ")
        told = 0
        while True:
            await asyncio.sleep(0.05)
            whole = [x for x in self.judge.ended if x[1] is Said.ENDED]
            for _ in whole[told:]:
                print("heard", flush=True)
            told = len(whole)


async def _mind(folder: Path) -> None:
    async with _Mind(folder, quick=False) as m:
        await m.lives()


def _sampled(p: psutil.Process, into: list[tuple[float, float]]) -> None:
    """GB that are only his, and cores since the last time."""
    into.append((p.memory_full_info().uss / 1e9, p.cpu_percent() / 100))


async def _samples(p: psutil.Process, into: list[tuple[float, float]]) -> None:
    while True:
        await asyncio.sleep(1)
        await asyncio.to_thread(_sampled, p, into)


def _says(what: str, samples: Sequence[tuple[float, float]]) -> None:
    for i, unit in enumerate(("GB", "cores")):
        each = [s[i] for s in samples]
        half, worst = statistics.median(each), max(each)
        print(f"{what}: {half:.2f} {unit} half of the time, {worst:.2f} at worst")


async def measure() -> int:
    with tempfile.TemporaryDirectory() as f:
        folder = Path(f)
        sound = speech(QUESTIONS[0], folder)
        async with _Apart(folder / "him", quick=False) as w:
            p = psutil.Process(w.mind.pid)
            p.cpu_percent()
            rest: list[tuple[float, float]] = []
            talking: list[tuple[float, float]] = []
            await asyncio.sleep(10)
            watching = asyncio.create_task(_samples(p, rest))
            await asyncio.sleep(60)
            watching.cancel()
            await w.calls()
            watching = asyncio.create_task(_samples(p, talking))
            for _ in range(ASKED):
                await w.calls()
                await asyncio.sleep(0.8)
                await w.hears(sound)
                await w.answered()
            watching.cancel()
    _says("At rest, listening for nobody", rest)
    _says(f"In a conversation, {ASKED} questions", talking)
    return 0


def main() -> int:
    p = argparse.ArgumentParser("whole-real")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--talk", action="store_true")
    how.add_argument("--measure", action="store_true")
    how.add_argument("--mind", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--limit", type=float, metavar="DOLLARS")
    a = p.parse_args()
    if a.mind:
        asyncio.run(_mind(a.mind))
        return 0
    if a.measure:
        return asyncio.run(measure())
    if a.limit is None:
        p.error("--talk costs money, so it needs --limit")
    return asyncio.run(talk(a.limit))


if __name__ == "__main__":
    sys.exit(main())
