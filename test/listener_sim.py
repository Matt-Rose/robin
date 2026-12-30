"""Someone listening on the wire, who can also see the lights. It judges the Pi's side
in every simulated run, and is the one part here that everything else rests on.

Each byte is judged as it leaves, by what the simulated lights show at that moment, and
by the time written inside the sound or picture when it was made. It never asks the
program what it believes.
"""

import struct
from typing import TYPE_CHECKING

from robin.body.face import amber
from robin.body.wire import (
    DEPTH,
    GYRO,
    HEADER,
    LIDAR,
    SOUND,
    STILL,
    VIDEO,
)
from robin.head_link import Rgb, Sign

if TYPE_CHECKING:
    from body_sim import World


_TRUTH = struct.Struct("<dd")  # inside every made-up sound and picture: when, twice


def made(taken: float, size: int) -> bytes:
    """Sound or a picture that says, all through, when it was made."""
    return _TRUTH.pack(taken, taken) * (size // _TRUTH.size)


def own_face(lights: list[Rgb]) -> bool:
    """The board's: one amber light in the middle of the mouth. It can't hear the Pi, so
    dark eyes aren't blinking."""
    dark = (0, 0, 0)
    return lights[16:] == [dark] * 3 + [(60, 25, 0)] + [dark] * 4


def seen(lights: list[Rgb]) -> Sign:
    """What a person can tell from the lights, by the head's README, "Signs"."""
    signs = Sign(0)
    right, left, mouth = lights[0:8], lights[8:16], lights[16:24]
    if all(b > 0 and r == g == 0 for r, g, b in (mouth[0], mouth[7])):
        signs |= Sign.EARS
    if any(map(any, right)) and any(map(any, left)):
        signs |= Sign.EYES
    for ring, sign in ((right, Sign.STILL_RIGHT), (left, Sign.STILL_LEFT)):
        if all(r == g == b > 0 for r, g, b in ring):
            signs |= sign
    return signs


def sweeping(lights: list[Rgb]) -> bool:
    """The updating light: one bright amber light on the mouth. The head's own face has
    one too, half as bright. The head lets a still's white eye finish its second under
    an update, so the eyes don't count."""
    lit = [x for x in lights[16:24] if any(x)]
    return len(lit) == 1 and amber(lit[0]) and lit[0][0] > 90


def stands_for(kind: int, flags: int) -> Sign:
    """The light that a message of this kind needs."""
    if kind == SOUND:
        return Sign.EARS
    if kind == VIDEO:
        return Sign.EYES
    return Sign.STILL_LEFT if flags & 2 else Sign.STILL_RIGHT


BEFORE_SOUND = 2  # bytes of direction, ahead of the sound itself


class Listener:
    """Someone listening on the wire, who can also see the lights."""

    def __init__(self, world: World) -> None:
        self._w = world
        self._buffer = bytearray()
        self._last = -1.0  # when the last piece of sound was taken

    def hear(self, part: bytes) -> None:
        self._buffer += part
        kinds: set[int] = set()
        while len(self._buffer) >= HEADER.size:
            kind, _, flags, length, _ = HEADER.unpack_from(self._buffer)
            whole = len(self._buffer) >= HEADER.size + length
            if kind in (LIDAR, GYRO, DEPTH):
                by_ears = kind == GYRO and Sign.EARS in self._w.visible
                sign = Sign.EARS if by_ears else Sign.EYES
                self._w.need(sign, f"{self._w.ms} ms: the room left without {sign!r}")
            if kind in (SOUND, VIDEO, STILL):
                self._judge(kind, flags, whole, length)
                kinds.add(kind)
            if not whole:
                break
            del self._buffer[: HEADER.size + length]

    def _judge(self, kind: int, flags: int, whole: bool, length: int) -> None:
        w = self._w
        w.left[kind] += whole
        if kind == SOUND and whole:
            at = _TRUTH.unpack_from(self._buffer, HEADER.size + BEFORE_SOUND)[0]
            if at <= self._last:
                w.wrong.append(f"{w.ms} ms: sound from {at} s, again or out of order")
            self._last = at
        sign = stands_for(kind, flags)
        w.need(sign, f"{w.ms} ms: {sign!r} left without its light")
        if not whole:
            return
        start = HEADER.size + (BEFORE_SOUND if kind == SOUND else 4)
        taken = _TRUTH.unpack_from(self._buffer, start)[0]
        if kind != SOUND and w.was_out(taken):
            return
        if not any(name <= taken + 1e-9 for name in w.names):
            w.wrong.append(f"{w.ms} ms: {sign!r} from {taken} s, before his name")
        last = max((n for n in w.names if n <= taken + 1e-9), default=0)
        if any(last < closed < taken for closed in w.closed):
            w.wrong.append(f"{w.ms} ms: {sign!r} from {taken} s, after he'd closed")
        if kind != SOUND and taken < w.since[sign]:
            w.wrong.append(f"{w.ms} ms: {sign!r} taken at {taken} s, before its light")
