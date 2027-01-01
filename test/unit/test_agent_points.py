"""How the test of pointing, test/agent_points.py, scores an answer, with a pretend
Claude."""

import json
import math
from pathlib import Path

import pytest
from agent_kept import Kept
from agent_points import EYES, NEAR, Asked, Point, holds, nine_in_ten, off, read, run
from agent_sim import PretendClaude, done, run as runs

from robin.agent.claude import End, Request

SIZE = 640, 480
PERSON = Asked(
    "a.jpg", SIZE, "the one sitting down", True, (320, 400), None, (500, 400)
)
SOFA = Asked("a.jpg", SIZE, "the sofa", True, (100, 400), (100, 300))
NOBODY = Asked("a.jpg", SIZE, "the person", False)


def at(x: float, y: float) -> Point:
    return Point(True, False, x, y)


def test_on_the_spot_its_nothing_off() -> None:
    o = off(PERSON, at(320, 400))
    assert (o.side, o.up, o.share, o.wrong_one) == (0, 0, 0, False)


def test_to_the_side_and_too_high_are_told_apart() -> None:
    side, high = off(PERSON, at(352, 400)), off(PERSON, at(320, 380))
    assert side.share == pytest.approx(0.05) and side.side > 3 and side.up == 0
    assert high.side == 0 and high.up > 1
    assert off(PERSON, at(320, 420)).up < 0


def test_anywhere_along_a_sofa_is_right() -> None:
    assert off(SOFA, at(100, 400)).side == off(SOFA, at(250, 400)).side == 0
    assert off(SOFA, at(350, 400)).side > 0


def test_it_sees_when_the_other_one_is_pointed_at() -> None:
    assert off(PERSON, at(480, 400)).wrong_one
    assert not off(PERSON, at(340, 400)).wrong_one


def test_the_further_off_it_is_the_nearer_he_has_to_be() -> None:
    far = holds(1)
    assert far > holds(2) > holds(3) > 1
    down = math.degrees(math.atan(EYES / (far * 1000)))
    thought = EYES / math.tan(math.radians(down - 1))
    assert thought - far * 1000 == pytest.approx(NEAR, abs=10)


def test_nine_in_ten() -> None:
    assert nine_in_ten([*map(float, range(1, 11))]) == 9


def test_what_three_claudes_say_is_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "a.jpg").write_bytes(b"a photo")
    rows = [
        {"picture": "a.jpg", "size": SIZE, "ask": "the person", "there": False},
        {
            **{"picture": "a.jpg", "size": SIZE, "ask": "the sofa", "there": True},
            **{"spot": (100, 400), "sides": (100, 300)},
        },
    ]
    (tmp_path / "asked.json").write_text(json.dumps(rows))
    asked = read(tmp_path)
    assert asked == [NOBODY, SOFA]

    class Points(PretendClaude):
        async def ask(self, r: Request) -> tuple[str, End]:
            said = {"there": True, "floor_hidden": False, "x": 200, "y": 400}
            return json.dumps(said | {"what": "a sofa"}), done()

    assert runs(run(Kept(Points(), tmp_path / "kept", 5.0), tmp_path, asked))
    shown = capsys.readouterr().out
    assert shown.count("pointed at what isn't there: 1 of 1") == 3
    assert shown.count("didn't find: 0 of 1") == 3
