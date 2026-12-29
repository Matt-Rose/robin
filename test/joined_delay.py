"""How long do people wait for him? All of him as `agent-live` starts him, in real time:
his real ears and voice, on recordings from `pixi run interface-made-up`, and a pretend
body. He's made from the stand-in, in a folder that's thrown away.

    pixi run agent-delay FOLDER                     # with a pretend Claude, so only the
                                                    # rest is real. Costs nothing
    pixi run agent-delay FOLDER --real --limit 3    # with the real one, by the testing
                                                    # key, and for $3 at most

What isn't in it: the network to his body, and his real microphone and speaker. What's
counted is from the end of somebody's words, as body/README.md says: to the first sound
of any kind, which may be a "Hmm", and to the first sound of his answer.
"""

import argparse
import asyncio
import statistics
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from agent_sim import PretendClaude
from clockwork import START
from interface_body import PretendBody
from interface_ears import Ears

from robin.agent.claude import Anthropic, Claude
from robin.agent.meaning import load as load_meaning
from robin.agent.mind import Ended
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.store import Store
from robin.body.mac import Connected
from robin.body.wire import RATE
from robin.interface.awake import awake
from robin.interface.lines import ready as lines_ready
from robin.interface.real import real_parts
from robin.interface.trials.hear import Recording, ends, read, read_list
from robin.interface.voice import HIS
from robin.interface.voice_models import load_sounds, load_voice
from robin.joined import Him, run_him
from robin.shared.config import load_config, load_key

BODY = "robin-1"
ANSWER = "That sounds like a very good idea to me. Tell me more about it."
LEAST = 100  # exchanges that say something about 19 in 20
MOST = 3.0  # s, 19 times in 20: agent/README.md, "Delay"
HUM_FIRST = 0.3  # s, at least, from a "Hmm" to his answer
GAP = 1.5  # s of quiet before the next one, or it'd be taken for the rest


@dataclass(frozen=True)
class Waited:
    any: float | None  # s to the first sound, a "Hmm" perhaps
    his: float | None  # and to that of his answer, as his mind was told
    ended: str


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


class Trial:
    def __init__(self, folder: Path, claude: Claude, dollars: float) -> None:
        self._folder, self._claude, self._dollars = folder, claude, dollars
        self._loop = asyncio.get_running_loop()
        self._since = self._loop.time()
        self._calls: asyncio.Queue[Connected] = asyncio.Queue()
        self.body = PretendBody(Ears(), BODY)

    def _now(self) -> datetime:
        """In the daytime, whenever this is run, because it's never quiet then."""
        return START + timedelta(seconds=self._loop.time() - self._since)

    async def run(self, folder: Path, todo: Sequence[Recording]) -> list[Waited]:
        home, ready = load(STAND_IN), asyncio.Event()
        names = {x.name: x.sounds for x in home.names}
        prompts = load_prompts()
        fixed = {**home.lines, **prompts.unasked, **prompts.says}
        lines = self._folder / "lines"
        made = lines_ready(
            fixed, names, HIS, lines, lambda: load_voice(HIS, load_sounds(names))
        )
        him = Him(
            *(home, self._claude, self._folder, self._now, self._calls.get, [BODY]),
            lambda crashed: real_parts(home.names, HIS, crashed),
            {x.words: x for x in made.values()},
            meaning=load_meaning(),
        )
        running = asyncio.create_task(run_him(him, cap=self._dollars, ready=ready.set))
        begun = asyncio.create_task(ready.wait())
        await asyncio.wait([running, begun], return_when=asyncio.FIRST_COMPLETED)
        found: list[Waited] = []
        try:
            self._calls.put_nowait(self.body.connected)
            await asyncio.sleep(0.5)
            for r in todo:
                if running.done():
                    break
                one = await self._one(folder, r)
                found.append(one)
                show(f"  {one}")
                if one.ended == Ended.CAP:
                    break
        finally:
            running.cancel()
            await asyncio.wait([running, begun], timeout=30)
        if running.done() and not running.cancelled() and running.result():
            show(f"He stopped: {running.result()}")
        return found

    async def _one(self, folder: Path, r: Recording) -> Waited:
        if self.body.attention.state.name != "AWAKE":
            self.body.call()
            await asyncio.sleep(1)
        before, spoke = self._last()[0], len(self.body.started)
        clip = read(folder / r.file)
        over = self._loop.time() + (ends(clip) if r.ends is None else r.ends)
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
        if number == before:
            return Waited(None, None, "not heard")
        his = after if ended in (Ended.ANSWERED, Ended.CUT, Ended.PARTLY) else None
        first = starts[0] if starts else None
        if first is not None and his is not None and first > his - HUM_FIRST:
            first = his  # the pretend body's sound runs a little late, so this is right
        return Waited(first, his, str(ended))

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


async def measure(folder: Path, most: int, claude: Claude, dollars: float) -> int:
    listed, _ = read_list(folder)
    todo = listed[:: max(1, len(listed) // most)][:most]
    with tempfile.TemporaryDirectory() as scratch:
        found = await Trial(Path(scratch), claude, dollars).run(folder, todo)
    show(", ".join(f"{n} {how}" for how, n in Counter(x.ended for x in found).items()))
    his = [x.his for x in found if x.his is not None]
    sounds = [x.any for x in found if x.any is not None and x.his is not None]
    if len(his) < 2:
        show("He answered too few to say anything.")
        return 1
    show(of("To the first sound of his answer", his))
    show(of('To any sound, "Hmm" included', sounds))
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
    p.add_argument("--first", type=float, default=1.0, help="s, of the pretend Claude")
    p.add_argument("--check", type=float, default=0.6, help="s, for its checks")
    a = p.parse_args()

    async def run() -> int:
        which = claude() if a.real else slow_claude(a.first, a.check)
        return await measure(a.folder.expanduser(), a.most, which, a.limit)

    with awake():
        return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
