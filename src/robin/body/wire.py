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
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from enum import StrEnum
from types import UnionType
from typing import Any, ClassVar, NoReturn, TypeAliasType, get_args, get_origin

VERSION = 7
LONGEST = 1 << 16  # bytes in one message. A picture is sent in pieces
HEADER = struct.Struct("<BBHIQ")  # kind, version, flags, length, us on the Pi's clock

RATE = 16000  # sound to the Mac: samples a second, one channel, 16 bits
VOICE_RATE = 48000  # his voice, likewise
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


# ---- a look. Only numbers, so his character stays out of this repository ----

type Colour = tuple[int, int, int]  # red, green, blue, 0 to 255


class Movement(StrEnum):
    STEADY = "steady"
    BREATHING = "breathing"
    SHIMMERING = "shimmering"


@dataclass(frozen=True)
class EyeLook:
    """One ring. Except for the colour, 0 to 1 unless it says otherwise."""

    colour: Colour = (110, 77, 0)
    bright: float = 1
    upper: float = 0  # how far each lid is closed
    lower: float = 0
    left: float = 0  # which way it glances: -1 to 1, his own left and up are +
    up: float = 0
    soft: float = 0.3  # the edges of the lids and of the glance


@dataclass(frozen=True)
class Blinks:
    every: float = 5  # s from one to the next. 0: he doesn't
    vary: float = 0.5  # 0: like clockwork. 1: anything from none to twice that
    slow: float = 0.04  # s for the lids to close, and again to open
    eye: Eye | None = None  # one only, or both


@dataclass(frozen=True)
class Look:
    """How he looks until the next one. face.py draws it."""

    kind: ClassVar[int] = 36
    right: EyeLook = field(default_factory=EyeLook)
    left: EyeLook = field(default_factory=EyeLook)
    movement: Movement = Movement.STEADY
    pace: float = 0.25  # times a second
    change: float = 0.3  # s to get here from the last look
    blinks: Blinks = field(default_factory=Blinks)
    # The six middle lights, from his right to his left. None: what the mouth does by
    # itself, by whether he's listening or speaking
    mouth: tuple[Colour, Colour, Colour, Colour, Colour, Colour] | None = None
    brows: tuple[float, float] = (0, 0)  # left, right: degrees from level


class Channel(StrEnum):
    TALK = "talk"  # sound and messages
    PICTURES = "pictures"  # apart, so that a picture never holds up a word


# ---- sound and pictures: only gate.py may send these ----


@dataclass(frozen=True)
class Sound:
    data: bytes
    taken: float  # when its first sample was heard, in s on the Pi's clock
    while_speaking: bool = False  # it may have his own voice in it
    # What the sound chip said at the time, his own voice included. None: nothing
    speech: bool | None = None  # is somebody speaking?
    direction: float | None = None  # where from: degrees, left is +. As in Woken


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


# ---- his voice ----


@dataclass(frozen=True)
class Voice:
    """The next piece of what he's saying, at VOICE_RATE. Any length."""

    data: bytes


# ---- either way ----


@dataclass(frozen=True)
class Alive:
    kind: ClassVar[int] = 4


@dataclass(frozen=True)
class Ping:
    """From the Mac, to time the connection. It's answered at once, and that's all."""

    kind: ClassVar[int] = 48
    number: int


# ---- from the Pi ----


@dataclass(frozen=True)
class Pong:
    kind: ClassVar[int] = 15
    number: int  # the Ping's
    at: float  # on the Pi's clock, when it was answered


@dataclass(frozen=True)
class Hello:
    kind: ClassVar[int] = 1
    body: str  # must be the name that its certificate is known by
    channel: str
    session: str  # the same on both connections
    program: str  # its version, so that the Mac can say that it's old


@dataclass(frozen=True)
class Woken:
    """Someone said his name, and he's awake. He may have been already."""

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
class Seen:
    """Something wrong with a part, now or earlier. The words are in symptoms.py. Here
    they're only text, so a newer Pi may say something that an older Mac never heard."""

    part: str
    side: str  # his own left and right. "": there's only one
    what: str
    there: bool  # now
    times: int  # how often it has begun since the program's start
    ago: tuple[float, ...]  # s since each of the last few began, the newest first


@dataclass(frozen=True)
class Missed:
    """Readings that never came, since the program's start."""

    part: str
    side: str
    count: int


