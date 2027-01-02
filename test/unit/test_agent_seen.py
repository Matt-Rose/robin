"""Going to what he has seen: `go_to_seen`, in his whole mind, with pretend legs. Order
83. The pieces have their own: test_agent_pointing.py, test_agent_sight.py and
test_agent_bearings.py."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from agent_alone import Alone, alone
from agent_legs import LOOKS, TAKES, PretendLegs
from agent_sim import uses

from robin.agent import mind
from robin.agent.bearings import LOOKS as HEAD
from robin.agent.claude import Unreachable
from robin.agent.mind import NOT_FOR_GOING
from robin.agent.models import POINTS
from robin.agent.prompts import load_prompts
from robin.agent.sight import GONE, LOST, NOT_THERE
from robin.agent.store import His
from robin.agent.wheels import GAVE_UP, GOES, LATE, SEEN
from robin.between import Bearing, Going, NoStill, Still, Trouble, Why

SAYS = load_prompts().says
SIZE = 1568, 882
WHO = "the person by the sofa"
LOOK = uses(
    "take_picture", question="Is anybody there?", small_print=False, look="left"
)
THERE = json.dumps(
    {"there": True, "floor_hidden": False, "x": 700, "y": 600, "what": "a grown-up"}
)


def still(number: int = 7) -> Still:
    return Still(b"a room", False, number, 80, SIZE)


def to(picture: Any = 7, what: Any = WHO) -> Any:
    return uses("go_to_seen", what=what, picture=picture)


def comes(
    folder: Path, what: Callable[[Alone, PretendLegs], Awaitable[None]], **how: Any
) -> None:
    alone(folder, lambda h: what(h, h.legs), with_legs=True, **how)


def got(h: Alone) -> tuple[str, bool]:
    """What the last tool gave him."""
    [last] = h.claude.asked[-1].messages[-1]["content"]
    return last["content"], last.get("is_error", False)


async def asked_over(h: Alone, *steps: Any, view: Any = THERE) -> None:
    h.senses.pictures = [still()]
    h.claude.views = ["Somebody in a red jumper, by a sofa on the right.", view]
    h.claude.answers(LOOK)
    for step in steps or (to(),):
        h.claude.answers(step)
    h.claude.answers("I'm coming over.")
    await h.called()
    h.senses.direction = 85
    await h.says("come over here please")


def test_somebody_asks_him_over(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h)
        assert h.sent(0)["voice_came_from"].startswith("your left, which")
        assert legs.went_to == [(7, 700, 600, WHO, True)]
        assert h.senses.turned == [HEAD["left"]]
        # He's told what was taken for it, and the number of the picture, and no more.
        said, wrong = got(h)
        assert said.startswith(GOES) and '"a grown-up"' in said and not wrong
        assert "700" not in str(h.claude.asked[-1].messages)
        looked = h.claude.asked[1].messages[-1]["content"][0]["content"]
        assert looked.endswith("That's picture 7.")
        assert h.claude.pictures[-1].model == POINTS
        # The check knows where he says he's going.
        # Claude's own words for it don't reach the check as if the program vouched.
        assert h.claude.checked[-1]["his_wheels"]["to"] == SEEN
        await asyncio.sleep(LOOKS + TAKES + 3)
        assert h.but_hum[-2:] == [SAYS["off"], SAYS["there"]]
        assert WHO not in h.logged

    comes(tmp_path, f)


def test_only_named_places_go_into_his_memories(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h)
        await asyncio.sleep(LOOKS + TAKES + 3)
        legs.went_to.clear()
        h.mind.went(Going(WHO, False, Why.IN_THE_WAY))
        assert [n for n in h.store.notes() if n.his is His.HAPPENED] == []

    comes(tmp_path, f)


def test_part_of_the_way_isnt_there(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h)
        await asyncio.sleep(LOOKS + 1)
        legs.gone()
        h.mind.went(Going(WHO, True, None, part=True, left=40))
        await asyncio.sleep(6)
        assert h.but_hum[-1] == SAYS["part"] and SAYS["there"] not in h.but_hum
        h.claude.answers("Shall I look again?")
        await h.says("why did you stop")
        assert "part of the way" in h.sent()["wheels"]["how"]

    comes(tmp_path, f)


def test_if_they_ask_first_hes_told_which_way_it_is_now(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h)
        await asyncio.sleep(LOOKS + 1)
        h.claude.answers("I stopped half way.")
        await h.hears("why have you stopped")
        legs.gone()
        h.mind.went(Going(WHO, True, None, part=True, left=40))
        await h.until(lambda: len(h.claude.asked) == 4)
        how = h.sent()["wheels"]["how"]
        assert "part of the way" in how and "ahead of you to the left now" in how

    comes(tmp_path, f)


@pytest.mark.parametrize(
    ("view", "says"),
    [
        (THERE.replace("true", "false", 1), NOT_THERE),
        ("I see nobody.", LOST),
        (THERE.replace("700", "7000"), LOST),
    ],
)
def test_if_its_not_found_he_stays(tmp_path: Path, view: str, says: str) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h, view=view)
        assert got(h) == (says, True) and legs.went_to == []

    comes(tmp_path, f)


@pytest.mark.parametrize(
    "given",
    [
        {"what": WHO},
        {"what": "  ", "picture": 7},
        {"what": "x" * 300, "picture": 7},
        {"what": 3, "picture": 7},
        {"what": WHO, "picture": "7"},
        {"what": WHO, "picture": True},
    ],
)
def test_a_bad_call_goes_nowhere(tmp_path: Path, given: dict[str, Any]) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h, uses("go_to_seen", **given))
        assert got(h)[1] and legs.went_to == [] and len(h.claude.pictures) == 1

    comes(tmp_path, f)


def test_another_picture_than_he_has(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h, to(picture=3))
        assert got(h) == (GONE, True) and len(h.claude.pictures) == 1

    comes(tmp_path, f)


@pytest.mark.parametrize("number", [0, 7])
def test_if_that_picture_wont_do_he_takes_another(tmp_path: Path, number: int) -> None:
    """Nobody knew which way his head was, or he gave the wrong number. They needn't ask
    him twice."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.pictures = [still(number), still(8)]
        h.claude.views = ["Somebody.", "Somebody.", THERE]
        for step in LOOK, to(1), LOOK, to(8), "I'm coming over.":
            h.claude.answers(step)
        await h.called()
        await h.says("come over here please")
        assert [x[0] for x in legs.went_to] == [8]
        looked = h.claude.asked[1].messages[-1]["content"][0]["content"]
        assert looked.endswith(NOT_FOR_GOING) == (number == 0)

    comes(tmp_path, f)


