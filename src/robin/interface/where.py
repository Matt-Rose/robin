"""Where in the room is something that one of his eyes sees? How would he look at it?

    head = Head(lens.load(lens.FOLDER, "robin-1"))
    head.hear(pose)                                     # every one that comes
    head.where(picture.eye, picture.taken, size, spot, mm=far(...))
    # Direction(left=31.0, up=22.4, look=(9.8, 0, 31.0), sure=True, checked=False)

It says a direction and not a place, because one eye can't tell how far. But his eyes
are in front of the point that his head turns about, so for somebody near the distance
matters by a few degrees. Guess it from the size of their face: `far`.

This never moves his head. It says where, and something else decides whether.

**Directions** are forwards, to his left and up, in that order, and in mm from the point
that his head turns about. Angles are in degrees, and up and left are positive.
"""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from robin.body.wire import Eye, Pose, Three
from robin.interface.lens import Array, Lens

# ---- his head, from its 3D model. Not built yet. HARDWARE.md points here ----

NECK = (-92.0, 0.0, 330.0)  # mm: where all three of its movements meet, as in shape.py
# The front of each lens from there, with his head level and facing ahead. The left's
# height isn't published: it may be 1.5 mm out.
EYES = {Eye.RIGHT: (59.0, -24.0, 57.0), Eye.LEFT: (50.0, 24.0, 55.0)}
TIPPED = 10.0  # degrees that both look up, with his head level

# ---- in time ----

LATE = 0.1  # s. A picture was taken at its time or up to this much later: eyes.py.
SLACK = 0.03  # s more, before and after, because nobody has measured that. A guess
EVERY = 0.2  # s between two Poses while his head moves, at least: main.py
STEADY = 2.0  # degrees. If his head turned further than this meanwhile, he isn't sure
KEPT = 5.0  # s of what his head did. No picture takes that long to come

FACE = 140.0  # mm across, as faces_models finds it. A guess: a child's is a bit less
FAR = 1500.0  # mm, for something whose size says nothing


class Held(NamedTuple):
    """How his head was while a picture was taken."""

    angle: Three
    turned: float  # degrees that it may have moved in that time
    known: bool  # every joint said where it was
    checked: bool


@dataclass(frozen=True)
class Direction:
    left: float  # from straight ahead of his body, as a voice's direction is
    up: float
    look: Three  # what to put in a Move so that it's in the middle of his view
    # False: his head was moving fast, or a joint didn't answer. Then it may be many
    # degrees out. Ask again with the next picture.
    sure: bool
    # Pose.trusted: his nod and tilt have been seen to be right. Without it one of their
    # rods may have come off. It doesn't matter for a face. Never overrule a stop then.
    checked: bool


def rotation(degrees: float, a: int, b: int) -> Array:
    """Takes axis `a` towards axis `b`."""
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    m = np.eye(3)
    m[a, a] = m[b, b] = c
    m[b, a], m[a, b] = s, -s
    return m


def turned(angle: Three) -> Array:
    """From his head to his body. The neck turns, and carries the nod, which carries
    the tilt."""
    nod, tilt, turn = angle
    return rotation(turn, 0, 1) @ rotation(nod, 0, 2) @ rotation(tilt, 2, 1)


_TIPPED = rotation(TIPPED, 0, 2)


def place(eye: Eye, ray: Array, angle: Three, mm: float) -> Array:
    """What's `mm` away along a ray of that eye's."""
    return turned(angle) @ (np.array(EYES[eye]) + _TIPPED @ ray * mm)