@dataclass(frozen=True)
class Trouble:
    """All that's wrong with him, as far as the Pi can see. Sent whole when any of it
    changes, and on calling. For faults.py."""

    kind: ClassVar[int] = 9
    run: str  # another after each start of the program, when the counts begin again
    seen: tuple[Seen, ...]
    unsure: tuple[str, ...]  # parts that can't be asked now. They may not be well
    missed: tuple[Missed, ...]
    up: float  # s since the program's start
    releases: int  # how often the motors' relay has let go in that time
    release: int  # ms that it took, the last time


type Three = tuple[float, float, float]  # nod, roll, turn. Up, left and left are +


@dataclass(frozen=True)
class Pose:
    """How the head is. Sent when that changes."""

    kind: ClassVar[int] = 10
    angle: Three
    joints: tuple[str, str, str]  # head_link.Joint, in small letters
    trusted: bool  # may the angles be used to say where the camera points?
    moved: (
        bool  # someone has just moved it by hand. Until it's false, `move` is ignored
    )


class Said(StrEnum):
    STARTED = "started"
    ENDED = "ended"
    STOPPED = "stopped"  # before its end: by his name, by the Mac, or by a fault


@dataclass(frozen=True)
class Speaking:
    """How far he has got with something that the Mac gave him to say."""

    kind: ClassVar[int] = 11
    number: int  # as in Speak
    what: Said
    played: float  # s of it that people have heard
    delay: float | None  # s from Speak.answers to the first sound


class Stage(StrEnum):
    WAITING = "waiting"  # he hasn't looked yet, or is looking
    FINE = "fine"  # he has looked, and there's nothing to install
    READY = "ready"  # fetched, and waiting until nobody needs him
    STARTING = "starting"  # as soon as the Mac has noted it and the light shows
    APPLYING = "applying"
    TROUBLE = "trouble"


@dataclass(frozen=True)
class Package:
    name: str
    old: str  # "": it wasn't there
    new: str


@dataclass(frozen=True)
class Update:
    """How far he is with updating himself. Sent when that changes, and on calling."""

    kind: ClassVar[int] = 12
    stage: Stage
    id: str  # of these packages together
    packages: tuple[Package, ...]
    why: str  # the trouble, or what it waits for
    last: str  # the id of the last one that went in whole
    card: str  # which card he runs from
    looked: float  # s ago that he last looked for any. Below 0: not since the start


class Step(StrEnum):
    """What his battery still lets him do. In order: each goes further than the last."""

    FINE = "fine"
    ASK = "ask"  # he needs a charge soon
    PARKED = "parked"  # he won't drive until he has been charged
    SLEEP = "sleep"  # as soon as he has said goodbye, he switches himself off


@dataclass(frozen=True)
class Kept:
    """For the Mac to write down and give back, because the Pi remembers nothing. It
    means nothing to the Mac."""

    boot: int  # the safety controller's, which tells whether he was switched off since
    uptime: float  # s, the safety controller's
    left: float | None  # Ah. None: unknown
    owed: float  # Ah that have to go in before he may drive


@dataclass(frozen=True)
class Charge:
    """His battery. Sent when anything but `kept` changes, on calling, and every minute.
    Never sent by a body without a safety controller, which runs from the mains."""

    kind: ClassVar[int] = 13
    step: Step
    left: float | None  # of a full battery, 0 to 1. None: unknown, so say so
    charging: bool  # is the charger plugged in?
    asking: bool  # he has just started: answer with what you kept. See battery_log.py
    kept: Kept


type Two = tuple[float, float]  # left, right: his own


@dataclass(frozen=True)
class Wheels:
    """What his wheels do, and why they don't. 20 times a second while the motors have
    power, and twice while they haven't. To keep him moving, answer each with a Drive.
    The words are safety_link's, in small letters."""

    kind: ClassVar[int] = 14
    at: float  # when it was so, in s on the Pi's clock. For `seen`, below
    state: str
    waits: str  # why he may not drive now, whatever he's asked. "": he may
    stop: int  # the number of this stop, for Clear. 0: he isn't stopped
    because: tuple[str, ...]  # what stopped him
    needs: str  # what has to happen before Clear can work. "": nothing
    limits: tuple[str, ...]  # what holds his speed down
    speed: Two  # mm/s, as his wheels report it
    odometer: Two  # mm. From anywhere, and afresh when `boot` changes
    boot: int
    clear_mm: int  # to the nearest thing ahead of the bumper. 4000: nothing
    battery_mv: int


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


