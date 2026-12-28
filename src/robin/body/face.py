"""A look into 24 lights and two eyebrows, about 25 times a second. No I/O.

Design: body/README.md, "The face". The board has the last word on the lights
(head-controller/README.md, "Signs"), and corrects whatever breaks its rules. So this
keeps to them by itself, and what's drawn is what's seen:

- An open eye always has its least light, except when it's black for a blink.
- A blink is black for three pictures at most, and only after enough light.
- No eye is near white: that's for stills.
- While his lidar turns, his eyes are at least half open, whatever the look: people have
  to see that he senses the room. The owner's decision, 28 Dec 2026.
"""

import math
import random
from collections.abc import Sequence
from dataclasses import replace
from enum import Enum

from robin.body.wire import Blinks, Colour, Eye, EyeLook, Look, Movement
from robin.head_link import DARK, LEFT_EYE, MOUTH, RIGHT_EYE, Rgb, Sign

RING = 8
# The least light of an open ring, all its colours added up (FaceCfg.gold in the board's
# core/config.hpp, eight times), and some to spare for rounding.
LEAST = 8 * (40 + 28)
SPARE = 24
HALF = 0.5  # how far closed his lids may be, together, while his lidar turns
CLOSED = 3  # pictures in a row that a blink is black for. The board allows 200 ms
EARN = 1.0  # s of light between two blinks. The board wants 0.8
STILL = 1.1  # s from the start of a still. The board shows white for 1.0 at least
PICTURE = 0.04  # s
SLOWEST = 5.0  # s for lids to close, or for one look to become the next
FASTEST = 2.0  # movements a second. Faster could be flashing, which harms some people

LISTENING: Colour = (0, 0, 60)  # the middle of the mouth. The board draws its ends
SPEAKING: Colour = (200, 80, 50)
AMBER: Colour = (60, 25, 0)  # trouble, and only that
GOLD = EyeLook().colour

type Light = tuple[float, float, float]
type Ring = list[Light]


class Trouble(Enum):
    """What he shows by himself. The board's own face, one still light in the middle,
    means that the head can't hear the Pi. So neither of these may look like it."""

    AWAY = 0  # can't reach the Mac: all six, breathing slowly
    DEAF = 1  # no microphones: two, still


SIGNS = {Eye.RIGHT: Sign.STILL_RIGHT, Eye.LEFT: Sign.STILL_LEFT}
START = {Eye.RIGHT: RIGHT_EYE, Eye.LEFT: LEFT_EYE}


def _clip(x: float, low: float = 0, high: float = 1) -> float:
    return max(low, min(high, x))


def _channel(x: float) -> float:
    return _clip(x, 0, 255)


def _mix(a: Light, b: Light, part: float) -> Light:
    r, g, b_ = (x + (y - x) * part for x, y in zip(a, b, strict=True))
    return r, g, b_


def _times(x: Light, by: float) -> Light:
    return x[0] * by, x[1] * by, x[2] * by


def _tint(x: Light) -> Light:
    """Paler than this and the board would take the white out itself."""
    r, g, b = x
    most = max(x) / 2
    if b <= r and b <= g:
        return r, g, min(b, most)
    return (min(r, most), g, b) if r <= g else (r, min(g, most), b)


def _whole(x: Light) -> Rgb:
    """The board tints whole numbers, so this has to as well."""
    r, g, b = (int(_clip(round(v), 0, 255)) for v in x)
    r, g, b = _tint((r, g, b))
    return int(r), int(g), int(b)


# ---- one eye ----

# Each light's place, from the top and then clockwise, seen from in front of him. So the
# lights on the right of the picture are on his left.
_PLACES = [math.radians(360 / RING * i) for i in range(RING)]
# 0 at the bottom, 1 at the top. Rounded, so that both sides are exactly alike.
_HEIGHTS = [round((1 + math.cos(a)) / 2, 9) for a in _PLACES]


def _lids(upper: float, lower: float, soft: float) -> list[float]:
    """How much of each light the lids leave. A lid's edge fades the lights it crosses.

    They always leave a trace, most of it near the gap. It's too dim to show, unless
    there's no other light for the eye to have its least from."""
    edge = 0.1 + 0.9 * soft
    top = 1 + edge / 2 - upper * (1 + edge)
    bottom = -edge / 2 + lower * (1 + edge)
    found: list[float] = []
    for height in _HEIGHTS:
        inside = min(top - height, height - bottom) / edge + 0.5
        trace = 1e-3 * math.exp(-10 * abs(height - (top + bottom) / 2))
        found.append(max(_clip(inside), trace))
    return found


def _glance(left: float, up: float, soft: float) -> list[float]:
    """Brightest on the side that he looks towards."""
    far = min(1, math.hypot(left, up))
    towards = math.atan2(left, up)
    sharp = 3 - 2 * soft
    return [
        max((1 - far * (1 - math.cos(a - towards)) / 2) ** sharp, 1e-3) for a in _PLACES
    ]


