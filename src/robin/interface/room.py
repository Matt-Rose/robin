"""Is there room beside him and behind for what's wanted of his wheels? And what he does
if there isn't. What there's room for is in `sides.py`.
"""

from collections.abc import Callable

from robin.interface.sides import Sides
from robin.interface.way import Place

TURNS = 0.4  # rad/s, when he looks round
FRESH = 0.3  # s that what the finder asked for counts
HARDLY = 0.001  # rad/s. It moves nothing, but if nothing is asked his lidar stops
CREEPS = 0.08  # m/s
WEDGED = 5.0  # s without room for anything that he was asked for
WRIGGLES = 2.0  # s of whatever he has room for instead
WAYS = [  # m/s and rad/s. Backwards first: something ahead is what mostly stops him
    *((s, 0.0) for s in (-CREEPS, CREEPS)),
    *((0.0, t) for t in (-TURNS, TURNS)),
    *((s, t) for s in (-CREEPS, CREEPS) for t in (-TURNS, TURNS)),
]

type Way = tuple[float, float]  # m/s and rad/s


class Room:
    """`barred` says whether a way would take him into a place that's marked."""

    def __init__(self, sides: Sides, barred: Callable[[float, float], bool]) -> None:
        self._sides, self._barred = sides, barred
        self._stuck, self._asked = 0.0, float("-inf")  # s without room, and when last
        self._way: Way = 0.0, 0.0  # how he wriggles
        self._until, self._wriggled = float("-inf"), 0

    def given(self, p: Place | None, way: Way, now: float) -> Way:
        """As much of it as there's room for."""
        share = self._share(p, way)
        if not share:
            self._stuck += min(now - self._asked, FRESH)
        self._asked = now
        if (not share or now < self._until) and (other := self._wriggles(p, now)):
            return other
        if not share:
            return 0.0, HARDLY
        if way != (0.0, 0.0):
            self._stuck = 0.0
        return share * way[0], share * way[1]

    def round(self, p: Place | None, way: Way) -> Way:
        """If he can't turn where he stands, he turns as he creeps on, or creeps out of
        it first. His tail may be close to the frame of a door that he came through."""
        speed, turn = way
        if speed or not turn or self._share(p, way) > 0.25:
            return way
        for other in (CREEPS, turn), (-CREEPS, turn), (CREEPS, 0.0), (-CREEPS, 0.0):
            if self._share(p, other) == 1:
                return other
        return way

    def _share(self, p: Place | None, way: Way) -> float:
        if way == (0.0, 0.0):
            return 1.0
        return self._sides.room(p, *way) if p else 0.0

    def _wriggles(self, p: Place | None, now: float) -> Way | None:
        """There has been no room for what he was asked for, over and over. So a little
        of anything that there is room for: from there he may see more, or get by."""
        if now >= self._until:
            if self._stuck < WEDGED:
                return None
            # Another one first each time, or he'd go to and fro.
            ways = WAYS[self._wriggled % len(WAYS) :] + WAYS
            way = next((x for x in ways if self._may(p, x)), None)
            if way is None:
                return None
            self._way, self._wriggled = way, self._wriggled + 1
            self._until, self._stuck = now + WRIGGLES, 0.0
        return self._way if self._may(p, self._way) else None

    def _may(self, p: Place | None, way: Way) -> bool:
        return self._share(p, way) == 1 and not self._barred(*way)