@dataclass(frozen=True)
class Move:
    """Turn the head. The board limits both, and eases it."""

    kind: ClassVar[int] = 37
    angle: Three
    speed: Three  # at most, degrees a second


@dataclass(frozen=True)
class Speak:
    """Something to say. Its Voice follows, and then SpeakEnd. It's said after whatever
    he's still saying."""

    kind: ClassVar[int] = 38
    number: int  # the Mac's own, to know it by in Speaking
    answers: float | None  # when the sentence that it answers ended, on the Pi's clock
    named: bool  # "Hello Robin" is in it. Then nobody can wake or stop him by it


@dataclass(frozen=True)
class SpeakEnd:
    kind: ClassVar[int] = 39


@dataclass(frozen=True)
class Hush:
    """Stop talking, at once, and forget whatever was still to be said."""

    kind: ClassVar[int] = 40


@dataclass(frozen=True)
class Held:
    """A version that mustn't be installed. A later one may."""

    name: str
    version: str


@dataclass(frozen=True)
class Updates:
    """What the Mac says about updates. He installs none until he has heard this."""

    kind: ClassVar[int] = 41
    held: tuple[Held, ...]
    now: bool  # don't wait until he has been asleep for long
    noted: str  # the id that the Mac has written down, in case he doesn't come back


@dataclass(frozen=True)
class Counted:
    """The answer to a Charge that was `asking`. Until then he won't drive."""

    kind: ClassVar[int] = 42
    kept: Kept | None  # None: this body's battery is new to the Mac


@dataclass(frozen=True)
class Drive:
    """Move like this for a moment. Without another he stops by himself: reins.LASTS.
    Speed 0 holds him still, and doesn't keep the motors' power on."""

    kind: ClassVar[int] = 43
    seen: float  # `at` of the newest Wheels that the Mac has. It shows how old this is
    speed: float  # mm/s, forwards is +
    turn: float  # rad/s, to his left is +


@dataclass(frozen=True)
class Arm:
    """Give the motors power, which takes 1 to 1.5 s. A Drive does so too."""

    kind: ClassVar[int] = 44
    seen: float


@dataclass(frozen=True)
class Clear:
    """Somebody, or something, has decided that this stop is over. That alone never
    moves him."""

    kind: ClassVar[int] = 45
    seen: float
    stop: int  # as in Wheels


@dataclass(frozen=True)
class Allow:
    """An adult says that he may drive, until he's switched off, or that he may not.
    Never sent by a program on its own account."""

    kind: ClassVar[int] = 46
    yes: bool


class Health(StrEnum):
    OK = "ok"
    TROUBLE = "trouble"
    DOWN = "down"


@dataclass(frozen=True)
class Claude:
    """Whether Claude answers, for the light on his back. From real calls. It goes dark
    after 15 minutes without another, so say it again within 10."""

    kind: ClassVar[int] = 47
    health: Health


# ---- between the two programs on the Pi. The gate refuses it from the Mac ----


@dataclass(frozen=True)
class Permit:
    """The main program says that he may drive, until then. See drive.py."""

    kind: ClassVar[int] = 96
    until: float  # on the Pi's clock. 0: he may not
    wifi: Health
    mac: Health
    claude: Health | None  # None: the Mac hasn't said lately


type Driving = Drive | Arm | Clear  # passed on to drive.py
type State = Hello | Alive | Woken | Asleep | Open | NoStill | Trouble | Pose
type FromPi = State | Speaking | Update | Charge | Wheels | Pong
type Saying = Speak | Voice | SpeakEnd | Hush
# What the Mac may ask
type Head = Eyes | Still | Look | Move
type Wish = Stay | Sleep | Head | Saying | Updates | Counted | Driving | Allow | Claude
type FromMac = Welcome | Refused | Alive | Ping | Wish
type Message = FromPi | FromMac | Sound | Chunk | Permit

