"""The messages between the Pi and the Mac, and what happens to nonsense."""

import json
import random

import pytest

from robin.body.gate import Picture
from robin.body.mac import Assembler
from robin.body.wire import (
    HEADER,
    KINDS,
    VERSION,
    Alive,
    Asleep,
    BadMessage,
    Chunk,
    Decoder,
    Eye,
    Eyes,
    Hello,
    Message,
    NoStill,
    Open,
    Refused,
    Sleep,
    Sound,
    Stay,
    Still,
    Trouble,
    Welcome,
    Woken,
    WrongVersion,
    encode,
)

EXAMPLES: list[Message] = [
    Hello("robin-1", "talk", "abc", "0.1"),
    Welcome(),
    Refused("no"),
    Alive(),
    Woken(-20.5, 0.9),
    Woken(None, 1),
    Asleep("nobody speaking"),
    Open(3),
    NoStill("left", "asleep"),
    Trouble("left eye", "gone"),
    Stay(30),
    Sleep(),
    Eyes(Eye.RIGHT),
    Eyes(None),
    Still(Eye.LEFT),
    Sound(b"\1\2" * 320, 12.5),
    Sound(b"", 0, while_speaking=True),
    Chunk(b"jpeg", 3.25, 7, Eye.LEFT, still=True, last=False),
    Chunk(b"", 3.25, 8, Eye.RIGHT, still=False, last=True),
]


def message(kind: int, body: object) -> bytes:
    text = body if isinstance(body, bytes) else json.dumps(body).encode()
    return HEADER.pack(kind, VERSION, 0, len(text), 0) + text


def test_every_message_arrives_as_it_was_sent_however_it_is_cut_up() -> None:
    assert {type(m) for m in EXAMPLES} >= set(KINDS.values())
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
        (65, b"\0"),  # a picture without its number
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
