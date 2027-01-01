"""One body's eyes: what its video shows of who and what is around him.

    eyes = Eyes(lenses)                 # one for each body, from when it connects
    eyes.hear(pose)                     # every one that comes, asleep or awake
    eyes.came(picture)                  # his video. Only the newest is kept
    if picture := eyes.next(): eyes.saw(picture, look(picture.jpeg))
    eyes.seen(direction, began, ended)  # for Clues

It turns places in a picture into directions in the room, by his lens and by how his
head was. While his head moves nobody can say where anything is, so such a picture is
passed over. If the view shifts while his head is still, somebody has moved him, and all
that he knew of the room is dropped: `moved` tells the others.

**An eye whose lens was never measured can't say where anything is,** and then `seen` is
always None. `pixi run interface-lens` measures it.
"""

from collections.abc import Callable, Mapping
from dataclasses import replace

from robin.between import Seen
from robin.body.gate import Picture
from robin.body.wire import Eye, Pose, Three
from robin.interface.around import Area, Around, Face, Somebody
from robin.interface.faces_models import Box
from robin.interface.glance import Glance
from robin.interface.lens import Lens
from robin.interface.where import (
    FAR,
    LATE,
    SLACK,
    STEADY,
    Direction,
    Head,
    Held,
    far,
)

EVERY = 0.25  # s between two looks
SHIFTED = 1.5  # degrees that the view moves by itself, and he has been moved. A guess
TURNED = 0.5  # degrees that his head has, and directions may differ a little


class Eyes:
    def __init__(self, lenses: Mapping[Eye, Lens], moved: Callable[[], None]) -> None:
        self._lenses, self._moved = lenses, moved
        self._head = Head(lenses)
        self._around = Around()
        self.forget()

    def forget(self) -> None:
        self._around.forget()
        self._newest: Picture | None = None
        self._last: tuple[Eye, Three] | None = None  # how he looked at the last one
        self._at = float("-inf")

    def hear(self, pose: Pose) -> None:
        self._head.hear(pose)

    @property
    def turned(self) -> float | None:
        """Which way his head is now, in degrees. None: it hasn't said."""
        return self._head.turned

    def held(self, picture: Picture) -> tuple[Held, Lens] | None:
        """All that it takes to say where something in it is, or None."""
        held = self._head.during(picture.taken - SLACK, picture.taken + LATE + SLACK)
        lens = self._lenses.get(picture.eye)
        if held is None or lens is None or not held.known or held.turned > STEADY:
            return None
        return held, lens

    def came(self, picture: Picture) -> None:
        if picture.eye in self._lenses:
            self._newest = picture

    def next(self) -> Picture | None:
        """The one to look at now, if there's any."""
        newest = self._newest
        if newest is None or 0 <= newest.taken - self._at < EVERY:
            return None
        self._newest, self._at = None, newest.taken
        return newest

    def saw(self, picture: Picture, glance: Glance | None) -> None:
        held = self._head.during(picture.taken - SLACK, picture.taken + LATE + SLACK)
        lens = self._lenses.get(picture.eye)
        if glance is None or lens is None or lens.size != glance.size:
            return
        if held is None or not held.known or held.turned > STEADY:
            self._last = None
            return
        last, self._last = self._last, (picture.eye, held.angle)
        turned = (
            last is None
            or last[0] != picture.eye
            or _apart(last[1], held.angle) > TURNED
        )
        # Near its middle. A pixel is about the same angle everywhere.
        if not turned and glance.shifted / lens.focal[0] * 57.3 > SHIFTED:
            self.forget()
            self._moved()
            return
        looks = glance.looks or (None,) * len(glance.faces)
        faces = [
            replace(f, look=look)
            for b, look in zip(glance.faces, looks, strict=True)
            if (f := self._face(picture, glance, lens, b))
        ]
        changed = None if turned else self._area(picture, glance, glance.changed)
        self._around.saw(picture.taken, faces, changed, turned)

    def seen(
        self, direction: float | None, began: float, ended: float
    ) -> frozenset[Seen] | None:
        return self._around.seen(direction, began, ended)

    def people(self, began: float, ended: float) -> list[Somebody]:
        return self._around.people(began, ended)

    # ---- from pixels to directions ----

    def _where(
        self, picture: Picture, glance: Glance, x: float, y: float, mm: float = FAR
    ) -> Direction | None:
        return self._head.where(picture.eye, picture.taken, glance.size, (x, y), mm)

    def _face(
        self, picture: Picture, glance: Glance, lens: Lens, b: Box
    ) -> Face | None:
        y, right = b.top + b.height / 2, b.left + b.width
        mm = far(lens, b.left, right, y)
        a, z = (self._where(picture, glance, x, y, mm) for x in (b.left, right))
        if a is None or z is None:
            return None
        return Face((a.left + z.left) / 2, (a.up + z.up) / 2, abs(a.left - z.left))

    def _area(self, picture: Picture, glance: Glance, b: Box | None) -> Area | None:
        if b is None:
            return None
        ends = (b.left, b.top), (b.left + b.width, b.top + b.height)
        a, z = (self._where(picture, glance, x, y) for x, y in ends)
        return Area(a.left, z.left, a.up, z.up) if a and z else None


def _apart(a: Three, b: Three) -> float:
    return max(abs(x - y) for x, y in zip(a, b, strict=True))
