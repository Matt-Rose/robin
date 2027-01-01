"""Who and what is around him, from one look to the next: somebody, a picture, a screen.

    around = Around()
    around.saw(at, faces, changed, turned)      # a few times a second
    around.seen(direction, began, ended)        # what's where that voice came from

It knows only directions. What was seen of each face is kept with it for company.py,
which says whose it is. He forgets all of it when he falls asleep or is moved.

**A picture is a face that never moves.** Somebody who sits as still as they can still
sways by more than ALIVE of a face's width. A face that moved once is somebody's for as
long as it's followed, and so is one that hasn't been watched for long enough: he'd
better answer a painting once than ignore a person.

**A screen is known by its cuts:** a whole rectangle changes at once, over and over in
the same place, and nothing around it does. **A face on it jumps at a cut. A person in
front of it doesn't,** and one who walks in front of it came from beside it. Only faces
that did neither count as part of the screen.

**It never says that nobody's there.** A child across the room can be too small to find,
or behind the sofa, or turned away. And a voice behind him sounds like one in front.

No I/O and no clock. All times are the Pi's, in s, and all angles in degrees: left and
up are positive, as in where.py.
"""

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field

from robin.between import Seen
from robin.interface.faces import Look

ALIVE = (
    0.15  # of a face's width. A still one seems to move by 0.015, and 0.1 in the dark
)
STILL = 30.0  # s that a face is watched without moving, and it's a picture. A guess
FOLLOWED = 10.0  # degrees that a face may move between two looks
JUMPED = 0.5  # of its width. A person moves less between two looks
GONE = 5.0  # s without being found, and somebody has left
GAP = 1.0  # s between two looks. Nobody knows what a face did in a longer one
CUTS, WITHIN = 3, 30.0  # so many in so many s, and it's a screen
SHARED = 0.6  # of two rectangles, and they're the same one
DARK = 120.0  # s without a cut, and it isn't one any more
NEAR = 20.0  # degrees between a voice and what it may be from. A guess, as in turns.py
LOOKS = 8  # at one face, to go by. About 2 s of them
# Two looks in a row, and it's probably somebody else. Two people are more alike than
# this 1 time in 25. Photos of one person, years apart, are less alike 1 time in 5.
UNLIKE = 0.3
SOON = 1.0  # s before the words or after them


@dataclass(frozen=True)
class Face:
    left: float
    up: float
    wide: float
    look: Look | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Somebody:
    """One who isn't a picture, or on a screen."""

    left: float  # the middle of their face
    looks: tuple[Look, ...]  # the last few. None, if nobody asked for them


@dataclass(frozen=True)
class Area:
    left: float  # its left edge, so the greater one
    right: float
    top: float
    bottom: float

    def holds(self, face: Face) -> bool:
        across = self.right <= face.left <= self.left
        return across and self.bottom <= face.up <= self.top

    def shared(self, other: Area) -> float:
        wide = min(self.left, other.left) - max(self.right, other.right)
        high = min(self.top, other.top) - max(self.bottom, other.bottom)
        both = max(wide, 0) * max(high, 0)
        return both / (self._size + other._size - both)

    @property
    def _size(self) -> float:
        return max((self.left - self.right) * (self.top - self.bottom), 1e-6)

    def away(self, direction: float) -> float:
        return max(self.right - direction, direction - self.left, 0)


@dataclass
class _Followed:
    now: Face
    at: float
    first: Face = field(init=False)  # where it was, when it was last sure to be still
    still: float = 0.0  # s that it has been watched there
    alive: bool = False
    real: bool = False  # not on a screen: it was beside one, or stayed through a cut
    looks: deque[Look] = field(default_factory=lambda: deque(maxlen=LOOKS))

    def __post_init__(self) -> None:
        self.first = self.now
        self.looked()

    def looked(self) -> None:
        look = self.now.look
        if look is None:
            return
        if self.looks and float(self.looks[-1].numbers @ look.numbers) < UNLIKE:
            self.looks.clear()  # two people may have crossed, and been taken for one
        self.looks.append(look)


def _far(a: Face, b: Face) -> float:
    return max(abs(a.left - b.left), abs(a.up - b.up))


class Around:
    def __init__(self) -> None:
        self.forget()

    def forget(self) -> None:
        self._faces: list[_Followed] = []
        self._cuts: list[tuple[float, Area]] = []
        self._screens: list[tuple[float, Area]] = []  # and when each last had a cut

    def saw(
        self, at: float, faces: Sequence[Face], changed: Area | None, turned: bool
    ) -> None:
        """`changed`: a rectangle that did, all at once. `turned`: his head has, so
        every direction may be a little out, and nothing has moved for that."""
        if changed and not turned:
            self._cut(at, changed)
        left = [x for x in self._faces if at - x.at <= GONE or self._picture(x)]
        self._faces = []
        for face in faces:
            old = min(left, key=lambda x: _far(x.now, face), default=None)
            if old is None or not self._same(old, face, None if turned else changed):
                old = _Followed(face, at)
            else:
                left.remove(old)
                self._follow(old, face, at, turned)
            if not any(area.holds(face) for _, area in self._screens):
                old.real = True
            self._faces.append(old)
        self._faces += left

    @staticmethod
    def _same(old: _Followed, face: Face, cut: Area | None) -> bool:
        far = _far(old.now, face)
        if cut and not old.real and cut.holds(old.now):
            grown = max(face.wide, old.now.wide) / max(
                min(face.wide, old.now.wide), 1e-6
            )
            stayed = far <= JUMPED * face.wide and grown <= 1 + JUMPED
            old.real = stayed
            return stayed
        return far <= FOLLOWED

    @staticmethod
    def _follow(x: _Followed, face: Face, at: float, turned: bool) -> None:
        moved = max(_far(x.first, face), abs(x.first.wide - face.wide))
        if turned:
            x.first = face
        elif moved > ALIVE * x.first.wide:
            x.alive = True
        elif at - x.at <= GAP:
            x.still += at - x.at
        x.now, x.at = face, at
        x.looked()

    @staticmethod
    def _picture(x: _Followed) -> bool:
        return not x.alive and x.still >= STILL

    def _cut(self, at: float, area: Area) -> None:
        self._cuts = [(t, a) for t, a in self._cuts if at - t <= WITHIN]
        self._cuts.append((at, area))
        if sum(area.shared(a) >= SHARED for _, a in self._cuts) >= CUTS:
            others = [(t, a) for t, a in self._screens if a.shared(area) < SHARED]
            if len(others) == len(self._screens):
                # A new one, and what was followed until now may be on it.
                for x in self._faces:
                    x.real = x.real and not area.holds(x.now)
            self._screens = [*others, (at, area)]

    def people(self, began: float, ended: float) -> list[Somebody]:
        """Everybody who was seen in that time. None of them never means that nobody
        was there."""
        return [
            Somebody(x.now.left, (*x.looks,))
            for x in self._faces
            if x.real and not self._picture(x) and began <= x.at <= ended
        ]

    def seen(
        self, direction: float | None, began: float, ended: float
    ) -> frozenset[Seen] | None:
        """All that he found there. None: nothing, which doesn't mean that nobody is."""
        if direction is None:
            return None
        found: set[Seen] = set()
        for x in self._faces:
            if abs(x.now.left - direction) > NEAR:
                continue
            if self._picture(x):
                found.add(Seen.PICTURE)
            elif x.real and began - SOON <= x.at <= ended + SOON:
                found.add(Seen.SOMEBODY)
        for at, area in self._screens:
            if ended - at <= DARK and area.away(direction) <= NEAR:
                found.add(Seen.SCREEN)
        return frozenset(found) or None
