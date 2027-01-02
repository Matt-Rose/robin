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
        self.stops_in = 0.0  # s until his body has said that he has stopped
        self.to = ""
        self.asked: list[str] = []
        # Where in which still, what that is, and whether the floor was seen there.
        self.went_to: list[tuple[int, float, float, str, bool]] = []
        self.wont: Why | None = None  # he can't go to that, but elsewhere he could
        self.dropped = False  # are his stills gone?
        self.near: list[Bearing] = []
        self.sets_off: Callable[[], object] = lambda: None  # something happens then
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
        if self.dropped:
            raise KeyError("that still is gone")
        if why := self.why or self.wont:
            return why
        self.went_to.append((still, x, y, what, floor))
        self._sets_off(what)
        return None

    def where(self) -> Sequence[Bearing]:
        return [*self.near]

    def go(self, place: str) -> Why | None:
        if place not in self.each:
            raise KeyError("there's no such place")
        if self.why is not None:
            return self.why
        self.asked.append(place)
        self._sets_off(place)
        return None

    def _sets_off(self, place: str) -> None:
        self.gone()
        self.sets_off()
        self.to = place
        self._trip = asyncio.create_task(self._goes(place))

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
            how = Going(to, False, why)
            if self.stops_in:
                asyncio.get_running_loop().call_later(self.stops_in, self._tell, how)
            else:
                self._tell(how)
