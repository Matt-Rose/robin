"""What crosses between the Pi and the Mac, for both of them. Design: body/README.md.

Each message is a 16-byte header and a body. Sound and pictures are bytes. Everything
else is a small JSON object with the fields below, all of them, and no others.

To add a message, add a class with a number of its own and put it in KINDS. If an older
program would misread the result, raise VERSION. Never change the header, Hello or
Refused: they are how two versions tell each other that they differ.
"""

import json
import math
import struct
from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Any, ClassVar, NoReturn

VERSION = 1
LONGEST = 1 << 16  # bytes in one message. A picture is sent in pieces
HEADER = struct.Struct("<BBHIQ")  # kind, version, flags, length, us on the Pi's clock

RATE = 16000  # sound to the Mac: samples a second, one channel, 16 bits
PIECE = 0.02  # s of sound in one message
CHUNK = 16_000  # bytes of a picture in one message. Two must fit in the gate's ROOM
ALIVE = 0.5  # s. Each side says something at least this often, on both connections
SILENCE = 1.5  # s. Longer than this without a word, and the other side has gone


class BadMessage(Exception):
    """The other side isn't making sense. Hang up."""


class WrongVersion(BadMessage):
    def __init__(self, theirs: int) -> None:
        super().__init__(f"it speaks version {theirs} and this is version {VERSION}")


class Eye(StrEnum):
    RIGHT = "right"
    LEFT = "left"


class Channel(StrEnum):
    TALK = "talk"  # sound and messages
    PICTURES = "pictures"  # apart, so that a picture never holds up a word


# ---- sound and pictures: only gate.py may send these ----


@dataclass(frozen=True)
class Sound:
    data: bytes
    taken: float  # when its first sample was heard, in s on the Pi's clock
    while_speaking: bool = False  # it may have his own voice in it


@dataclass(frozen=True)
class Chunk:
    """Part of a picture. The parts come in order. A new number means that the picture
    before it was given up."""

    data: bytes
    taken: float
    picture: int
    eye: Eye
    still: bool
    last: bool


# ---- either way ----


@dataclass(frozen=True)
class Alive:
    kind: ClassVar[int] = 4


# ---- from the Pi ----


@dataclass(frozen=True)
class Hello:
    kind: ClassVar[int] = 1
    body: str  # must be the name that its certificate is known by
    channel: str
    session: str  # the same on both connections
    program: str  # its version, so that the Mac can say that it's old


@dataclass(frozen=True)
class Woken:
    kind: ClassVar[int] = 5
    direction: float | None  # where the voice came from: degrees, left is +
    score: float


@dataclass(frozen=True)
class Asleep:
    kind: ClassVar[int] = 6
    why: str


@dataclass(frozen=True)
class Open:
    """Which signs people can now see. Numbered as in head_link.Sign."""

    kind: ClassVar[int] = 7
    signs: int


@dataclass(frozen=True)
class NoStill:
    kind: ClassVar[int] = 8
    eye: str
    why: str


@dataclass(frozen=True)
class Trouble:
    """A part has gone, or is back. `why` is empty when it's back."""

    kind: ClassVar[int] = 9
    part: str
    why: str


# ---- from the Mac ----


@dataclass(frozen=True)
class Welcome:
    kind: ClassVar[int] = 2


@dataclass(frozen=True)
class Refused:
    kind: ClassVar[int] = 3
    why: str


@dataclass(frozen=True)
class Stay:
    """Don't fall asleep yet. This can't wake him: nothing here can."""

    kind: ClassVar[int] = 32
    seconds: float


@dataclass(frozen=True)
class Sleep:
    kind: ClassVar[int] = 33


@dataclass(frozen=True)
class Eyes:
    """Open one for video, or neither."""

    kind: ClassVar[int] = 34
    eye: Eye | None


@dataclass(frozen=True)
class Still:
    kind: ClassVar[int] = 35
    eye: Eye