def look_at(there: Array) -> Three:
    """How his head has to be, not tilted, for the point between his eyes to look
    straight at it. The board keeps to what his neck can do."""
    x, _, z = np.mean([*EYES.values()], axis=0)
    ahead = np.cos(np.radians(TIPPED)), np.sin(np.radians(TIPPED))
    # How far from between his eyes. Turning his head doesn't change how far away it is
    # from his neck, so this is the triangle of the neck, the eyes and that place.
    b = x * ahead[0] + z * ahead[1]
    s = np.sqrt(max(b**2 + there @ there - x**2 - z**2, 0)) - b
    now = np.arctan2(z + s * ahead[1], x + s * ahead[0])
    nod = np.arctan2(there[2], np.hypot(there[0], there[1])) - now
    turn = np.arctan2(there[1], there[0])
    return float(np.degrees(nod)), 0.0, float(np.degrees(turn))


def far(lens: Lens, left: float, right: float, down: float) -> float:
    """How far away a face is, in mm, from where its left and right edges are in the
    picture and how far down its middle is. A third out, now and then."""
    a, b = lens.rays([(left, down), (right, down)])
    return FACE / 2 / np.tan(max(np.arccos(np.clip(a @ b, -1, 1)), 1e-3) / 2)


class Head:
    """Keeps the last few seconds of how his head was, on the Pi's clock. Make a new one
    when he connects again."""

    def __init__(self, lenses: Mapping[Eye, Lens]) -> None:
        self._lenses = lenses
        self._poses: deque[Pose] = deque()

    def hear(self, pose: Pose) -> None:
        if self._poses and pose.at < self._poses[-1].at:
            self._poses.clear()  # his clock began again
        self._poses.append(pose)
        while len(self._poses) > 2 and self._poses[1].at < pose.at - KEPT:
            self._poses.popleft()

    @property
    def turned(self) -> float | None:
        return self._poses[-1].angle[2] if self._poses else None

    def _at(self, t: float) -> Array:
        """A Pose only comes when his head has moved, so until EVERY before the next one
        it was as the last one said."""
        old = self._poses[0]
        for new in self._poses:
            if new.at >= t:
                start = max(old.at, new.at - EVERY)
                part = np.clip((t - start) / max(new.at - start, 1e-6), 0, 1)
                a, b = np.array(old.angle), np.array(new.angle)
                return a + (b - a) * part
            old = new
        return np.array(old.angle)

    def during(self, start: float, end: float) -> Held | None:
        if not self._poses:
            return None
        last = self._poses[-1].at
        inside = [p.at for p in self._poses if start < p.at < end]
        angles = np.stack([self._at(t) for t in (start, *inside, end)])
        moved = float(np.ptp(angles, axis=0).max())
        if end > last and len(self._poses) > 1:
            # It may still be moving as it was. If it is, he'll say so within EVERY.
            speed = np.abs(self._at(last) - self._at(last - LATE)).max() / LATE
            if end - last < EVERY:
                moved += float(speed) * (end - last)
        used = [p for p in self._poses if p.at <= start][-1:]
        known = bool(used)  # or he hadn't said yet how his head was
        used += [p for p in self._poses if start < p.at <= end]
        used = used or [self._poses[0]]
        nod, tilt, turn = self._at((start + end) / 2).tolist()
        return Held(
            (nod, tilt, turn),
            moved,
            known and not any({"checking", "fault"} & {*p.joints} for p in used),
            all(p.trusted for p in used),
        )

    def where(
        self,
        eye: Eye,
        taken: float,
        size: tuple[int, int],
        spot: tuple[float, float],
        mm: float = FAR,
    ) -> Direction | None:
        """`spot`: in pixels, in a picture of that size. None: he can't tell at all,
        because that eye was never measured at that size, or his head has said
        nothing."""
        lens = self._lenses.get(eye)
        held = self.during(taken - SLACK, taken + LATE + SLACK)
        if lens is None or lens.size != size or held is None:
            return None
        there = place(eye, lens.rays([spot])[0], held.angle, mm)
        x, y, z = there
        return Direction(
            float(np.degrees(np.arctan2(y, x))),
            float(np.degrees(np.arctan2(z, np.hypot(x, y)))),
            look_at(there),
            held.known and held.turned <= STEADY,
            held.checked,
        )
