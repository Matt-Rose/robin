"""All of him, as robin.joined starts him, in a pretend house: his real mind, with a
pretend Claude, and his real senses, with a pretend body, ears and voice. On a pretend
clock, so nothing waits.

    async def f(h: House) -> None:
        h.claude.answers("A snail is an animal.")
        await h.called()
        await h.says("what is a snail")
        assert h.heard == ["A snail is an animal."]

    house(tmp_path, f)
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from agent_life import Lived
from agent_sim import PretendClaude, put_pass
from clockwork import START, run
from interface_body import PretendBody
from interface_ears import Ears
from interface_legs import Walk
from interface_senses import SLOW, PretendVoice
from interface_sim import PretendPhones

from robin.agent.meaning import Meaning
from robin.agent.private import Home, load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.body.mac import Connected
from robin.body.wire import PIECE, VOICE_RATE, Claude as HisClaude, Health
from robin.interface.hearing import Hearing
from robin.interface.lines import Made
from robin.interface.senses import Parts
from robin.joined import Him, run_him
from robin.shared.config import Copies


class _Breakable(Hearing):
    def __init__(self, house: House) -> None:
        super().__init__(house.ears.models, house.home.names)
        self._house = house

    def hear(self, piece: Any) -> Any:
        if self._house.breaks_hearing:
            self._house.breaks_hearing -= 1
            raise RuntimeError("the hearing crashed")
        return super().hear(piece)


class House(Lived):
    def __init__(
        self,
        folder: Path,
        *,
        home: Home | None = None,
        start: datetime = START,
        meaning: Meaning | None = None,
        phones: PretendPhones | None = None,
        walk: Walk | None = None,  # whose body it is that rolls
        passed: bool = True,  # in his body, if he's supervised
        copies: Copies | None = None,
        **how: Any,  # for run_him
    ) -> None:
        self.loop = asyncio.get_running_loop()
        self._since = self.loop.time()
        self.folder, self.start = folder, start
        self.home = home or load(STAND_IN)
        self.claude = PretendClaude()
        self.ears, self.voice = Ears(), PretendVoice()
        self.breaks_hearing = 0
        self.slow = dict(SLOW)
        self.calls: asyncio.Queue[Connected] = asyncio.Queue()
        self.phones, self.how = phones, how
        self.is_ready = asyncio.Event()
        says = load_prompts()
        lines = [*self.home.lines.values(), *says.unasked.values()]
        lines += says.says.values()
        self.made = {x: Made(x, False, self.voice_of(x)) for x in lines}
        self.him = Him(
            self.home,
            self.claude,
            folder,
            self.now,
            self.calls.get,
            ["robin-1", "robin-2"],
            self._parts,
            self.made,
            phones,
            meaning,
            (lambda _: walk.legs) if walk else None,
            copies,
        )
        if passed and how.get("supervised"):
            put_pass(folder, self.home, bodily=True)
        self.body = PretendBody(self.ears)
        self._walk = walk
        self._rolling = asyncio.create_task(self._rolls(walk)) if walk else None
        self.running: asyncio.Task[str] | None = None
        self._bodies = 0

    def voice_of(self, words: str) -> bytes:
        self.voice.say(words)
        return self.voice.sound(words)

    def now(self) -> datetime:
        return self.start + timedelta(seconds=self.loop.time() - self._since)

    def _parts(self, crashed: Callable[[BaseException], None]) -> Parts:
        return Parts(
            ears=lambda: _Breakable(self),
            voice=lambda: self.voice,
            shrink=lambda jpeg, to_read: jpeg + (b", large" if to_read else b""),
            apart_ears=self._apart("ears"),
            apart_voice=self._apart("voice"),
            apart_eyes=self._apart("eyes"),
            clock=self.loop.time,
            now=self.now,
            crashed=crashed,
        )

    def _apart(self, part: str) -> Callable[[Callable[[], Any]], Awaitable[Any]]:
        lock = asyncio.Lock()

        async def one(f: Callable[[], Any]) -> Any:
            async with lock:
                await asyncio.sleep(self.slow[part])
                return f()

        return one

    async def _rolls(self, walk: Walk) -> None:
        self.body.others = walk.body.say
        while True:
            walk.body.t = self.body.clock()
            for m in walk.body.step():
                self.body.tell(m)
            await asyncio.sleep(0.01)

    # ---- what happens ----

    async def begins(self) -> None:
        self.running = asyncio.create_task(
            run_him(self.him, ready=self.is_ready.set, **self.how)
        )
        await self.until(self.is_ready.is_set)
        self.calls.put_nowait(self.body.connected)
        await asyncio.sleep(0.5)

    async def ends(self) -> str:
        """Somebody presses Ctrl-C, unless he has stopped already."""
        assert self.running
        if self._rolling:
            self._rolling.cancel()
        if self.stopped is None:
            self.running.cancel()
            await asyncio.wait([self.running])
        return "" if self.running.cancelled() else self.running.result()

    async def called(self) -> None:
        self.body.call()
        await asyncio.sleep(0.2)

    async def hears(self, words: str) -> None:
        self.ears.ends.add(words.split()[-1])  # it sounds as if they've finished
        self.body.hear(words)
        await asyncio.sleep(0.32 * len(words.split()) + PIECE)

    async def hears_more(self, words: str) -> None:
        await self.hears(words)

    def goes_away(self) -> None:
        self.body.vanish()

    async def comes_back(self) -> None:
        self._bodies += 1
        self.body = PretendBody(self.ears, "robin-1", self._bodies * 7000)
        self.calls.put_nowait(self.body.connected)
        await asyncio.sleep(1)

    def refuses(self, words: str) -> None:
        self.voice.refuses = words

    # ---- what came of it ----

    @property
    def stopped(self) -> str | None:
        assert self.running
        return self.running.result() if self.running.done() else None

    @property
    def speaking(self) -> bool:
        return self.body.mouth.busy

    @property
    def asleep(self) -> bool:
        return not self.body.attention.state.name == "AWAKE"

    @property
    def began(self) -> list[float]:
        return self.body.started

    @property
    def seconds(self) -> list[tuple[str, float]]:
        return seconds(self.voice, self.body)

    @property
    def lights(self) -> Sequence[Health]:
        told = [m.health for m in self.body.told(HisClaude)]
        return [x for i, x in enumerate(told) if i == 0 or x is not told[i - 1]]


def seconds(voice: PretendVoice, body: PretendBody) -> list[tuple[str, float]]:
    """Each sentence is a level of its own, so the same one twice looks like one."""
    sound = np.frombuffer(body.speaker.heard, "<i2")
    out: list[tuple[str, float]] = []
    edges = [0, *(np.flatnonzero(np.diff(sound)) + 1).tolist(), len(sound)]
    for a, b in zip(edges, edges[1:], strict=False):
        if b > a:
            out.append((voice.sentences[int(sound[a]) - 1], (b - a) / VOICE_RATE))
    return out


def house(
    folder: Path, what: Callable[[House], Awaitable[None]], **how: Any
) -> Sequence[str]:
    """Why he broke, if he did. Then it's not empty."""

    async def all_of_it() -> list[str]:
        h = House(folder, **how)
        await h.begins()
        await what(h)
        return [x for x in [await h.ends()] if x]

    return run(all_of_it())