SOUND, VIDEO, STILL, VOICE = 64, 65, 66, 67
KINDS: dict[int, Any] = {  # those that are JSON
    c.kind: c
    for c in (
        *(
            Ping,
            Pong,
            Hello,
            Welcome,
            Refused,
            Alive,
            Woken,
            Asleep,
            Open,
            NoStill,
            Trouble,
        ),
        *(Pose, Stay, Sleep, Eyes, Still, Look, Move),
        *(Speaking, Speak, SpeakEnd, Hush, Update, Updates, Charge, Counted),
        *(Wheels, Drive, Arm, Clear, Allow, Claude, Permit),
    )
}
_PICTURE = struct.Struct("<I")  # its number, ahead of the bytes
_LAST, _LEFT = 1, 2  # flags of a picture
_FROM = struct.Struct("<h")  # a voice's direction, in 0.1 degrees, ahead of the sound
_WHILE_SPEAKING, _ASKED, _SPEECH, _DIRECTED = 1, 2, 4, 8  # flags of sound


def encode(m: Message, now: float = 0) -> bytes:
    """`now` is for messages from the Pi that don't carry a time of their own."""
    flags = 0
    match m:
        case Sound():
            kind, now = SOUND, m.taken
            body = _FROM.pack(round((m.direction or 0) * 10)) + m.data
            flags = (
                _WHILE_SPEAKING * m.while_speaking
                | _ASKED * (m.speech is not None)
                | _SPEECH * bool(m.speech)
                | _DIRECTED * (m.direction is not None)
            )
        case Chunk():
            kind, body = STILL if m.still else VIDEO, _PICTURE.pack(m.picture) + m.data
            now, flags = m.taken, _LAST * m.last | _LEFT * (m.eye is Eye.LEFT)
        case Voice():
            kind, body = VOICE, m.data
        case _:
            kind = m.kind
            body = json.dumps(asdict(m), allow_nan=False).encode()
    if len(body) > LONGEST:
        raise ValueError(f"{len(body)} bytes is too long for one message")
    return HEADER.pack(kind, VERSION, flags, len(body), round(now * 1e6)) + body


def _refuse(text: str) -> NoReturn:
    raise ValueError(text)


def _value(wanted: Any, x: Any) -> Any:
    """`x`, if it's what a field of this type may hold. JSON can't say 1.0, only 1."""
    if isinstance(wanted, TypeAliasType):
        wanted = wanted.__value__
    if get_origin(wanted) is UnionType:  # always something or None
        [wanted] = [t for t in get_args(wanted) if t is not type(None)]
        return None if x is None else _value(wanted, x)
    if get_origin(wanted) is tuple:
        if not isinstance(x, list):
            raise ValueError(x)
        parts: list[Any] = x
        if get_args(wanted)[1:] == (Ellipsis,):  # any number of the same
            return tuple(_value(get_args(wanted)[0], v) for v in parts)
        return tuple(_value(t, v) for t, v in zip(get_args(wanted), parts, strict=True))
    if is_dataclass(wanted):
        return _object(wanted, x)
    if wanted in (str, bool) and isinstance(x, wanted):
        return x
    if isinstance(x, str) and issubclass(wanted, StrEnum):
        return wanted(x)
    if isinstance(x, bool):
        raise ValueError(x)
    if wanted is int and isinstance(x, int):
        return x
    if wanted is float and isinstance(x, int | float) and math.isfinite(x):
        return float(x)
    raise ValueError(x)


def _object(c: Any, x: Any) -> Any:
    names = {f.name: f.type for f in fields(c)}
    if not isinstance(x, dict) or x.keys() != names.keys():
        raise ValueError("wrong fields")
    values: dict[str, Any] = x
    return c(**{name: _value(t, values[name]) for name, t in names.items()})


def _parse(kind: int, flags: int, body: bytes, taken: float) -> Message:
    if kind == SOUND:
        [tenths] = _FROM.unpack_from(body)
        return Sound(
            body[_FROM.size :],
            taken,
            bool(flags & _WHILE_SPEAKING),
            bool(flags & _SPEECH) if flags & _ASKED else None,
            tenths / 10 if flags & _DIRECTED else None,
        )
    if kind in (VIDEO, STILL):
        return Chunk(
            body[_PICTURE.size :],
            taken,
            _PICTURE.unpack_from(body)[0],
            Eye.LEFT if flags & _LEFT else Eye.RIGHT,
            kind == STILL,
            bool(flags & _LAST),
        )
    if kind == VOICE:
        if len(body) % 2:
            raise ValueError("half a sample")
        return Voice(body)
    return _object(KINDS[kind], json.loads(body, parse_constant=_refuse))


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
