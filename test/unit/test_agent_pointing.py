"""Where in a picture is what he wants to go to: robin.agent.pointing, with a pretend
Claude."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from agent_sim import PretendClaude, done

from robin.agent import pointing
from robin.agent.claude import End, Request, Unreachable, Why
from robin.agent.models import POINTS, Usage
from robin.agent.pointing import Pointed, Spot, most, points, read
from robin.agent.sight import as_sent
from robin.between import Trouble

SIZE = 640, 480
SOFA: dict[str, Any] = {
    **{"there": True, "floor_hidden": False, "x": 200, "y": 400},
    "what": "a green sofa",
}


def said(**more: Any) -> str:
    return json.dumps(SOFA | more)


class Points(PretendClaude):
    def __init__(self, answers: Callable[[], str], why: Why = Why.DONE) -> None:
        super().__init__()
        self.answers_with, self.why = answers, why
        self.requests: list[Request] = []

    async def ask(self, r: Request) -> tuple[str, End]:
        self.requests.append(r)
        text = self.answers_with()
        return text, replace(done(), why=self.why, usage=Usage(read=1000, written=50))


def pointed(claude: PretendClaude, what: str = "the sofa") -> Pointed:
    return asyncio.run(points(claude, "Point.", as_sent(b"a photo"), SIZE, what))


def test_it_points_at_where_that_meets_the_floor() -> None:
    claude = Points(said)
    got = pointed(claude)
    assert got.spot == Spot(200, 400, True) and got.seen == "a green sofa"
    assert got.answered and 0 < got.cost < most("Point.", "the sofa")
    [r] = claude.requests
    assert r.model == POINTS and r.system == "Point."
    asked = json.loads(r.messages[0]["content"][1]["text"])
    assert asked == {"go_to": "the sofa", "picture": {"wide": 640, "high": 480}}


def test_it_says_if_it_cant_see_the_floor_there() -> None:
    assert read(said(floor_hidden=True), SIZE).spot == Spot(200, 400, False)


def test_what_isnt_there_has_no_spot() -> None:
    got = read(said(there=False, what="only a chair"), SIZE)
    assert got == Pointed(None, "only a chair")


@pytest.mark.parametrize(
    "answer",
    [
        "the sofa is on the left",
        "[]",
        said(there="yes"),
        said(floor_hidden=None),
        said(x=None),
        said(x=True),
        said(y=12.5),
        said(what=7),
        said(x=-1),
        said(x=640),
        said(y=480),
    ],
)
def test_any_other_answer_is_none(answer: str) -> None:
    """And never that it isn't there: nobody has looked."""
    got = read(answer, SIZE)
    assert got.spot is None and not got.answered


def test_the_last_pixel_is_still_in_the_picture() -> None:
    assert read(said(x=639, y=479), SIZE).spot == Spot(639, 479, True)


def test_what_it_saw_is_one_short_line() -> None:
    seen = read(said(what="a sofa\n" + "so green " * 100), SIZE).seen
    assert len(seen) == pointing.LONGEST and "\n" not in seen


@pytest.mark.parametrize("why", [w for w in Why if w is not Why.DONE])
def test_an_answer_that_was_cut_off_is_none(why: Why) -> None:
    got = pointed(Points(said, why))
    assert got.spot is None and not got.answered and got.cost > 0


@pytest.mark.parametrize("billed", [True, False])
def test_with_nobody_to_ask_its_none(billed: bool) -> None:
    def gone() -> str:
        raise Unreachable(Trouble.NETWORK, billed=billed)

    got = pointed(Points(gone))
    assert got.spot is None and not got.answered
    assert got.cost == (most("Point.", "the sofa") if billed else 0)


def test_it_isnt_waited_for_for_ever(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pointing, "ENOUGH", 0.01)

    class Slow(PretendClaude):
        async def ask(self, r: Request) -> tuple[str, End]:
            await asyncio.sleep(5)
            return said(), done()

    got = pointed(Slow())
    assert not got.answered and got.cost == most("Point.", "the sofa")