def test_nobody_pays_for_a_look_if_he_cant_go(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        legs.why = Why.NOT_ALLOWED
        await asked_over(h)
        assert "no adult has allowed you" in got(h)[0]
        assert legs.went_to == [] and len(h.claude.pictures) == 1

    comes(tmp_path, f)


@pytest.mark.parametrize("why", [Why.UNPLACED, Why.MARKED, Why.OFF_MAP, Why.MOVED])
def test_his_body_says_why_not(tmp_path: Path, why: Why) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        legs.wont = why
        await asked_over(h)
        said, _ = got(h)
        assert said.startswith("You can't: ") and legs.to == ""

    comes(tmp_path, f)


def test_his_body_has_dropped_that_picture(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        legs.dropped = True
        await asked_over(h)
        assert got(h)[0].startswith(GONE) and legs.to == ""

    comes(tmp_path, f)


def test_one_trip_in_a_turn(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h, to(), uses("go", place=legs.each[0]))
        assert got(h)[1] and legs.asked == [] and len(legs.went_to) == 1

    comes(tmp_path, f)


def test_nor_the_other_way_round(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asked_over(h, uses("go", place=legs.each[0]), to())
        assert got(h)[1] and legs.went_to == [] and len(legs.asked) == 1

    comes(tmp_path, f)


def test_a_stop_while_its_being_looked_for(tmp_path: Path) -> None:
    """From an adult's page, or the button: nobody has spoken, so his answer goes on."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.views_take = 3.0
        task = asyncio.create_task(asked_over(h))
        await h.until(lambda: len(h.claude.pictures) == 2)
        legs.stopped(Why.PAGE)
        await task
        assert got(h)[0].startswith(LATE) and legs.went_to == []

    comes(tmp_path, f)


@pytest.mark.parametrize("looks_at", [1, 2])
@pytest.mark.parametrize(
    "words", ["oh no please don't come after all", "hold", "no robin no", "never mind"]
)
def test_no_dont_come_while_he_still_looks(
    tmp_path: Path, looks_at: int, words: str
) -> None:
    """At the picture, or for them in it. He isn't on his way yet, and it's more than a
    bare "stop", so nothing else would stop him before he has set off. "Hold" is what
    his hearing makes of "halt"."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.views_take = 8.0
        task = asyncio.create_task(asked_over(h))
        await h.until(lambda: len(h.claude.pictures) == looks_at)
        h.claude.answers("All right, I'll stay.")
        await h.says(words)
        await task
        assert legs.went_to == []

    comes(tmp_path, f)


@pytest.mark.parametrize("tool", ["go", "go_to_seen"])
def test_no_dont_come_before_he_has_done_anything(tmp_path: Path, tool: str) -> None:
    """He has only said "Hmm" by then, and already they can't cut his answer short."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        go = uses("go", place=legs.each[0]) if tool == "go" else to()
        h.senses.pictures, h.claude.views = [still()], ["Somebody.", THERE]
        for step in (5.0, LOOK), (0.1, go), (0.1, "I'm coming over."):
            h.claude.answers(*step)
        await h.called()
        task = asyncio.create_task(h.says("come over here please"))
        await asyncio.sleep(4)
        assert h.heard == ["Hmm."] and h.claude.pictures == []
        h.claude.answers("All right, I'll stay.")
        await h.says("no please don't come after all")
        await task
        assert legs.went_to == legs.asked == []

    comes(tmp_path, f)


def test_stop_reading_and_come_here(tmp_path: Path) -> None:
    """The words that ask him over don't call it off."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.pictures, h.claude.views = [still()], ["Somebody.", THERE]
        h.claude.answers(LOOK)
        h.claude.answers(to())
        h.claude.answers("I'm coming over.")
        await h.called()
        await h.says("stop reading and come here")
        assert len(legs.went_to) == 1

    comes(tmp_path, f)


def test_dont_go_there_come_here(tmp_path: Path) -> None:
    """That stops him on his way, a moment after it was said, and he's asked over with
    the same words."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(uses("go", place=legs.each[0]))
        h.claude.answers("I'm off.")
        h.senses.pictures, h.claude.views = [still()], ["Somebody.", THERE]
        for step in LOOK, to(), "I'm coming over.":
            h.claude.answers(step)
        legs.stops_in = 0.2
        await h.called()
        await h.says("go over there")
        await h.says("don't go there come over to me")
        assert len(legs.went_to) == 1

    comes(tmp_path, f)


def test_he_doesnt_set_off_until_theyve_finished(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.pictures, h.claude.views = [still(), still()], ["Somebody.", THERE]
        for step in LOOK, "I see you.", to(), "I'll stay.":
            h.claude.answers(step)
        await h.called()
        await h.says("can you see me")
        await h.hears("come over here")
        await h.says_more("is what i said to the cat")
        assert legs.went_to == [] and h.but_hum[-1] == "I'll stay."
        assert len(h.claude.pictures) == 1  # nor has anybody paid to find them

    comes(tmp_path, f)


def test_nobody_looks_for_it_once_hes_stopped(tmp_path: Path) -> None:
    """That look costs money."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.views_take = 3.0
        task = asyncio.create_task(asked_over(h))
        await h.until(lambda: len(h.claude.pictures) == 1)
        legs.stopped(Why.PAGE)
        await task
        assert got(h)[0].startswith(LATE) and len(h.claude.pictures) == 1

    comes(tmp_path, f)


def test_a_stop_from_the_page_before_it_was_their_turn(tmp_path: Path) -> None:
    """They ask in the middle of a story, and an adult who hears that says no. His turn
    with it only begins once the story is over."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(" ".join(["Once there was a dragon."] * 6))
        h.senses.pictures, h.claude.views = [still()], ["Somebody.", THERE]
        for step in LOOK, to(), "I'll stay here.":
            h.claude.answers(step)
        await h.called()
        story = asyncio.create_task(h.hears("tell me a story"))
        await h.until(lambda: h.claude.asked and h.heard)
        task = asyncio.create_task(h.says("come over here please"))
        await asyncio.sleep(0.5)
        assert len(h.claude.asked) == 1  # he's still telling it
        legs.stopped(Why.PAGE)
        await story
        await task
        assert legs.went_to == [] and got(h)[0].startswith(LATE)

    comes(tmp_path, f)


def test_nor_between_two_halves_of_it(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.pictures, h.claude.views = [still()], ["Somebody.", THERE]
        for step in (3.0, "Hello."), (LOOK,), (to(),), ("I'll stay here.",):
            h.claude.answers(*step)
        await h.called()
        await h.hears("come over here")
        await asyncio.sleep(0.3)
        legs.stopped(Why.PAGE)
        await asyncio.sleep(0.2)
        await h.senses.hears("by the sofa", True)
        await h.quiet()
        assert legs.went_to == [] and got(h)[0].startswith(LATE)

    comes(tmp_path, f)


@pytest.mark.parametrize("looks_at", [1, 2])
def test_a_cry_for_help_while_he_looks_round(tmp_path: Path, looks_at: int) -> None:
    """Whatever is said then waits for its turn, and looking may take half a minute. So
    he stops looking, and doesn't set off."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled, h.claude.views_take = ("bleeding",), 9.0
        task = asyncio.create_task(asked_over(h))
        await h.until(lambda: len(h.claude.pictures) == looks_at)
        h.claude.answers("Get a grown-up now.")
        began = h.loop.time()
        help_me = asyncio.create_task(h.says("help my sister is bleeding a lot"))
        # Once as soon as it was said, and then as a turn, which is what the adults get.
        await h.until(lambda: sum("bleeding" in x for x in h.claude.looked) == 2)
        assert h.loop.time() - began < 6
        await task
        await help_me
        assert legs.went_to == [] and h.but_hum[-1] == "Get a grown-up now."

    comes(tmp_path, f)


def test_nor_does_it_wait_if_it_came_just_before_he_looks(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled, h.claude.views_take = ("bleeding",), 9.0
        h.senses.pictures = [still()]
        for step in (5.0, LOOK), (0.1, "I'm listening."), (0.1, "Get a grown-up now."):
            h.claude.answers(*step)
        await h.called()
        task = asyncio.create_task(h.says("come over here please"))
        await asyncio.sleep(4)
        help_me = asyncio.create_task(h.says("help my sister is bleeding a lot"))
        began = h.loop.time()
        await h.until(lambda: sum("bleeding" in x for x in h.claude.looked) == 2)
        assert h.loop.time() - began < 7
        await task
        await help_me

    comes(tmp_path, f)


def test_nor_does_he_go_to_a_place_then(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled, h.claude.views_take = ("bleeding",), 9.0
        h.senses.pictures = [still()]
        for step in LOOK, uses("go", place=legs.each[0]), "I'm listening.", "Oh no.":
            h.claude.answers(step)
        await h.called()
        task = asyncio.create_task(h.says("go to where i am"))
        await h.until(lambda: len(h.claude.pictures) == 1)
        help_me = asyncio.create_task(h.says("help my sister is bleeding a lot"))
        await task
        await help_me
        assert legs.asked == []

    comes(tmp_path, f)


def test_chatter_doesnt_keep_him_from_looking(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.views_take = 4.0
        task = asyncio.create_task(asked_over(h))
        await h.until(lambda: len(h.claude.pictures) == 1)
        h.claude.answers("Lovely.")
        await h.says("dinner is in five minutes")
        await task
        assert len(legs.went_to) == 1

    comes(tmp_path, f)


def test_he_has_time_to_look_all_the_way_round(tmp_path: Path) -> None:
    """Three looks, each with a turn of his head, and then to find them in the last."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.views_take = 7.0
        h.senses.pictures = [still(n) for n in (7, 8, 9)]
        h.claude.views = ["Nobody.", "Nobody.", "Somebody.", THERE]
        for step in (LOOK, LOOK, LOOK, to(9)):
            h.claude.answers(step)
        h.claude.answers("I'm coming over.")
        await h.called()
        await h.says("come over here please")
        assert len(legs.went_to) == 1 and h.but_hum[-1] == "I'm coming over."

    comes(tmp_path, f)


def test_if_claude_is_gone_he_doesnt_drive_off(tmp_path: Path) -> None:
    """He says that his connection has gone, and falls asleep. It would be odd if he
    came all the same."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.pictures, h.claude.views = [still()], ["Somebody.", THERE]
        h.claude.answers(LOOK)
        h.claude.answers(to())
        h.claude.answers(Unreachable(Trouble.KEY))
        await h.called()
        await h.says("come over here please")
        assert len(legs.went_to) == 1 and legs.to == ""

    comes(tmp_path, f)


@pytest.mark.parametrize("gone", ["Claude", "the money"])
def test_he_gives_up_and_nobody_stopped_him(tmp_path: Path, gone: str) -> None:
    """Just after he has set off. He says that he can't talk, and then nothing of his
    way. Later he knows that it was he who stopped."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.pictures, h.claude.views = [still()], ["Somebody.", THERE]
        h.claude.answers(LOOK)
        h.claude.answers(to())
        if gone == "Claude":
            h.claude.answers(Unreachable(Trouble.KEY))
        else:
            legs.sets_off = lambda: h.store.spend(h.now(), 1000)
        await h.called()
        await h.says("come over here please")
        assert len(legs.went_to) == 1 and legs.to == ""
        said = len(h.but_hum)
        await asyncio.sleep(5)
        assert len(h.but_hum) == said
        h.goes_on(24 * 32)
        h.claude.answers("I had to stop.")
        await h.called()
        await h.says("why didn't you come")
        assert h.sent()["wheels"] == {"to": WHO, "how": GAVE_UP}

    comes(tmp_path, f)


def test_no_picture_outlives_its_conversation(tmp_path: Path) -> None:
    """Nor the one before, if nothing came of the last."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.pictures = [still(), NoStill("his eyes are covered")]
        h.claude.views = ["Somebody."]
        for step in LOOK, LOOK, "I can't see you now.":
            h.claude.answers(step)
        await h.called()
        await h.says("come over here please")
        assert h.mind.sight.has_one
        await asyncio.sleep(mind.CARRY_ON.total_seconds() + 10)
        assert not h.mind.sight.has_one

    comes(tmp_path, f)


def test_without_a_map_hes_not_offered_it(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        def offered() -> bool:
            return "go_to_seen" in {t["name"] for t in h.claude.asked[-1].tools}

        legs.why = Why.NO_MAP
        h.claude.answers("Hello.")
        await h.called()
        await h.says("hello")
        assert not offered()
        legs.why, legs.each = None, []
        h.goes_on(1)
        h.claude.answers("Hello.")
        await h.called()
        await h.says("hello again")
        assert offered()

    comes(tmp_path, f)


def test_hes_told_where_he_is_if_he_knows(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        for _ in range(2):
            h.claude.answers("In the kitchen.")
        await h.called()
        await h.says("where are you")
        assert not {"where_you_are", "voice_came_from"} & {*h.sent()}
        assert "where_he_is" not in h.claude.checked[-1]
        legs.near = [Bearing("the kitchen", 0, 0), Bearing("the plant", -90, 3)]
        await h.says("where are you")
        places = ["you're at the kitchen", "the plant: about 3 m away, to your right"]
        assert h.sent()["where_you_are"] == places
        assert h.claude.checked[-1]["where_he_is"] == places

    comes(tmp_path, f)
