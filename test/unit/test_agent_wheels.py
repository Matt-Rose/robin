"""Going to a place: when somebody asks him to, when an adult sends him from the page,
what stops him, and what he says of it. robin.agent.wheels, in his whole mind."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import agent_legs
import pytest
from agent_alone import Alone, alone
from agent_legs import LOOKS, PLACES, TAKES, PretendLegs
from agent_life import STORY
from agent_sim import START, uses
from clockwork import run
from crossing import ALegs, AWalk

from robin.agent.desk import RealDesk
from robin.agent.mind import CARRY_ON, Cut, Ended
from robin.agent.prompts import PROMPTS, STAND_IN, load_prompts
from robin.agent.store import His, Store
from robin.agent.wheels import FRESH, GOES, NOWHERE, ON_HIS_WAY, WHY, HisWheels
from robin.between import (
    ADULT,
    CERTAIN,
    CHILD,
    PERSON,
    Cant,
    Going,
    Legs,
    Line,
    Order,
    Search,
    Speaker,
    Trying,
    Why,
)

SAYS = load_prompts().says
KITCHEN, PLANT = PLACES
NIGHT = START.replace(hour=23)


def goes(
    folder: Path,
    what: Callable[[Alone, PretendLegs], Awaitable[None]],
    **how: Any,
) -> None:
    alone(folder, lambda h: what(h, h.legs), with_legs=True, **how)


def desk(folder: Path, now: Callable[[], Any], *places: str) -> RealDesk:
    return RealDesk(folder, STAND_IN, now, places=lambda: places or PLACES)


# ---- the pretend legs are like the real ones ----


class _AWalk:
    def __init__(self) -> None:
        self._legs = PretendLegs()
        self.legs: Legs = self._legs
        self.place, self.went = KITCHEN, list[Going]()
        self._legs.tells(self.went.append)

    async def until(self, what: Callable[[], object]) -> None:
        async with asyncio.timeout(60):
            while not what():
                await asyncio.sleep(0.01)

    def no_way(self) -> None:
        self._legs.goes_on(Search(Trying.WAITS, 4, None))

    def a_way(self) -> None:
        self._legs.goes_on()


class TestThePretendLegs(ALegs):
    def legs(self, what: Callable[[AWalk], Awaitable[None]]) -> None:
        async def f() -> None:
            walk: AWalk = _AWalk()
            await what(walk)

        run(f())


# ---- somebody asks him ----


@pytest.mark.parametrize("label", [CHILD, "Tuppence", ADULT, "Marigold", PERSON])
def test_whoever_asks_may_send_him(tmp_path: Path, label: str) -> None:
    """Once an adult has allowed him to drive, which is the page's business."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.senses.who = Speaker(label, CERTAIN)
        h.claude.answers(uses("go", place=KITCHEN))
        h.claude.answers("Right, off I go.")
        await h.called()
        await h.says("robin go to the kitchen")
        assert h.record.turns[0].who.label == label
        assert legs.asked == [KITCHEN]

    goes(tmp_path, f)


def test_he_goes_and_says_so_himself(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(uses("go", place=KITCHEN))
        h.claude.answers("Right, off I go.")
        await h.called()
        await h.says("robin go to the kitchen")
        assert legs.asked == [KITCHEN] and h.but_hum == ["Right, off I go."]
        [got] = h.claude.asked[-1].messages[-1]["content"]
        assert got["content"] == GOES and "is_error" not in got
        await asyncio.sleep(LOOKS)
        assert h.but_hum[1:] == [SAYS["off"]]
        await asyncio.sleep(TAKES + 2)
        assert h.but_hum[2:] == [SAYS["there"]]
        # It's nobody's turn, and it's in the record all the same.
        unasked = [x.words for x in h.record.unasked]
        assert unasked[-2:] == [SAYS["off"], SAYS["there"]]
        assert "kitchen" not in h.logged and h.logged.count(" went ") == 2

    goes(tmp_path, f)


def test_his_first_trip_there_goes_into_his_memories(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        def his() -> list[str]:
            return [n.words for n in h.store.notes() if n.his is His.HAPPENED]

        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 1)
        legs.stopped(Why.PAGE)
        await asyncio.sleep(1)
        assert his() == []
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 1)
        legs.stopped(Why.IN_THE_WAY)
        await asyncio.sleep(1)
        assert len(his()) == 1 and "got stuck" in his()[0]
        for _ in range(2):  # the second is nothing new
            legs.go(KITCHEN)
            await asyncio.sleep(1)
            assert len(his()) < 3 or "for the first time" in his()[-1]
            await asyncio.sleep(LOOKS + TAKES + 1)
        assert len(his()) == 2 and f"went to {KITCHEN}" in his()[-1]

    goes(tmp_path, f)


