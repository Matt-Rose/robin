"""His whole mind, and pretend senses: a life without the interface."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from agent_legs import PretendLegs
from agent_life import Lived
from agent_senses import Learns, PretendSenses
from agent_sim import START, PretendClaude, put_pass, run

from robin.agent import whole
from robin.agent.living import live
from robin.agent.meaning import Meaning
from robin.agent.private import Home, load
from robin.agent.prompts import STAND_IN
from robin.between import Health, Went


class Alone(Lived):
    """His whole mind, and pretend senses."""

    def __init__(
        self,
        folder: Path,
        *,
        home: Home | None = None,
        start: datetime = START,
        supervised: bool = False,
        passed: bool = True,  # in his body
        new: bool = False,
        leave: Callable[[], bool] | None = None,
        meaning: Meaning | None = None,
        cap: float | None = None,
        with_legs: bool = False,
        claude: PretendClaude | None = None,
        senses: PretendSenses | None = None,
        learns: Callable[[], Learns] | None = None,  # senses that can learn visitors
    ) -> None:
        self.loop = asyncio.get_running_loop()
        self._start = start
        self.folder, self.home = folder, home or load(STAND_IN)
        self.claude = claude or PretendClaude()
        learning = learns() if learns else None
        self.senses = learning or senses or PretendSenses()
        if supervised and passed:
            put_pass(folder, self.home, bodily=True)
        self.legs = PretendLegs()
        legs = self.legs if with_legs else None
        his = whole.Embodied(self.senses, self.senses.mouths, legs, learning)
        self.mind, self.mouth, self.store, self.log = whole.build(
            *(self.home, self.claude, folder, self.now, None),
            embody=lambda _, __: his,
            supervised=supervised,
            new=new,
            meaning=meaning,
            cap=cap,
        )
        self.legs.tells(self.mind.went)
        limit = 1800.0 if supervised else None
        self.living = asyncio.create_task(
            live(self.mind, self.mouth, self.senses, limit, leave)
        )

    def now(self) -> datetime:
        return self._start + timedelta(seconds=self.loop.time())

    def goes_on(self, hours: float) -> None:
        """So much later, all at once."""
        self._start += timedelta(hours=hours)

    async def called(self) -> None:
        self.senses.calls()
        await asyncio.sleep(0.5)

    async def hears(self, words: str, again: bool = False) -> None:
        await self.senses.hears(words, again)

    async def hears_more(self, words: str) -> None:
        await asyncio.sleep(0.6)
        await self.senses.hears(words, again=True)

    def goes_away(self) -> None:
        self.senses.sleeps(Went.AWAY)

    async def comes_back(self) -> None: ...

    def refuses(self, words: str) -> None:
        self.senses.refuses = words

    @property
    def stopped(self) -> str | None:
        if not self.living.done():
            return None
        if not self.living.cancelled():  # as Ctrl-C does
            self.living.result()
        return ""

    @property
    def speaking(self) -> bool:
        return self.senses.busy

    @property
    def asleep(self) -> bool:
        return not self.senses.awake

    @property
    def began(self) -> list[float]:
        return self.senses.began

    @property
    def seconds(self) -> list[tuple[str, float]]:
        return self.senses.out

    @property
    def lights(self) -> list[Health]:
        return self.senses.lights


def alone(folder: Path, what: Callable[[Alone], Awaitable[None]], **how: Any) -> None:
    async def all_of_it() -> None:
        b = Alone(folder, **how)
        try:
            await what(b)
            assert b.stopped in (None, "")
        finally:
            b.living.cancel()
            await asyncio.wait([b.living])
            b.store.close()
            b.log.close()

    run(all_of_it())