type FromPi = Hello | Alive | Woken | Asleep | Open | NoStill | Trouble
type FromMac = Welcome | Refused | Alive | Stay | Sleep | Eyes | Still
type Plain = FromPi | FromMac
type Message = Plain | Sound | Chunk

SOUND, VIDEO, STILL = 64, 65, 66
KINDS: dict[int, type[Plain]] = {
    c.kind: c
    for c in (
        *(Hello, Welcome, Refused, Alive, Woken, Asleep, Open, NoStill, Trouble),
        *(Stay, Sleep, Eyes, Still),
    )
}
_PICTURE = struct.Struct("<I")  # its number, ahead of the bytes
_LAST, _LEFT = 1, 2  # flags of a picture
_WHILE_SPEAKING = 1  # flag of sound


def encode(m: Message, now: float = 0) -> bytes:
    """`now` is for messages from the Pi that don't carry a time of their own."""
    flags = 0
    match m:
        case Sound():
            kind, body, now = SOUND, m.data, m.taken
            flags = _WHILE_SPEAKING * m.while_speaking
        case Chunk():
            kind, body = STILL if m.still else VIDEO, _PICTURE.pack(m.picture) + m.data
            now, flags = m.taken, _LAST * m.last | _LEFT * (m.eye is Eye.LEFT)
        case _:
            kind = m.kind
            values = {f.name: getattr(m, f.name) for f in fields(m)}
            body = json.dumps(values, allow_nan=False).encode()
    if len(body) > LONGEST:
        raise ValueError(f"{len(body)} bytes is too long for one message")
    return HEADER.pack(kind, VERSION, flags, len(body), round(now * 1e6)) + body


def _refuse(text: str) -> NoReturn:
    raise ValueError(text)


def _value(wanted: object, x: Any) -> Any:
    """`x`, if it's what a field of this type may hold. JSON can't say 1.0, only 1."""
    if wanted is str and isinstance(x, str):
        return x
    if wanted == Eye | None and x is None or wanted == float | None and x is None:
        return None
    if wanted in (Eye, Eye | None):
        return Eye(x)
    if isinstance(x, bool):
        raise ValueError(x)
    if wanted is int and isinstance(x, int):
        return x
    if wanted in (float, float | None) and isinstance(x, int | float):
        if math.isfinite(x):
            return float(x)
    raise ValueError(x)


def _parse(kind: int, flags: int, body: bytes, taken: float) -> Message:
    if kind == SOUND:
        return Sound(body, taken, bool(flags & _WHILE_SPEAKING))
    if kind in (VIDEO, STILL):
        return Chunk(
            body[_PICTURE.size :],
            taken,
            _PICTURE.unpack_from(body)[0],
            Eye.LEFT if flags & _LEFT else Eye.RIGHT,
            kind == STILL,
            bool(flags & _LAST),
        )
    c = KINDS[kind]
    values: Any = json.loads(body, parse_constant=_refuse)
    names = {f.name: f.type for f in fields(c)}
    if not isinstance(values, dict) or values.keys() != names.keys():
        raise ValueError("wrong fields")
    return c(**{name: _value(t, values[name]) for name, t in names.items()})


class Decoder:
    """Bytes in, messages out. After it has raised, hang up."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[Message]:
        self._buffer += data
        found: list[Message] = []
        while len(self._buffer) >= HEADER.size:
            kind, version, flags, length, us = HEADER.unpack_from(self._buffer)
            if version != VERSION and kind != Refused.kind:
                raise WrongVersion(version)
            if length > LONGEST:
                raise BadMessage(f"a message of {length} bytes")
            end = HEADER.size + length
            if len(self._buffer) < end:
                break
            body = bytes(self._buffer[HEADER.size : end])
            del self._buffer[:end]
            try:
                found.append(_parse(kind, flags, body, us / 1e6))
            except (
                ValueError,  # bad text and bad JSON too
                KeyError,
                TypeError,
                OverflowError,
                RecursionError,
                struct.error,
            ) as e:
                raise BadMessage(f"message {kind}: {e!r}") from e
        return found