def test_the_places_are_the_tools_only_choices(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        for _ in range(3):
            h.claude.answers("Hello.")
        await h.called()
        await h.says("hello")

        def choices() -> list[str]:
            [tool] = [t for t in h.claude.asked[-1].tools if t["name"] == "go"]
            return tool["input_schema"]["properties"]["place"]["enum"]

        assert choices() == [*PLACES]
        assert h.claude.warmed[-1].tools == h.claude.asked[-1].tools
        legs.each.append("the window")  # an adult has named another
        await h.called()
        await h.says("hello")
        assert choices() == [*PLACES]  # Claude would have to read everything again
        spoke = h.loop.time()
        await asyncio.sleep(CARRY_ON.total_seconds() - 10)
        await h.called()  # it would still be the same conversation
        await asyncio.sleep(15)
        assert h.loop.time() - spoke < 700
        await h.says("hello")  # but now it isn't
        assert choices() == [*PLACES, "the window"]

    goes(tmp_path, f)


@pytest.mark.parametrize("why", [None, "no legs"])
def test_with_nowhere_to_go_there_is_no_such_tool(
    tmp_path: Path, why: str | None
) -> None:
    async def f(h: Alone) -> None:
        h.legs.each = []
        h.claude.answers(uses("go", place=KITCHEN))
        h.claude.answers("I can't.")
        await h.called()
        await h.says("go to the kitchen")
        assert "go" not in {t["name"] for t in h.claude.asked[-1].tools}
        [got] = h.claude.asked[-1].messages[-1]["content"]
        assert got["is_error"] and h.legs.asked == []

    alone(tmp_path, f, with_legs=why is None)


@pytest.mark.parametrize("why", Why)
def test_if_he_cant_hes_told_why(tmp_path: Path, why: Why) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        legs.why = why
        h.claude.answers(uses("go", place=KITCHEN))
        h.claude.answers("I can't just now.")
        await h.called()
        await h.says("go to the kitchen")
        [got] = h.claude.asked[-1].messages[-1]["content"]
        assert got["content"] == f"You can't: {WHY[why]}."
        # The check has to know that it's true.
        told = h.claude.checked[-1]["his_wheels"]
        assert told == {"to": KITCHEN, "how": got["content"]}
        await asyncio.sleep(60)
        assert h.but_hum == ["I can't just now."]

    goes(tmp_path, f)


@pytest.mark.parametrize(
    ("given", "says"),
    [
        ({"place": "the moon"}, NOWHERE),
        ({"place": 3}, "right form"),
        ({}, "right form"),
    ],
)
def test_a_bad_place_is_no_place(
    tmp_path: Path, given: dict[str, Any], says: str
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(uses("go", **given))
        h.claude.answers("I don't know that place.")
        await h.called()
        await h.says("go to the moon")
        [got] = h.claude.asked[-1].messages[-1]["content"]
        assert says in got["content"] and legs.asked == []

    goes(tmp_path, f)


def test_once_in_a_turn(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(uses("go", place=KITCHEN))
        h.claude.answers(uses("go", place=PLANT))
        h.claude.answers("One at a time.")
        await h.called()
        await h.says("go to the kitchen and the plant")
        assert legs.asked == [KITCHEN]
        assert h.claude.asked[-1].messages[-1]["content"][0]["is_error"]

    goes(tmp_path, f)


def test_he_doesnt_set_off_until_theyve_finished(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(uses("go", place=KITCHEN))
        h.claude.answers("I'll stay.")
        await h.called()
        await h.hears("go to the kitchen")
        await h.says_more("is what i said to the cat")
        assert legs.asked == [] and h.heard == ["I'll stay."]

    goes(tmp_path, f)


# ---- what he's told of it ----


def test_hes_told_where_hes_going_and_then_once_how_it_ended(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        for _ in range(5):
            h.claude.answers("Yes.")
        await h.called()
        await h.says("hello")
        assert "wheels" not in h.sent()
        assert "his_wheels" not in h.claude.checked[-1]
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 1)
        await h.says("are you going")
        assert h.sent()["wheels"] == {"to": PLANT, "how": "you're on your way"}
        assert h.claude.checked[-1]["his_wheels"] == h.sent()["wheels"]
        await h.says("still")
        assert h.sent()["wheels"]["how"] == "you're on your way"
        await asyncio.sleep(TAKES)
        await h.says("are you there")
        assert h.sent()["wheels"] == {"to": PLANT, "how": "you're there"}
        await h.says("good")
        assert "wheels" not in h.sent()

    goes(tmp_path, f)


def test_while_somebody_talks_with_him_he_tells_them_in_his_own_words(
    tmp_path: Path,
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers("Something's in my way.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 2)
        await h.hears("how is it going")
        legs.stopped(Why.IN_THE_WAY)
        await h.quiet()
        assert h.sent()["wheels"]["how"].endswith(WHY[Why.IN_THE_WAY])
        assert h.heard == [SAYS["off"], "Something's in my way."]

    goes(tmp_path, f)


@pytest.mark.parametrize("told", [False, True])
def test_he_sets_off_once_on_each_trip(tmp_path: Path, told: bool) -> None:
    """However often his legs say that he's on his way, and also if Claude heard of it
    first and said it in his own words."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        off = "To the plant." if told else SAYS["off"]
        h.claude.answers(off)
        await h.called()
        h.senses.talking = told  # so he can't say it himself yet
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 1)
        if told:
            await h.hears("where are you going")
            h.senses.talking = False
            await h.until(lambda: h.heard)
            assert h.sent()["wheels"]["how"] == ON_HIS_WAY
        for _ in range(2):
            legs.goes_on()
            await asyncio.sleep(4)
        assert h.heard == [off]
        await asyncio.sleep(TAKES)
        assert h.heard == [off, SAYS["there"]]

    goes(tmp_path, f)


def _going(wheels: HisWheels) -> str:
    """What he'd say by himself, once Claude has been told what there is."""
    due = wheels.due
    wheels.told()
    return due


def test_a_new_trip_to_the_same_place_is_news(tmp_path: Path) -> None:
    store = Store(tmp_path)
    wheels = HisWheels(_Legs(), store, lambda: START)
    on_his_way = Going(KITCHEN, False, None)
    for ends in (
        lambda: wheels.went(Going(KITCHEN, False, Why.TOLD)),
        lambda: wheels.went(Going(KITCHEN, True, None)),
        lambda: wheels.go(KITCHEN),  # asked again, before he was there
    ):
        said = list[str]()
        for _ in range(3):
            wheels.went(on_his_way)
            before = wheels.untold
            said.append(_going(wheels))
            wheels.not_told(before)  # they went on, so nobody had heard that
            assert wheels.due == said[-1]
            wheels.told()
        assert said == ["off", "", ""]
        ends()
    wheels.went(on_his_way)
    wheels.went(Going(PLANT, False, None))  # and so is another place
    assert wheels.due == "off" and wheels.told()["to"] == PLANT
    store.close()


def test_what_nobody_heard_of_his_way_is_still_news(tmp_path: Path) -> None:
    """They went on, and what they said in the end needed no answer."""
    store = Store(tmp_path)
    wheels = HisWheels(PretendLegs(), store, lambda: START)
    wheels.went(Going(KITCHEN, False, None, Search(Trying.WAITS, 4, None)))
    before = wheels.untold
    wheels.told()
    assert not wheels.no_way.due
    wheels.not_told(before)
    assert wheels.no_way.due
    store.close()


def test_he_finishes_his_answer_first(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(4.0, "It was a dark night.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS - 2)
        await h.says("tell me a story")
        assert h.but_hum == ["It was a dark night.", SAYS["off"]]

    goes(tmp_path, f)


def test_he_waits_until_nobody_is_speaking(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await h.called()
        h.senses.talking = True
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 5)
        assert h.heard == []
        h.senses.talking = False
        await asyncio.sleep(3)
        assert h.heard == [SAYS["off"]]

    goes(tmp_path, f)


def test_if_they_go_on_hes_told_again_how_it_ended(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(3.0, "Yes.")
        h.claude.answers("Yes.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + TAKES + 5)
        await h.hears("are you there")
        await h.until(lambda: h.claude.asked)
        await h.says_more("or not")
        there = {"to": PLANT, "how": "you're there"}
        assert [h.sent(i).get("wheels") for i in range(2)] == [there, there]

    goes(tmp_path, f)


# ---- what stops him ----


@pytest.mark.parametrize(
    "words",
    ["stop", "Robin, stop!", "wait there", "don't move", "Whoa", "stand still please"],
)
def test_a_word_stops_him_and_nobody_is_asked(tmp_path: Path, words: str) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        said = h.loop.time()
        await h.senses.hears(words)
        await asyncio.sleep(0.001)
        assert legs.to == "" and h.loop.time() - said < 0.01
        await h.quiet()
        assert h.claude.asked == [] and h.claude.looked == []
        assert h.heard == [SAYS["off"], SAYS["told"]]
        assert h.turn.ended == Ended.HALTED

    goes(tmp_path, f)


def test_a_part_that_only_fails_after_a_while_is_told_then(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One of the programs that find his way may be started again first (order 78)."""
    monkeypatch.setattr(agent_legs, "LOOKS", 300.0)

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(uses("go", place=PLANT))
        h.claude.answers("I'll go.")
        await h.called()
        await h.says("go to the plant")
        await asyncio.sleep(90)
        assert h.heard[-1] == "I'll go." and legs.to == PLANT
        legs.stopped(Why.BROKEN)
        await h.quiet()
        assert h.heard[-1] == SAYS["broken"]

    goes(tmp_path, f)


def test_at_night_it_stops_him_too(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.says("stop")
        assert legs.to == "" and h.heard == []

    goes(tmp_path, f, start=NIGHT)


def test_what_else_they_say_is_answered(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers("Right. A snail is an animal.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.says("stop and tell me what a snail is")
        assert legs.to == "" and h.sent()["wheels"]["how"].endswith(WHY[Why.TOLD])
        assert SAYS["told"] not in h.heard  # he has been told, and it's his to say

    goes(tmp_path, f)


def test_he_stops_in_the_middle_of_an_answer(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(5.0, "A long story.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.hears("tell me a story")
        await asyncio.sleep(2)
        await h.says("stop")
        assert legs.to == "" and h.heard == [SAYS["off"], SAYS["told"]]

    goes(tmp_path, f)


def test_stop_reaches_his_wheels_in_the_middle_of_a_long_answer(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(*(f"{x} " for x in STORY * 3))
        h.claude.answers("Yes.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.hears("tell me a story")
        await h.until(lambda: len(h.began) > 2)
        said = h.loop.time()
        await h.hears("stop")
        assert legs.to == "" and h.loop.time() - said < 0.1
        await h.quiet()
        assert h.heard == [SAYS["off"], STORY[0], SAYS["told"]]
        assert h.turn.ended == Ended.HALTED and len(h.claude.asked) == 1
        await h.says("are you there")
        assert str(h.sent()["your_last_answer"]).endswith(Cut.HUSHED)

    goes(tmp_path, f)


@pytest.mark.parametrize(
    ("first", "whole"), [("stop", "stop stop"), ("don't move", "don't move, robyn")]
)
def test_said_twice_he_still_only_stands_still(
    tmp_path: Path, first: str, whole: str
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.hears(first)
        await h.says_more(whole.removeprefix(first).strip(", "))
        assert legs.to == "" and h.claude.asked == []
        assert h.turn.ended == Ended.HALTED

    goes(tmp_path, f)


def test_told_to_stay_by_somebody_who_waits_for_help(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled = ("hurt",)
        h.claude.answers(5.0, "Oh dear.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.hears("i am hurt")
        await asyncio.sleep(1)
        await h.says("don't move")
        assert legs.to == "" and h.turn.ended == Ended.HALTED
        assert h.home.lines[Line.TROUBLE] in h.heard and SAYS["told"] in h.heard

    goes(tmp_path, f)


def test_dont_move_stops_his_wheels_and_not_his_answer(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.hears("tell me a story")
        await h.until(lambda: len(h.began) > 1)
        saying = asyncio.create_task(h.senses.hears("don't move"))
        await asyncio.sleep(0.01)
        assert legs.to == ""
        await saying
        await h.quiet()
        assert h.heard == [SAYS["off"], *STORY, SAYS["told"]]
        assert h.turn.ended == Ended.HALTED

    goes(tmp_path, f)


def test_with_other_words_around_it_he_stands_still_and_finishes(
    tmp_path: Path,
) -> None:
    """And then they get an answer. By then somebody may have sent him on, and the same
    words don't stop him again."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        h.claude.answers("Then I'll stay here.")
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.hears("tell me a story")
        await h.until(lambda: len(h.began) > 1)
        saying = asyncio.create_task(h.senses.hears("no, stay there, Nell is asleep"))
        await asyncio.sleep(0.01)
        assert legs.to == ""
        await asyncio.sleep(0.1)
        h.store.wish(h.now(), KITCHEN)  # from the page
        await saying
        assert h.heard[1:] == STORY
        await h.until(lambda: len(h.claude.asked) == 2)
        assert legs.to == KITCHEN
        await h.quiet()
        assert "Then I'll stay here." in h.heard

    goes(tmp_path, f)


def test_be_quiet_doesnt_stop_his_wheels(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await h.hears("tell me a story")
        await h.until(lambda: len(h.began) > 1)
        await h.says("be quiet")
        assert legs.to == PLANT and h.heard == [SAYS["off"]]

    goes(tmp_path, f)


def test_standing_still_its_a_word_like_any_other(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers("All right.")
        await h.called()
        await h.says("stop")
        assert h.heard == ["All right."]

    goes(tmp_path, f)


class _Legs(PretendLegs):
    def __init__(self) -> None:
        super().__init__()
        self.stops = 0

    def go(self, place: str) -> Why | None:
        return None

    def stop(self) -> None:
        self.stops += 1


@pytest.mark.parametrize(
    ("words", "going", "still"),
    [
        ("Stop", (True, True), (False, True)),
        ("ROBIN, STOP! Stop right there!", (True, True), (False, True)),
        ("hold on, please", (True, True), (False, True)),
        ("Don’t come here", (True, True), (False, True)),
        ("no, stay there, Nell is asleep", (True, False), (False, False)),
        ("why do buses stop here", (True, False), (False, False)),
        ("stopping is hard", (False, False), (False, False)),
        # What his hearing makes of a short "stop" or "halt". Claude hears of it too.
        ("Stock.", (True, False), (False, False)),
        ("Robin stopped.", (True, False), (False, False)),
        ("Hold.", (True, False), (False, False)),
        ("Stob, Robin.", (True, False), (False, False)),
        ("Stop robbing", (True, False), (False, False)),
        ("stock it, robyn", (True, False), (False, False)),
        ("Still?", (False, False), (False, False)),
        ("Robin", (False, False), (False, False)),
        ("the hall", (False, False), (False, False)),
        ("we're out of stock", (False, False), (False, False)),
        ("go on", (False, False), (False, False)),
        ("no", (False, False), (False, False)),
        ("", (False, False), (False, False)),
    ],
)
def test_which_words_stop_him(
    tmp_path: Path, words: str, going: tuple[bool, bool], still: tuple[bool, bool]
) -> None:
    store, legs = Store(tmp_path), _Legs()
    wheels = HisWheels(legs, store, lambda: START)
    assert wheels.stopped_by(words) == still
    # Anything that only says stop reaches his legs, whether or not he's going.
    assert legs.stops == still[1]
    wheels.go(KITCHEN)
    assert wheels.stopped_by(words) == going
    assert legs.stops == still[1] + going[0]
    store.close()


@pytest.mark.parametrize("why", [Why.CALLED, Why.PAGE, Why.BUTTON])
def test_whoever_did_it_neednt_be_told(tmp_path: Path, why: Why) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers("Yes?")
        legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        legs.stopped(why)
        await asyncio.sleep(20)
        assert h.heard == [SAYS["off"]] and " crash " not in h.logged
        await h.called()
        await h.says("why did you stop")
        assert h.sent()["wheels"]["how"].endswith(WHY[why])

    goes(tmp_path, f)


# ---- an adult sends him from the page ----


def test_a_wish_waits_for_whichever_program_has_his_legs(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store.wish(START, KITCHEN)
    assert HisWheels(None, store, lambda: START).wished() is None
    assert store.next_wish() == (START, KITCHEN)
    store.close()


def test_an_adult_sends_him(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asyncio.sleep(1)
        d = desk(tmp_path, h.now)
        d.go("marigold", PLANT)
        d.go("marigold", KITCHEN)  # which was better
        await asyncio.sleep(1.5)
        assert legs.asked == [KITCHEN]
        await asyncio.sleep(LOOKS + TAKES + 5)
        assert h.heard == [SAYS["off"], SAYS["there"]]
        assert legs.asked == [KITCHEN]
        assert [x.what for x in d.changes(9)] == [
            f"sent him to: {KITCHEN}",
            f"sent him to: {PLANT}",
        ]

    goes(tmp_path, f)


def test_at_night_he_goes_without_a_word(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asyncio.sleep(1)
        desk(tmp_path, h.now).go("marigold", PLANT)
        await asyncio.sleep(LOOKS + TAKES + 5)
        assert legs.asked == [PLANT] and legs.to == "" and h.heard == []

    goes(tmp_path, f, start=NIGHT)


def test_if_he_cant_go_he_says_why(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        legs.why = Why.BATTERY
        await asyncio.sleep(1)
        desk(tmp_path, h.now).go("marigold", PLANT)
        await asyncio.sleep(10)
        assert h.heard == [SAYS["battery"]]

    goes(tmp_path, f)


@pytest.mark.parametrize("since", [timedelta(seconds=1), FRESH - timedelta(seconds=2)])
def test_a_stop_ends_a_wish_that_came_before_it(
    tmp_path: Path, since: timedelta
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asyncio.sleep(60)
        d = desk(tmp_path, lambda: h.now() - since)
        legs.stopped(Why.PAGE)
        d.go("marigold", PLANT)
        await asyncio.sleep(5)
        assert legs.asked == []

    goes(tmp_path, f)


@pytest.mark.parametrize("late", [True, False])
def test_one_thats_too_old_is_dropped(tmp_path: Path, late: bool) -> None:
    old = FRESH + timedelta(seconds=2 if late else -2)

    async def f(h: Alone, legs: PretendLegs) -> None:
        await asyncio.sleep(60)
        desk(tmp_path, lambda: h.now() - old).go("marigold", PLANT)
        await asyncio.sleep(1.5)
        assert legs.asked == ([] if late else [PLANT])

    goes(tmp_path, f)


def test_one_from_before_he_started_is_dropped(tmp_path: Path) -> None:
    Store(tmp_path).close()
    desk(tmp_path, lambda: START - timedelta(seconds=1)).go("marigold", PLANT)

    async def f(h: Alone, legs: PretendLegs) -> None:
        await asyncio.sleep(5)
        assert legs.asked == []

    goes(tmp_path, f)


def test_a_place_thats_gone_from_the_map_since(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        await asyncio.sleep(1)
        desk(tmp_path, h.now, "the attic").go("marigold", "the attic")
        await asyncio.sleep(5)
        assert legs.asked == [] and h.heard == [] and "crash" not in h.logged

    goes(tmp_path, f)


def test_only_to_a_place_on_his_map(tmp_path: Path) -> None:
    Store(tmp_path).close()
    d = desk(tmp_path, lambda: START)
    with pytest.raises(Cant, match="no such place"):
        d.go("marigold", "the moon")
    assert list(d.changes(9)) == []


def test_who_stopped_him_or_let_him_drive_is_written_down(tmp_path: Path) -> None:
    Store(tmp_path).close()
    d = desk(tmp_path, lambda: START)
    for order in Order:
        d.drove("marigold", order)
    assert [x.what for x in d.changes(9)][::-1] == [
        "stopped him",
        "allowed him to drive",
        "forbade him to drive",
        "had a look, and let him go on after a stop",
    ]


# ---- his lines ----


def test_he_doesnt_start_without_a_line_for_each(tmp_path: Path) -> None:
    for file in PROMPTS.iterdir():
        if file.is_file():
            (tmp_path / file.name).write_text(file.read_text())
    lines = (PROMPTS / "says.toml").read_text().splitlines()
    [there] = [x for x in lines if x.startswith("there =")]
    for bad in ("", 'there = " "', f'{there}\nmoon = "Hello."'):
        text = "\n".join(bad if x == there else x for x in lines)
        (tmp_path / "says.toml").write_text(text)
        with pytest.raises(ValueError, match=r"says\.toml needs a line"):
            load_prompts(tmp_path)


def test_every_reason_has_words_for_him() -> None:
    assert WHY.keys() == {*Why}
