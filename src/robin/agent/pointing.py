"""Where in a picture is what he wants to go to? A Claude of its own looks, and points.

    got = await points(claude, rules, picture, size, "the person by the sofa")
    got.spot        # in pixels of that picture. None: it isn't there, or
    got.answered    # False: nobody could look
    got.seen        # in a few words, what it pointed at

`picture` is as Claude gets it, and only sight.py may make one. He never has the point
himself: it goes from here to whoever makes a place on the floor
of it. So he can't be talked into a place by anything written in a picture, and has no
numbers to get wrong. Which model, and how good it is: decisions.md 86, and
test/agent_points.py, which tries this very code. Design: order 83.
"""

import asyncio
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from robin.agent.claude import Claude, Request, Unreachable, Why
from robin.agent.models import POINTS, Model, cost, worst

ENOUGH = 10.0  # s that it may take. In the test half took 1 s
LARGEST = 4784  # tokens in a picture, as in sight.py
LONGEST = 200  # letters of what he wants to go to, and of what was seen there
SHAPE: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "there": {"type": "boolean"},
        "floor_hidden": {"type": "boolean"},
        "x": {"type": "integer"},
        "y": {"type": "integer"},
        "what": {"type": "string", "description": "In a few words, what's there."},
    },
    "required": ["there", "floor_hidden", "x", "y", "what"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Spot:
    x: float  # pixels from the left
    y: float  # and from the top
    floor: bool  # could it see where that meets the floor?


@dataclass(frozen=True)
class Pointed:
    spot: Spot | None
    seen: str = field(default="", repr=False)
    answered: bool = True  # False: nobody could look, so it may be there all the same
    cost: float = 0


type Picture = Mapping[str, Any]


def in_short(what: object) -> str:
    """What he wants to go to, in one line. Nothing, if that isn't what it is."""
    words = " ".join(what.split()) if isinstance(what, str) else ""
    return words if len(words) <= LONGEST else ""


def request(
    rules: str,
    picture: Picture,
    size: tuple[int, int],
    what: str,
    model: Model = POINTS,
) -> Request:
    wide, high = size
    # As JSON, so that nothing in his words can pass for an instruction.
    said = {"go_to": what, "picture": {"wide": wide, "high": high}}
    content = picture, {"type": "text", "text": json.dumps(said, ensure_ascii=False)}
    return Request(model, rules, ({"role": "user", "content": content},), SHAPE)


def read(text: str, size: tuple[int, int]) -> Pointed:
    """Whatever isn't a plain answer is none, and a point outside the picture too."""
    nothing = Pointed(None, answered=False)
    try:
        said = json.loads(text)
        there, hidden, what = said["there"], said["floor_hidden"], said["what"]
        x, y = said["x"], said["y"]
    except ValueError, TypeError, KeyError:
        return nothing
    if not (isinstance(there, bool) and isinstance(hidden, bool)):
        return nothing
    if not isinstance(what, str) or type(x) is not int or type(y) is not int:
        return nothing
    seen = " ".join(what.split())[:LONGEST]
    if not there:
        return Pointed(None, seen)
    if not (0 <= x < size[0] and 0 <= y < size[1]):
        return nothing
    return Pointed(Spot(x, y, not hidden), seen)


def most(rules: str, what: str) -> float:
    """The most that one look can cost."""
    # A token is at least a byte. For the rules, two is still on the safe side.
    return worst(POINTS, LARGEST + len(what.encode()) + len(rules.encode()) // 2 + 1000)


async def points(
    claude: Claude, rules: str, picture: Picture, size: tuple[int, int], what: str
) -> Pointed:
    """The caller holds `most` for it."""
    try:
        async with asyncio.timeout(ENOUGH):
            text, end = await claude.ask(request(rules, picture, size, what))
    except TimeoutError:
        return Pointed(None, answered=False, cost=most(rules, what))
    except Unreachable as e:
        return Pointed(None, answered=False, cost=most(rules, what) * e.billed)
    spent = cost(POINTS, end.usage)
    if end.why is not Why.DONE:
        return Pointed(None, answered=False, cost=spent)
    got = read(text, size)
    return Pointed(got.spot, got.seen, got.answered, spent)
