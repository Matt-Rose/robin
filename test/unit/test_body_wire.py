"""The messages between the Pi and the Mac, and what happens to nonsense."""

import json
import random
from dataclasses import asdict
from typing import TypeAliasType, get_args

import pytest
from body_sim import World

from robin.body.gate import Picture
from robin.body.mac import Assembler, Connected
from robin.body.wire import (
    DEPTH,
    HEADER,
    HIMSELF,
    KINDS,
    VERSION,
    VOICE,
    Alive,
    Allow,
    Arm,
    Asleep,
    BadMessage,
    Blinks,
    Channel,
    Charge,
    Chunk,
    Claude,
    Clear,
    Counted,
    Decoder,
    Devices,
    Drive,
    Eye,
    EyeLook,
    Eyes,
    FromMac,
    FromPi,
    Gyro,
    Health,
    Held,
    Hello,
    Hush,
    InFront,
    Kept,
    Look,
    Message,
    Missed,
    Move,
    Movement,
    NoStill,
    Open,
    Package,
    Permit,
    Ping,
    Pong,
    Pose,
    Refused,
    Rest,
    Said,
    Seen,
    Sleep,
    Slice,
    Sound,
    Speak,
    SpeakEnd,
    Speaking,
    Stage,
    Stay,
    Step,
    Still,
    Trouble,
    Update,
    Updates,
    Voice,
    Welcome,
    Wheels,
    Woken,
    WrongVersion,
    encode,
)
from robin.safety_link import Column, Place

SIX = (9, 8, 7), (1, 1, 1)
MOUTH = (*SIX, *SIX, *SIX)
EXAMPLES: list[Message] = [
    Hello("robin-1", "talk", "abc", "0.1"),
    Welcome(),
    Refused("no"),
    Update(
        Stage.READY,
        "a",
        (Package("b", "", "1"), Package("c", "1", "2")),
        "",
        "",
        "d",
        0.5,
    ),
    Update(Stage.WAITING, "", (), "why", "last", "", -1.0),
    Updates((Held("b", "1"),), True, "a"),
    Updates((), False, ""),
    Charge(Step.ASK, 0.2, False, False, Kept(7, 60.5, 1.5, 0)),
    Charge(Step.SLEEP, None, True, True, Kept(7, 60.5, None, 1.5)),
    Counted(Kept(7, 60.5, 1.5, 0)),
    Counted(None),
    Alive(),
    Woken(-20.5, 0.9),
    Woken(None, 1),
    Asleep("nobody speaking"),
    Open(3),
    NoStill("left", "asleep"),
    Trouble(
        "a run",
        (Seen("eye", "left", "gone", True, 2, (0.5, 60)),),
        ("motor",),
        (Missed("motor", "left", 7),),
        1000.5,
        3,
        300,
    ),
    Pose(1.25, (1.5, 0, -20), ("holding", "limp", "moving"), False, True),
    Look(),
    Look(EyeLook((1, 2, 3), 0.5), movement=Movement.SHIMMERING, mouth=MOUTH),
    Look(blinks=Blinks(2, 0, 1, Eye.LEFT), brows=(-10, 12.5)),
    Move((10, -5, 90), (30, 30, 60)),
    Stay(30),
    Sleep(),
    Rest(),
    Eyes(Eye.RIGHT),
    Eyes(None),
    Still(Eye.LEFT),
    Speaking(3, Said.STOPPED, 1.5, None),
    Speak(3, 12.5, False),
    Speak(4, None, False),
    Voice(b"\1\2" * 960),
    SpeakEnd(),
    Hush(),
    Wheels(
        *(1.5, "stopped", "his battery", 7, ("bump left", "charger"), "", ("speed",)),
        *((0.0, -80.0), (1.25, 2e6), 3, 4000, 13200),
    ),
    Drive(1.5, 200, -0.5),
    Arm(1.5),
    Clear(1.5, 7),
    Allow(True),
    Claude(Health.DOWN),
    Ping(7),
    Pong(7, 1234.5),
    Slice(1.5, 0.25, -90.5, -0.75, (0, 1, 12000, HIMSELF)),
    Gyro(1.5, -179.99, 0.01, 12.5, -0.012, 0.0, 1.001),
    InFront(
        *(1.5, True),
        (
            Column(Place(420, -80, 400), (Place(379, 122, 0), Place(1000, -331, 0))),
            Column(Place(4000, 0, 40), None),
            Column(None, (Place(121, 0, 0), Place(1000, 0, 0))),
            Column(None, None),
        ),
    ),
    InFront(2.5, False, ()),
    Devices("silent", "", True),
    Permit(2.5, Health.OK, Health.TROUBLE, None),
    Permit(2.5, Health.OK, Health.TROUBLE, Health.DOWN),
    Sound(b"\1\2" * 320, 12.5),
    Sound(b"", 0, while_speaking=True),
    Sound(b"\1\2", 1, speech=False),
    Sound(b"\1\2", 1, speech=True),  # it may not know where from
    Sound(b"\1\2", 1, True, True, -89.5),
    Sound(b"\1\2", 1, speech=True, direction=0),  # straight ahead isn't unknown
    Chunk(b"jpeg", 3.25, 7, Eye.LEFT, still=True, last=False),
    Chunk(b"", 3.25, 8, Eye.RIGHT, still=False, last=True),
]