def _shape(e: EyeLook) -> Ring:
    r, g, b = e.colour
    colour = _tint((_channel(r), _channel(g), _channel(b)))
    if max(colour) < 1:
        colour = GOLD  # black isn't a colour for an open eye
    soft = _clip(e.soft)
    lids = _lids(_clip(e.upper), _clip(e.lower), soft)
    glance = _glance(_clip(e.left, -1), _clip(e.up, -1), soft)
    bright = _clip(e.bright, 0.02)
    return [_times(colour, bright * a * b) for a, b in zip(lids, glance, strict=True)]


def _awake(e: EyeLook) -> EyeLook:
    """The same, but at least half open."""
    upper, lower = _clip(e.upper), _clip(e.lower)
    by = min(1, HALF / max(upper + lower, HALF))
    return replace(e, upper=upper * by, lower=lower * by)


def _enough(ring: Ring) -> Ring:
    """At least the least light, in its own colours and as near its own shape as it can
    be. The brightest reach their limit first, and then the others catch up."""

    def lifted(gain: float) -> Ring:
        return [_times(x, min(gain, 255 / max(*x, 1e-30))) for x in ring]

    if sum(map(sum, ring)) >= LEAST + SPARE:
        return ring
    low, high = 0.0, 40.0  # powers of e
    for _ in range(40):
        middle = (low + high) / 2
        if sum(map(sum, lifted(math.exp(middle)))) >= LEAST + SPARE:
            high = middle
        else:
            low = middle
    return lifted(math.exp(high))


# ---- the mouth ----


def amber(x: Rgb) -> bool:
    """Could this be taken for one of the trouble lights?"""
    r, g, b = x
    return b * 8 < r and r <= 4 * g <= 3 * r


def _not_amber(x: Rgb) -> Rgb:
    """Amber in the mouth means trouble, so a look's own amber turns a little pink."""
    return (x[0], x[1], math.ceil(x[0] / 4)) if amber(x) else x


def _trouble(which: Trouble, now: float) -> list[Rgb]:
    if which is Trouble.DEAF:
        return [AMBER if i in (1, 4) else (0, 0, 0) for i in range(6)]
    level = 0.7 + 0.3 * math.sin(2 * math.pi * now / 4)
    return [_whole(_times(AMBER, level))] * 6


# ---- blinking ----


class Lids:
    """When he blinks, and how far closed his lids are in this picture."""

    def __init__(self, rng: random.Random) -> None:
        self._random = rng
        self._blinks = Blinks()
        self._next: float | None = None  # not planned yet
        self._steps: list[float] = []  # how far closed, in the pictures to come
        self._eyes: tuple[Eye, ...] = ()
        self._dark = dict.fromkeys(Eye, 0.0)  # when each eye was last not simply lit

    def change(self, blinks: Blinks, now: float) -> None:
        """Looks may change more often than he blinks. So a blink that's due already can
        come sooner because of a new look, but never later."""
        if blinks != self._blinks:
            due, self._blinks = self._next, blinks
            self._next = self._plan(now)
            if due is not None and blinks.every > 0:
                self._next = min(due, self._next)

    def _plan(self, now: float) -> float:
        b = self._blinks
        if b.every <= 0:
            return math.inf
        vary = _clip(b.vary)
        return now + b.every * self._random.uniform(1 - vary, 1 + vary)

    def step(self, now: float, lit: dict[Eye, bool]) -> dict[Eye, float]:
        """`lit`: which eyes people can see open now, as the board has confirmed."""
        if self._next is None:
            self._next = self._plan(now)
        for eye in Eye:
            if not lit[eye]:
                self._dark[eye] = now
        if self._steps and not all(lit[eye] for eye in self._eyes):
            self._steps = []  # they start again lit
        if not self._steps:
            eyes = (self._blinks.eye,) if self._blinks.eye else tuple(Eye)
            ready = all(now - self._dark[eye] >= EARN for eye in eyes)
            if now < self._next or not ready:
                return dict.fromkeys(Eye, 0.0)
            n = max(1, round(_clip(self._blinks.slow, 0, SLOWEST) / PICTURE))
            closing = [(i + 1) / (n + 1) for i in range(n)]
            self._steps = [*closing, *[1.0] * CLOSED, *reversed(closing)]
            self._eyes = eyes
        closed = self._steps.pop(0)
        for eye in self._eyes:
            self._dark[eye] = now
        if not self._steps:
            self._next = self._plan(now)
        return {eye: closed if eye in self._eyes else 0.0 for eye in Eye}


# ---- all of it ----


