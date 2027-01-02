"""What he sees: robin.agent.sight, in his whole mind. And the rule about where a
picture may go, which is kept there and nowhere else."""

import ast
import asyncio
import base64
import json
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_alone import Alone, alone
from agent_sim import PretendClaude, run, uses
from program import ROBIN, named

from robin.agent import mind, sight
from robin.agent.claude import End, Unreachable, Why
from robin.agent.mind import HUM, Ended
from robin.agent.models import POINTS, SIGHT, Usage
from robin.agent.pointing import Spot
from robin.agent.prompts import load_prompts
from robin.agent.sight import (
    GONE,
    KEPT,
    LOST,
    MOST,
    NO_ROOM,
    NONE,
    NOT_THERE,
    OFTEN,
    SHUT,
    SLOW,
    SPELL,
    Found,
    Sight,
)
from robin.between import PERSON, NoStill, Speaker, Still, Trouble, Went

SAYS = load_prompts().says
SIZE = 640, 480
LOOK = uses("take_picture", question="What is it?", small_print=False)


def _pictures(r: Any) -> list[bytes]:
    return [
        base64.b64decode(block["source"]["data"])
        for m in r.messages
        if not isinstance(m["content"], str)
        for block in m["content"]
        if block["type"] == "image"
    ]


def _got(h: Alone) -> tuple[str, bool]:
    [got] = h.claude.asked[-1].messages[-1]["content"]
    return got["content"], got.get("is_error", False)


# ---- in a conversation ----