BYTES = {Voice, Slice, Gyro, InFront}  # those that aren't JSON


def message(kind: int, body: object) -> bytes:
    text = body if isinstance(body, bytes) else json.dumps(body).encode()
    return HEADER.pack(kind, VERSION, 0, len(text), 0) + text


def kinds(which: TypeAliasType) -> set[type]:
    """Every class in a union of messages."""
    found: set[type] = set()
    for t in get_args(which.__value__):
        found |= kinds(t) if isinstance(t, TypeAliasType) else {t}
    return found


def mac_takes(m: Message) -> bool:
    body = Connected(Hello("robin-1", "talk", "abc", "0"), {})
    try:
        body.hear(m)
    except BadMessage:
        return False
    return True


def pi_takes(m: Message) -> bool:
    w = World()
    w.run(500)
    talk = next(p for p in w.pipes if p.channel is Channel.TALK)
    talk.reply(encode(m))
    w.run(10)
    return w.body.gate.connected


def test_each_end_takes_what_the_other_may_say_and_nothing_else() -> None:
    """The lists of what to expect are written out by hand, once at each end."""
    ours = {Permit, Devices}  # between his two programs, and never on the network
    assert kinds(FromPi) | kinds(FromMac) | ours == set(KINDS.values()) | BYTES
    for m in EXAMPLES:
        if not isinstance(m, Hello | Welcome | Refused):  # they come first, or never
            assert mac_takes(m) == (type(m) in kinds(FromPi) | {Sound, Chunk}), m
            assert pi_takes(m) == (type(m) in kinds(FromMac)), m


def test_every_message_arrives_as_it_was_sent_however_it_is_cut_up() -> None:
    assert {type(m) for m in EXAMPLES} >= set(KINDS.values()) | BYTES
    wire = b"".join(encode(m) for m in EXAMPLES)
    rnd = random.Random(1)
    for longest in (1, 7, 100, len(wire)):
        decoder, found, at = Decoder(), list[Message](), 0
        while at < len(wire):
            n = rnd.randint(1, longest)
            found += decoder.feed(wire[at : at + n])
            at += n
        assert found == EXAMPLES


@pytest.mark.parametrize(
    "seconds", [b"NaN", b"Infinity", b"1e999", b"true", b'"30"', b"null", b"1" * 400]
)
def test_a_stay_that_never_ends_is_refused(seconds: bytes) -> None:
    good = Decoder().feed(message(Stay.kind, b'{"seconds": 30}'))
    assert good == [Stay(30)]
    with pytest.raises(BadMessage):
        Decoder().feed(message(Stay.kind, b'{"seconds": ' + seconds + b"}"))


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        (Still.kind, {"eye": "both"}),
        (Still.kind, {"eye": None}),
        (Still.kind, {}),
        (Still.kind, {"eye": "left", "loud": True}),
        (Still.kind, ["left"]),
        (Still.kind, b"\xff\xfe"),
        (Still.kind, b"[" * 60_000),
        (Open.kind, {"signs": 1.5}),
        (99, {}),
        (Move.kind, {"angle": [1, 2], "speed": [1, 2, 3]}),
        (Move.kind, {"angle": 1, "speed": [1, 2, 3]}),
        (Move.kind, {"angle": [1, 2, None], "speed": [1, 2, 3]}),
        (Look.kind, {}),
        (Look.kind, asdict(Look()) | {"movement": "dancing"}),
        (Look.kind, asdict(Look()) | {"blinks": {"every": 1}}),
        (Look.kind, asdict(Look()) | {"mouth": [[1, 2, 3]] * 5}),
        (65, b"\0"),  # a picture without its number
        (VOICE, b"\0\0\0"),  # half a sample
        (DEPTH, b"\0" * 13),  # part of a column
        (Speak.kind, {"number": 1.5, "answers": None}),
    ],
)
def test_nonsense_is_refused(kind: int, body: object) -> None:
    with pytest.raises(BadMessage):
        Decoder().feed(message(kind, body))


def test_a_message_that_claims_to_be_huge_is_refused_before_it_arrives() -> None:
    with pytest.raises(BadMessage):
        Decoder().feed(HEADER.pack(Alive.kind, VERSION, 0, 1 << 30, 0))
    with pytest.raises(ValueError):
        encode(Sound(bytes(1 << 17), 0))


def test_another_version_is_noticed_and_can_still_say_why_it_refuses() -> None:
    hello = bytearray(encode(Hello("robin-1", "talk", "abc", "9")))
    hello[1] = VERSION + 1
    with pytest.raises(WrongVersion, match=f"version {VERSION + 1}"):
        Decoder().feed(bytes(hello))
    refused = bytearray(encode(Refused("too old")))
    refused[1] = VERSION + 1
    assert Decoder().feed(bytes(refused)) == [Refused("too old")]


def test_a_picture_that_was_given_up_never_comes_out() -> None:
    a = Assembler()

    def part(n: int, data: bytes, last: bool) -> Picture | None:
        return a.add(Chunk(data, n, n, Eye.LEFT, still=False, last=last))

    assert part(1, b"on", False) is None
    assert part(1, b"e", True) == Picture(b"one", 1, Eye.LEFT)
    assert part(2, b"half of two", False) is None
    assert part(3, b"th", False) is None
    assert part(3, b"ree", True) == Picture(b"three", 3, Eye.LEFT)