class Face:
    def __init__(self, rng: random.Random) -> None:
        self._look = Look()
        self._sensing = False
        self._since = -math.inf  # when it was asked for
        self._from: dict[Eye, Ring] | None = None  # what it's changing from
        self._mouth_from: Ring | None = None
        self._drawn: dict[Eye, Ring] = {e: _shape(EyeLook()) for e in Eye}
        self._mouth: Ring = [(0, 0, 0)] * 6
        self._lids = Lids(rng)
        self._random = rng
        self._phases = [rng.uniform(0, 1) for _ in range(RING)]
        self._voice = 0.0
        self._still = dict.fromkeys(Eye, -math.inf)  # when each one's last still began
        self._stills = Sign(0)

    def show(self, look: Look, now: float) -> None:
        self._look, self._since = look, now
        self._from, self._mouth_from = self._drawn, self._mouth
        self._lids.change(look.blinks, now)

    @property
    def brows(self) -> tuple[int, int]:
        """The eyebrow moves smoothly by itself, so this doesn't take steps there."""
        left, right = (round(_clip(b, -90, 90)) for b in self._look.brows)
        return left, right

    def draw(
        self,
        now: float,
        signs: Sign,
        seen: bool,
        voice: float = 0,
        trouble: Trouble | None = None,
        sensing: bool = False,
    ) -> Sequence[Rgb]:
        """The next picture, for a command that asks for `signs`. `seen`: does the head
        confirm that the eyes are open? `voice`: how loud he's speaking, 0 to 1.
        `sensing`: does his lidar turn?"""
        lights = list(DARK)
        if sensing and not self._sensing:
            self._from = None  # it may have been almost closed
        self._sensing = sensing
        self._draw_eyes(now, signs, seen, lights)
        self._draw_mouth(now, signs, voice, trouble, lights)
        return lights

    def _changed(self, now: float) -> float:
        """How far he has got from the last look to this one."""
        change = _clip(self._look.change, 0, SLOWEST)
        return 1 if now - self._since >= change else (now - self._since) / change

    def _draw_eyes(self, now: float, signs: Sign, seen: bool, out: list[Rgb]) -> None:
        look, part, levels = self._look, self._changed(now), self._levels(now)
        eyes = {Eye.RIGHT: look.right, Eye.LEFT: look.left}
        if self._sensing:
            eyes = {eye: _awake(e) for eye, e in eyes.items()}
        drawn: dict[Eye, Ring] = {}
        lit: dict[Eye, bool] = {}
        for eye, e in eyes.items():
            ring = [_times(x, v) for x, v in zip(_shape(e), levels, strict=True)]
            if self._from:
                old = self._from[eye]
                ring = [_mix(a, b, part) for a, b in zip(old, ring, strict=True)]
            drawn[eye] = ring
            if signs & SIGNS[eye] and not self._stills & SIGNS[eye]:
                self._still[eye] = now
            white = bool(signs & SIGNS[eye]) or now - self._still[eye] < STILL
            lit[eye] = seen and Sign.EYES in signs and not white
        self._stills = signs
        self._drawn = drawn
        closed = self._lids.step(now, lit)
        if Sign.EYES not in signs:
            return
        for eye, e in eyes.items():
            if closed[eye] == 1:
                continue  # black
            upper, lower = _clip(e.upper), _clip(e.lower)
            ring = drawn[eye]
            if closed[eye]:
                upper += max(0, 1 - lower - upper) * closed[eye]
                lids = _lids(upper, lower, _clip(e.soft))
                ring = [_times(x, v) for x, v in zip(ring, lids, strict=True)]
            whole = [_whole(x) for x in _enough([_tint(x) for x in ring])]
            out[START[eye] : START[eye] + RING] = whole

    def _levels(self, now: float) -> list[float]:
        look = self._look
        turn = now * _clip(look.pace, 0, FASTEST)
        match look.movement:
            case Movement.STEADY:
                return [1.0] * RING
            case Movement.BREATHING:
                return [0.7 + 0.3 * math.cos(2 * math.pi * turn)] * RING
            case Movement.SHIMMERING:  # each light at its own moment
                return [
                    0.75 + 0.25 * math.sin(2 * math.pi * (turn + p))
                    for p in self._phases
                ]

    def _draw_mouth(
        self,
        now: float,
        signs: Sign,
        voice: float,
        trouble: Trouble | None,
        out: list[Rgb],
    ) -> None:
        # It opens at once and closes a little later, or it would only flash.
        self._voice = max(_clip(voice), self._voice * 0.7)
        if self._voice < 0.02:
            self._voice = 0.0
        look = self._look.mouth
        ring: Ring
        if Sign.EARS not in signs and not self._voice:
            ring = [(0, 0, 0)] * 6
        elif look is not None:
            ring = [(_channel(r), _channel(g), _channel(b)) for r, g, b in look]
        elif self._voice:
            wide = 0.5 + 2.5 * self._voice  # lights, either side of the middle
            level = 0.3 + 0.7 * self._voice * self._random.uniform(0.85, 1)
            ring = [
                _times(SPEAKING, level * _clip(wide + 0.5 - abs(i - 2.5)))
                for i in range(6)
            ]
        else:
            ring = [LISTENING] * 6
        if self._mouth_from and look is not None and Sign.EARS in signs:
            part = self._changed(now)
            old = self._mouth_from
            ring = [_mix(a, b, part) for a, b in zip(old, ring, strict=True)]
        self._mouth = ring
        whole = [_not_amber(_colour(x)) for x in ring]
        if trouble is not None:
            whole = _trouble(trouble, now)
        out[MOUTH + 1 : MOUTH + 7] = whole


def _colour(x: Light) -> Rgb:
    r, g, b = (int(_clip(round(v), 0, 255)) for v in x)
    return r, g, b