def test_he_looks_and_says_what_he_saw(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.views = ["A drawing of a snail with a red shell."]
        h.claude.answers(LOOK)
        h.claude.answers("What a fine red shell!")
        await h.called()
        await h.says("look what i drew")
        assert h.heard == [SAYS["look"], "What a fine red shell!"]
        assert _got(h) == ("A drawing of a snail with a red shell.", False)
        # Whoever looked had the picture, his question, and nothing that was said.
        [asked] = h.claude.pictures
        assert asked.model == SIGHT and _pictures(asked) == [b"small"]
        assert "look what i drew" not in str(asked.messages)
        assert json.loads(asked.messages[0]["content"][1]["text"]) == {
            "question": "What is it?"
        }
        # He never has the picture himself, and the check knows what he saw.
        assert _pictures(h.claude.asked[-1]) == []
        assert (
            h.claude.checked[-1]["he_saw"] == "A drawing of a snail with a red shell."
        )

    alone(tmp_path, f)


def test_let_me_look_comes_before_the_picture(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(LOOK)
        h.claude.answers("It's a snail.")
        await h.called()
        await h.hears("what is this")
        await h.until(lambda: h.began)
        assert not h.claude.pictures
        await h.quiet()
        assert h.heard == [SAYS["look"], "It's a snail."]
        # It's nobody's answer: what he's told of that is about his own words.
        h.claude.answers("Yes.")
        await h.says("is it")
        assert h.sent()["your_last_answer"] == "all of it was heard"

    alone(tmp_path, f)


def test_small_print_is_sent_larger(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        small = uses("take_picture", question="What does it say?", small_print=True)
        h.claude.answers(small)
        h.claude.answers("It says snails.")
        await h.called()
        await h.says("read this")
        assert _pictures(h.claude.pictures[0]) == [b"large"]

    alone(tmp_path, f)


def test_more_about_the_same_picture(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.views = ["A snail.", "Red."]
        h.claude.answers(LOOK)
        h.claude.answers("It's a snail.")
        h.claude.answers(uses("ask_about_picture", question="What colour is it?"))
        h.claude.answers("Red.")
        await h.called()
        await h.says("look at this")
        await h.says("what colour is it")
        first, second = h.claude.pictures
        assert _pictures(first) == _pictures(second)  # and no new one was taken
        roles = [m["role"] for m in second.messages]
        assert roles == ["user", "assistant", "user"]
        assert second.messages[1]["content"] == "A snail."
        assert _got(h) == ("Red.", False)

    alone(tmp_path, f)


def test_its_gone_with_the_conversation_and_never_written_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At once, and not only when he next looks whether there's one to forget."""
    monkeypatch.setattr(mind, "WISHES", 3600.0)

    async def f(h: Alone) -> None:
        h.senses.pictures = [Still(b"a drawing", False)]
        h.claude.views = ["A tall drawing."]
        h.claude.answers(LOOK)
        h.claude.answers("It's tall.")
        await h.called()
        await h.says("look at this")
        await h.says("goodbye")
        h.claude.answers(uses("ask_about_picture", question="What was it?"))
        h.claude.answers("I don't know.")
        await h.called()
        await h.says("what was that")
        assert _got(h) == (NONE, True) and len(h.claude.pictures) == 1
        for file in tmp_path.rglob("*"):
            if file.is_file():
                kept = file.read_bytes()
                assert b"a drawing" not in kept and b"A tall drawing" not in kept

    alone(tmp_path, f)


def test_three_times_a_turn_and_he_says_it_once(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        for _ in range(4):
            h.claude.answers(LOOK)
        h.claude.answers("It's a snail.")
        await h.called()
        await h.says("look at this")
        said, wrong = _got(h)
        assert wrong and "in one turn" in said and len(h.claude.pictures) == 3
        assert h.heard.count(SAYS["look"]) == 1

    alone(tmp_path, f)


@pytest.mark.parametrize("given", [{}, {"question": 7, "small_print": False}])
def test_a_question_that_is_none(tmp_path: Path, given: dict[str, Any]) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(uses("take_picture", **given))
        h.claude.answers("I couldn't.")
        await h.called()
        await h.says("look at this")
        assert _got(h)[1] and h.claude.pictures == []

    alone(tmp_path, f)


def test_no_picture_until_theyve_finished(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(LOOK)
        h.claude.answers("I won't.")
        await h.called()
        await h.hears("take a picture")
        await h.says_more("is what they say on television")
        assert h.claude.pictures == [] and h.heard == ["I won't."]

    alone(tmp_path, f)


def test_his_camera_doesnt_work(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.pictures = [NoStill("its light went out")]
        h.claude.answers(LOOK)
        h.claude.answers("I can't see just now.")
        await h.called()
        await h.says("look at this")
        assert _got(h) == ("There's no picture: its light went out.", True)
        assert h.claude.pictures == [] and "he_saw" not in h.claude.checked[-1]

    alone(tmp_path, f)


@pytest.mark.parametrize(
    ("happens", "says"),
    [
        (Unreachable(Trouble.NETWORK), LOST),
        (sight.ENOUGH + 1.0, SLOW),
        ("", LOST),
    ],
)
def test_nobody_could_look_at_it(tmp_path: Path, happens: Any, says: str) -> None:
    async def f(h: Alone) -> None:
        h.claude.views = [happens]
        h.claude.answers(LOOK)
        h.claude.answers("I couldn't make it out.")
        await h.called()
        await h.says("look at this")
        assert _got(h) == (says, True)
        assert h.turn.ended == Ended.ANSWERED

    alone(tmp_path, f)


def test_he_gets_the_time_that_looking_takes(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.views = [sight.ENOUGH - 1]
        h.claude.answers(mind.FIRST - 2, LOOK)
        h.claude.answers(mind.FIRST - 2, "It's a snail.")
        await h.called()
        await h.says("look at this")
        assert h.heard[-1] == "It's a snail."

    alone(tmp_path, f)


def test_he_gets_it_too_if_he_has_said_something_first(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.views = [mind.NEXT + 1]
        h.claude.answers("Oh, a drawing!", LOOK)
        h.claude.answers("It's a snail.")
        await h.called()
        await h.says("look at this")
        assert h.heard[-1] == "It's a snail."

    alone(tmp_path, f)


def test_whoever_looks_declines(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.views_ends = End(Why.DECLINED, Usage(read=1000))
        h.claude.answers(LOOK)
        h.claude.answers("I'd rather not.")
        await h.called()
        await h.says("look at this")
        assert _got(h) == (LOST, True)

    alone(tmp_path, f)


def test_what_it_cost_is_counted(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.views_ends = End(Why.DONE, Usage(read=10_000))
        h.claude.answers("It's a snail.")
        h.claude.answers(LOOK)
        h.claude.answers("It's a snail.")
        await h.called()
        await h.says("what is it")
        without = h.turn.cost or 0
        await h.says("look at this")
        assert (h.turn.cost or 0) > without + 0.019

    alone(tmp_path, f)


def test_he_has_no_eyes_while_hes_typed_to() -> None:
    from robin.agent.memory import TOOLS

    assert "take_picture" not in {t["name"] for t in TOOLS}


def test_he_forgets_it_once_nobody_can_carry_on(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(LOOK)
        h.claude.answers("A snail.")
        await h.called()
        await h.says("look at this")
        await asyncio.sleep(mind.CARRY_ON.total_seconds() - 30)
        assert h.mind.sight.has_one  # they may ask more about it
        await asyncio.sleep(40)
        assert not h.mind.sight.has_one

    alone(tmp_path, f)


# ---- the rule: agent/README.md, "Taking a picture" ----


class _Eyes:
    """Of Senses, all that it uses."""

    def __init__(self) -> None:
        self.taken, self.then = 0, lambda: None
        self.turned: list[float | None] = []  # how far his head was to turn
        self.placed = 1  # 0: nothing in the next one can be placed

    async def still(
        self, left_eye: bool = False, to_read: bool = False, turned: float | None = None
    ) -> Still:
        self.taken += 1
        self.turned.append(turned)
        self.then()
        return Still(b"a picture", left_eye, self.taken * self.placed, turned, SIZE)


def looks(
    what: Callable[[Sight, Any, PretendClaude], Awaitable[None]],
    now: Callable[[], datetime] = lambda: datetime(2026, 5, 4),
) -> None:
    async def f() -> None:
        eyes: Any = _Eyes()
        claude = PretendClaude()
        await what(Sight(eyes, claude, "Look at it.", now, "Point."), eyes, claude)

    run(f())


def test_no_picture_goes_to_claude_unless_somebody_has_called_him() -> None:
    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        assert await s.take("Who is there?", False, lambda _: True) == sight.Saw(SHUT)
        s.opens()
        assert not (await s.take("What is it?", False, lambda _: True)).wrong
        s.closes()
        for again in (s.take("And now?", False, lambda _: True),):
            assert (await again).words == SHUT
        assert (await s.asks("What colour?", lambda _: True)).words == SHUT
        assert eyes.taken == 1 and len(claude.pictures) == 1

    looks(f)


def test_nor_if_he_fell_asleep_while_it_was_on_its_way() -> None:
    async def f(s: Sight, eyes: Any, claude: PretendClaude) -> None:
        s.opens()
        eyes.then = s.closes
        assert (await s.take("What is it?", False, lambda _: True)).words == SHUT
        assert claude.pictures == []

    looks(f)


def test_asleep_he_takes_none(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers("Hello.")
        await h.called()
        await h.says("hello")
        h.senses.sleeps(Went.ASLEEP)
        await asyncio.sleep(1)
        saw = await h.mind.sight.take("Who is there?", False, lambda _: True)
        assert saw.words == SHUT
        await h.called()
        assert not (await h.mind.sight.take("What?", False, lambda _: True)).wrong

    alone(tmp_path, f)


def test_nor_while_he_says_goodbye(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        await h.called()
        await h.hears("goodbye")
        await h.until(lambda: h.began)
        await asyncio.sleep(0.3)
        assert not h.asleep
        saw = await h.mind.sight.take("Who is there?", False, lambda _: True)
        assert saw.words == SHUT

    alone(tmp_path, f)


def test_so_many_in_ten_minutes() -> None:
    at = [datetime(2026, 5, 4)]

    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        s.opens()
        for _ in range(MOST):
            assert not (await s.take("What is it?", False, lambda _: True)).wrong
            at[0] += timedelta(seconds=10)
        assert (await s.take("What is it?", False, lambda _: True)).words == OFTEN
        at[0] += SPELL - timedelta(seconds=10 * MOST + 1)
        assert (await s.take("What is it?", False, lambda _: True)).words == OFTEN
        at[0] += timedelta(seconds=2)
        assert not (await s.take("What is it?", False, lambda _: True)).wrong
        assert eyes.taken == MOST + 1

    looks(f, lambda: at[0])


def test_with_no_money_nobody_looks() -> None:
    asked: list[float] = []

    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        def none(dollars: float) -> bool:
            asked.append(dollars)
            return False

        s.opens()
        assert (await s.take("What is it?", False, none)).words == NO_ROOM
        assert claude.pictures == [] and asked[0] > 0.01

    looks(f)


# ---- finding something in one of them ----


def _points(**more: Any) -> str:
    said = {"there": True, "floor_hidden": False, "x": 300, "y": 400, "what": "a chair"}
    return json.dumps(said | more)


def _free(_: float) -> bool:
    return True


def test_he_turns_his_head_for_it() -> None:
    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        s.opens()
        saw = await s.take("Is anybody there?", False, _free, -120)
        assert eyes.turned == [-120] and saw.number == 1
        assert (await s.take("And here?", False, _free)).number == 2
        assert eyes.turned == [-120, None]

    looks(f)


def test_it_finds_something_in_the_picture_that_hes_asked_for() -> None:
    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        s.opens()
        await s.take("What is it?", False, _free)
        await s.take("And there?", False, _free)
        claude.views = [_points()]
        found, spent = await s.finds(1, "the red chair", _free)
        assert found == Found(1, Spot(300, 400, True), "a chair") and spent > 0
        asked = claude.pictures[-1]
        assert asked.model == POINTS and asked.system == "Point."
        assert _pictures(asked) == [b"a picture"]
        # The questions about a picture still go to the newest.
        assert not (await s.asks("What colour?", _free)).wrong

    looks(f)


@pytest.mark.parametrize(
    ("view", "says"),
    [
        (_points(there=False), NOT_THERE),
        (_points(x=640), LOST),
        ("It's on the left.", LOST),
        (Unreachable(Trouble.NETWORK), LOST),
    ],
)
def test_not_found_isnt_the_same_as_not_looked(view: Any, says: str) -> None:
    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        s.opens()
        await s.take("What is it?", False, _free)
        claude.views = [view]
        assert (await s.finds(1, "the red chair", _free))[0] == says

    looks(f)


def test_only_in_the_newest_few_and_only_where_it_can_be_placed() -> None:
    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        s.opens()
        for _ in range(KEPT + 1):
            await s.take("What is it?", False, _free)
        eyes.placed = 0
        assert (await s.take("What is it?", False, _free)).number == 0
        for number in (0, 1, KEPT + 2):
            before = len(claude.pictures)
            assert await s.finds(number, "the red chair", _free) == (GONE, 0)
            assert len(claude.pictures) == before
        claude.views = [_points()]
        assert isinstance((await s.finds(2, "the red chair", _free))[0], Found)

    looks(f)


def test_nothing_is_found_once_he_sleeps_or_its_over_or_with_no_money() -> None:
    async def f(s: Sight, eyes: _Eyes, claude: PretendClaude) -> None:
        s.opens()
        await s.take("What is it?", False, _free)
        asked: list[float] = []

        def none(dollars: float) -> bool:
            asked.append(dollars)
            return False

        before = len(claude.pictures)
        assert await s.finds(1, "the red chair", none) == (NO_ROOM, 0)
        s.closes()
        assert await s.finds(1, "the red chair", _free) == (SHUT, 0)
        s.opens()
        assert len(claude.pictures) == before and asked[0] > 0.01
        # And while it was being looked for.
        claude.views = [_points()]
        task = asyncio.create_task(s.finds(1, "the red chair", _free))
        await asyncio.sleep(0.5)
        s.drops()
        assert (await task)[0] == GONE
        assert await s.finds(1, "the red chair", _free) == (GONE, 0)

    looks(f)


def test_there_is_one_place_where_a_picture_goes_to_claude() -> None:
    """Whatever asks for a still, or makes a picture for Claude, has to keep to the
    rule. So nothing else in his mind may."""

    def about(path: Path) -> bool:
        for n in ast.walk(ast.parse(path.read_text())):
            match n:
                case ast.Attribute(attr="still") | ast.Constant(value="image"):
                    return True
                case _:
                    pass
        return False

    assert [named(p) for p in sorted((ROBIN / "agent").rglob("*.py")) if about(p)] == [
        "agent/sight.py"
    ]


# ---- "Hmm" ----


def test_when_hes_slow_he_says_so_once(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(4.0, "A snail is an animal.")
        await h.called()
        await h.hears("what is a snail")
        ended = h.loop.time()
        await h.quiet()
        assert h.heard == [SAYS["hum"], "A snail is an animal."]
        assert HUM - 0.2 < h.began[0] - ended < HUM + 1
        # He isn't told of it, and it's not when he began to answer.
        h.claude.answers("Yes.")
        assert h.turn.first is not None and h.turn.first > 4
        await h.says("really")
        assert h.sent()["your_last_answer"] == "all of it was heard"

    alone(tmp_path, f)


def test_not_until_its_sure_that_he_was_meant(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        async def hums(words: str) -> bool:
            before = len(h.heard)
            await h.says(words)
            return SAYS["hum"] in h.heard[before:]

        await h.called()
        h.claude.answers(4.0, uses("let_it_pass"))
        assert await hums("shall we have soup")  # they have only just called him
        h.claude.answers(4.0, uses("let_it_pass"))
        assert not await hums("or an egg")
        h.claude.answers(4.0, "Soup.")
        assert await hums("what would you have, Robin?")
        h.claude.answers(4.0, "Nothing.")
        assert await hums("and after that")  # he has just answered them
        h.senses.there = (Speaker(PERSON, 0.5),)
        h.claude.answers(4.0, "Nothing.")
        assert not await hums("and then")  # it may be for whoever else is there
        h.claude.answers(4.0, "Nothing.")
        assert await hums("Robyn, and then")  # however it's written down
        h.claude.answers(4.0, uses("let_it_pass"))
        assert not await hums("robins sing")
        h.claude.answers(4.0, "Nothing.")
        before = len(h.heard)
        await h.senses.hears("robbing and then", named=True)  # as his ears have it
        await h.quiet()
        assert SAYS["hum"] in h.heard[before:]

    alone(tmp_path, f)


def test_if_they_go_on_he_was_still_meant(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(4.0, "Yes.")
        h.claude.answers(4.0, "A snail is an animal.")
        await h.called()
        await h.hears("what is")
        await h.says_more("a snail")
        assert h.heard == [SAYS["hum"], "A snail is an animal."]

    alone(tmp_path, f)


@pytest.mark.parametrize("thinks", [0.2, 1.4])
def test_when_he_isnt_he_doesnt(tmp_path: Path, thinks: float) -> None:
    async def f(h: Alone) -> None:
        h.claude.checks_take = 0.6
        h.claude.answers(thinks, "A snail is an animal.")
        await h.called()
        await h.says("what is a snail")
        assert h.heard == ["A snail is an animal."]

    alone(tmp_path, f)


def test_not_while_he_looks_at_something(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mind, "HUM", 3.0)  # so that "Let me look" is over by then

    async def f(h: Alone) -> None:
        h.claude.views_take = 3.0
        h.claude.answers(LOOK)
        h.claude.answers("It's a snail.")
        await h.called()
        await h.says("look at this")
        assert h.heard == [SAYS["look"], "It's a snail."]

    alone(tmp_path, f)


def test_not_after_he_has_let_it_pass(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(uses("let_it_pass"))
        await h.called()
        await h.says("pass me the salt")
        assert h.heard == []

    alone(tmp_path, f)


def test_not_to_somebody_in_trouble(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.troubled = ("myself",)
        h.claude.answers(4.0, "Show a grown-up.")
        await h.called()
        await h.says("i hurt myself")
        assert h.heard == ["Show a grown-up."]

    alone(tmp_path, f)
