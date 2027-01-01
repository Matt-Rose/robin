"""His legs, as the mind's own tests have them. crossing.ALegs holds them to the same as
the real ones. He looks round for LOOKS s, and each trip takes TAKES s after that,
unless a test wants another."""

import asyncio
from collections.abc import Callable, Sequence

from robin.between import Bearing, Going, Search, Why

LOOKS, TAKES = 15.0, 20.0
PLACES = "the kitchen", "the plant"


class PretendLegs:
    def __init__(self, places: Sequence[str] = PLACES) -> None:
        self.each = [*places]
        self.why: Why | None = None  # he can't go anywhere
        self.looks, self.takes = LOOKS, TAKES
        self.to = ""
        self.asked: list[str] = []
        self._tell: Callable[[Going], None] = lambda _: None
        self._trip: asyncio.Task[None] | None = None

    def tells(self, went: Callable[[Going], None]) -> None:
        self._tell = went

    def places(self) -> Sequence[str]:
        return [*self.each]

    def cant(self) -> Why | None:
        return self.why

    def go_to(
        self, still: int, x: float, y: float, what: str, floor: bool
    ) -> Why | None:
        raise KeyError("no still of his can be pointed into yet")

    def where(self) -> Sequence[Bearing]:
        return ()

    def go(self, place: str) -> Why | None:
        if place not in self.each:
            raise KeyError("there's no such place")
        if self.why is not None:
            return self.why
        self.asked.append(place)
        self.gone()
        self.to = place
        self._trip = asyncio.create_task(self._goes(place))
        return None

    def gone(self) -> None:
        """With the program that he was on his way for. Nobody hears of it."""
        if self._trip:
            self._trip.cancel()
        self._trip, self.to = None, ""

    async def _goes(self, place: str) -> None:
        await asyncio.sleep(self.looks)
        self._tell(Going(place, False, None))
        await asyncio.sleep(self.takes)
        self.arrives()

    def arrives(self) -> None:
        to, self.to = self.to, ""
        self._tell(Going(to, True, None))

    def goes_on(self, search: Search | None = None) -> None:
        """One more on the same trip: like the first, or he's looking for a way."""
        self._tell(Going(self.to, False, None, search))

    def stop(self) -> None:
        self.stopped(Why.TOLD)

    def stopped(self, why: Why) -> None:
        """Whoever's it was."""
        to = self.to
        self.gone()
        if to or why is not Why.CALLED:
            self._tell(Going(to, False, why))
