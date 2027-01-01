"""What he says in his own words while he sees no way, and nobody has spoken to him:
robin.agent.remark, in his whole mind. When he's asked is in test_agent_no_way.py."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from agent_alone import Alone, alone
from agent_legs import LOOKS, PLACES, PretendLegs
from agent_sim import CHECKED, START, done, fails, uses

from robin.agent.claude import End, Unreachable, Why as Ends
from robin.agent.may_have import Seen
from robin.agent.models import CHECK, cost
from robin.agent.no_way import A_WAY_AGAIN, GAP, MOST as TIMES, NO_WAY, NOW, STILL
from robin.agent.prompts import load_prompts
from robin.agent.remark import MOST, NOBODY, PATIENCE
from robin.agent.store import OVER
from robin.between import (
    Ahead,
    Going,
    Health,
    Heard,
    Line,
    Part,
    Search,
    Signed,
    Trouble,
    Trying,
    Unwell,
    Went,
    Why,
)

SAYS = load_prompts().says
KITCHEN, PLANT = PLACES
NIGHT = START.replace(hour=23)
WAITS, MOVES, UNDER = Trying.WAITS, Trying.MOVES, Trying.LOOKS
NOT_SURE = "I'm not sure of the way yet, so I'll wait a moment."
BACK = "Then I'll back off and look again."
NOWHERE = Unreachable(Trouble.NETWORK, False)


def searches(
    folder: Path,
    what: Callable[[Alone, PretendLegs], Awaitable[None]],
    **how: Any,
) -> None:
    """He's on his way, and has said so."""

    async def f(h: Alone) -> None:
        h.legs.takes = 900.0
        h.legs.go(PLANT)
        await asyncio.sleep(LOOKS + 3)
        await what(h, h.legs)

    alone(folder, f, with_legs=True, **how)


def tries(
    legs: PretendLegs, what: Trying = WAITS, s: float = 4, ahead: Ahead | None = None
) -> None:
    legs.goes_on(Search(what, s, ahead))


async def called_and_sent_on(h: Alone, legs: PretendLegs) -> None:
    """His name stops his wheels, before his mind hears of it."""
    legs.stopped(Why.CALLED)
    await h.called()
    legs.go(PLANT)
    await asyncio.sleep(LOOKS + 3)


def since(h: Alone) -> list[str]:
    """What was heard of him after he had set off."""
    return [x for x in h.but_hum if x != SAYS["off"]]


# ---- with nobody talking to him ----


def test_he_says_soon_that_hes_looking_for_a_way_and_how_it_goes_on(
    tmp_path: Path,
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE, BACK, "There, now I see how to go."]
        began, sets_off = h.loop.time(), len(h.began)
        tries(legs, WAITS, ahead=Ahead.LOW)
        await asyncio.sleep(12)
        assert since(h) == [NOT_SURE] and h.began[sets_off] - began < 5
        tries(legs, MOVES, 16)
        await asyncio.sleep(20)
        assert since(h) == [NOT_SURE, BACK]
        legs.goes_on()
        await asyncio.sleep(20)
        assert since(h)[2:] == ["There, now I see how to go."]

        first, second, third = h.claude.asked_by_himself
        assert first.keys() == {"by_yourself", "when", "wheels"}
        assert first["by_yourself"] == NOBODY
        wheels = {k: x for k, x in first["wheels"].items() if k != "in_front_of_you"}
        assert wheels == {
            "to": PLANT,
            "how": NO_WAY,
            "for": "a few seconds",
            "trying_now": NOW[WAITS],
        }
        assert first["wheels"]["in_front_of_you"].startswith("something low")
        assert second["wheels"]["you_said"] == NOT_SURE
        assert third["wheels"]["how"] == A_WAY_AGAIN
        # It was only talk: he goes on just as before.
        assert legs.to == PLANT and legs.asked == [PLANT] and h.claude.asked == []

    searches(tmp_path, f)


def test_if_he_gives_up_he_says_why(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await asyncio.sleep(12)
        legs.stopped(Why.IN_THE_WAY)
        await asyncio.sleep(12)
        assert since(h) == [NOT_SURE, SAYS["in_the_way"]]
        assert len(h.claude.remarked) == 1

    searches(tmp_path, f)


def test_he_may_say_nothing_and_then_isnt_asked_again_at_once(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        tries(legs)
        await asyncio.sleep(GAP.total_seconds() + 10)
        assert len(h.claude.remarked) == 1 and since(h) == []
        assert " said_by_himself how=nothing sentences=0" in h.logged

    searches(tmp_path, f)


@pytest.mark.parametrize(
    "end",
    [
        uses("go", place=KITCHEN),
        uses("remember", fact="There's a chair in the hall."),
        uses("take_picture", question="What is it?", small_print=False),
        End(Ends.CUT, done().usage),
        End(Ends.DECLINED, done().usage),
    ],
)
def test_a_tool_does_nothing_here(tmp_path: Path, end: End) -> None:
    """So what he says can't send him anywhere, and nothing is kept of it."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [end]
        tries(legs)
        await asyncio.sleep(15)
        assert len(h.claude.remarked) == 1 and since(h) == []
        assert legs.asked == [PLANT] and legs.to == PLANT
        assert h.claude.pictures == [] and h.store.notes() == []

    searches(tmp_path, f)


def test_a_whole_search_costs_no_more_than_so_many_times(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [f"{NOT_SURE} {n} times." for n in ["Two"] * 20]
        at = list[float]()
        for n in range(75):  # as his legs told it, with the real ROS 2, and longer
            tries(legs, (WAITS, MOVES, UNDER)[n % 3], 4 * n)
            before = len(h.claude.remarked)
            await asyncio.sleep(4)
            at += [h.loop.time()] * (len(h.claude.remarked) - before)
        assert len(at) == TIMES
        gaps = [b - a for a, b in zip(at, at[1:], strict=False)]
        assert min(gaps) > GAP.total_seconds() - 5
        assert at[-1] - at[0] > 3 * STILL.total_seconds()  # it lasts a while

    searches(tmp_path, f)


def test_it_doesnt_open_his_ears(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await asyncio.sleep(12)
        assert since(h) == [NOT_SURE] and h.asleep
        assert "woken" not in h.logged and "conversation" not in h.logged

    searches(tmp_path, f)


# ---- it's nobody's turn, and nothing to remember ----


def test_its_in_the_record_as_something_that_nobody_asked_for(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE, BACK]
        tries(legs)
        await asyncio.sleep(12)
        assert [x.words for x in h.store.by_himself(None)] == [SAYS["off"], NOT_SURE]
        assert h.store.list() == []  # there's no conversation, and none begins
        h.claude.answers("Hello.")
        await called_and_sent_on(h, legs)
        await h.says("hello")
        tries(legs)
        await asyncio.sleep(12)
        c = h.record
        assert [x.words for x in c.unasked] == [BACK]
        assert [t.heard for t in c.turns] == ["hello"] and c.after == []
        assert [p.words for p in c.turns[0].parts] == ["Hello."]
        # Notes are taken of what was said to him and what he answered.
        await asyncio.sleep(OVER.total_seconds() + 90)
        notes = str([r.messages for r in h.claude.noted])
        assert BACK not in notes and "hello" in notes
        assert NOT_SURE.split()[2] not in h.logged

    searches(tmp_path, f)


def test_what_he_knows_of_people_isnt_sent_with_it(tmp_path: Path) -> None:
    """Nobody can tell who's near him."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers("I'm sorry to hear it.")
        await called_and_sent_on(h, legs)
        await h.says("i'm afraid of a wombat but don't tell nell")
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await asyncio.sleep(12)
        [asked] = h.claude.remarked
        assert since(h)[-1] == NOT_SURE
        assert len(asked.messages) == 1 and "wombat" not in str(asked.messages)
        # But it's the same him: his instructions are read already, and cost little.
        his = h.claude.asked[-1]
        same = asked.system, asked.tools, asked.model
        assert same == (his.system, his.tools, his.model)
        checked = h.claude.checked[-1]
        assert checked["they_said"] == "" and checked["earlier"] == []

    searches(tmp_path, f)


def test_whoever_talks_with_him_next_knows_what_he_said(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await asyncio.sleep(12)
        legs.stopped(Why.IN_THE_WAY)
        await asyncio.sleep(12)
        h.claude.answers("That was me.")
        h.claude.answers("Yes.")
        await h.called()
        await h.says("what did you say")
        assert h.sent()["wheels"]["you_said"] == NOT_SURE
        assert h.claude.checked[-1]["his_wheels"] == h.sent()["wheels"]
        await h.says("i see")
        assert "wheels" not in h.sent()

    searches(tmp_path, f)


# ---- it goes through the check ----


def test_the_check_is_told_what_he_was(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [f"[curious] {NOT_SURE} {BACK}"]
        tries(legs)
        await asyncio.sleep(15)
        assert since(h) == [NOT_SURE, BACK]  # and no look goes with it
        first, second = h.claude.checked
        assert first["his_wheels"] == h.claude.asked_by_himself[0]["wheels"]
        assert (first["he_has_said"], second["he_has_said"]) == ([], [NOT_SURE])

    searches(tmp_path, f)


def test_what_the_check_stops_isnt_said_nor_what_comes_after_it(
    tmp_path: Path,
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.judge = fails("chair")
        h.claude.remarks = [f"There's a chair here. {NOT_SURE}", f"{BACK} A chair. Oh."]
        tries(legs, WAITS)
        await asyncio.sleep(GAP.total_seconds() + 5)
        assert since(h) == [] and len(h.claude.remarked) == 1  # not again
        assert " sentence_stopped rule=unfit sentence=1" in h.logged
        tries(legs, MOVES)
        await asyncio.sleep(15)
        assert since(h) == [BACK]

    searches(tmp_path, f)


def test_if_the_check_itself_fails_its_still_news(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE, BACK]
        h.claude.check_fails = NOWHERE
        tries(legs)
        await asyncio.sleep(10)
        assert since(h) == []
        h.claude.check_fails = None
        await asyncio.sleep(GAP.total_seconds())
        assert since(h) == [BACK]

    searches(tmp_path, f)


def test_after_a_long_one_hes_asked_again_once_its_over(tmp_path: Path) -> None:
    """However long that takes, and whatever he's trying by then."""
    slowly = f"I'm looking for {'another ' * 50}way."

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [f"{slowly} {BACK}"]
        tries(legs, WAITS)
        await h.until(lambda: h.claude.remarked)
        asked = h.loop.time()
        await asyncio.sleep(5)
        tries(legs, MOVES)
        await h.until(lambda: slowly in h.heard)
        assert h.loop.time() - asked > GAP.total_seconds()
        await asyncio.sleep(1)
        assert len(h.claude.remarked) == 1
        await asyncio.sleep(4)
        assert since(h) == [slowly, BACK] and len(h.claude.remarked) == 2

    searches(tmp_path, f)


def test_no_more_than_a_few_sentences(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [" ".join(["I'll wait."] * (MOST + 2))]
        tries(legs)
        await asyncio.sleep(15)
        assert since(h) == ["I'll wait."] * MOST

    searches(tmp_path, f)


def test_what_his_voice_cant_say_is_left_out_and_was_never_said(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.refuses("quinoa")
        h.claude.remarks = ["It's like quinoa.", BACK]
        tries(legs, WAITS)
        await asyncio.sleep(12)
        assert since(h) == [] and " crash " not in h.logged
        assert " unsayable " in h.logged
        assert [x.words for x in h.store.by_himself(None)] == [SAYS["off"]]
        tries(legs, MOVES)
        await asyncio.sleep(GAP.total_seconds())
        assert since(h) == [BACK]
        assert "you_said" not in h.claude.asked_by_himself[-1]["wheels"]

    searches(tmp_path, f)


# ---- when somebody is there ----


def test_whoever_speaks_first_hears_it_with_their_answer(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers("I am, but I don't see the way yet.")
        await called_and_sent_on(h, legs)
        await h.hears("are you going")
        tries(legs)
        await h.quiet()
        await asyncio.sleep(GAP.total_seconds() / 2)
        assert h.sent()["wheels"]["how"] == NO_WAY
        assert since(h) == ["I am, but I don't see the way yet."]
        assert h.claude.remarked == []

    searches(tmp_path, f)


def test_with_somebody_who_talks_with_him_he_says_it_in_a_pause(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.answers("Yes.")
        h.claude.remarks = [NOT_SURE]
        await called_and_sent_on(h, legs)
        await h.says("are you going")
        h.senses.talking = True
        tries(legs)
        await asyncio.sleep(10)
        assert h.claude.remarked == []
        h.senses.talking = False
        await asyncio.sleep(10)
        assert since(h) == ["Yes.", NOT_SURE]

    searches(tmp_path, f)


def test_somebody_speaks_while_hes_thinking_of_it(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        h.claude.answers("Two times two is four.")
        await called_and_sent_on(h, legs)
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        await asyncio.sleep(0.5)
        await h.says("what is two times two")
        assert since(h) == ["Two times two is four."]
        assert h.sent()["wheels"]["how"] == NO_WAY  # it goes with that

    searches(tmp_path, f)


@pytest.mark.parametrize("still", [True, False])
def test_stopped_at_once_a_look_has_begun_at_what_they_said(
    tmp_path: Path, still: bool
) -> None:
    """Or nobody would ever know that they may be hurt. `still`: he's thinking of a
    remark, or that's long over."""

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled = ("hurt",)
        h.claude.remarks = [NOT_SURE]
        await called_and_sent_on(h, legs)
        tries(legs)
        await h.until(lambda: h.claude.remarked if still else NOT_SURE in h.heard)
        await asyncio.sleep(0.5 if still else 8)
        await h.senses.hears("i am hurt")
        h.senses.calls()  # before he has had one moment for it
        await asyncio.sleep(3)
        assert [x.look for x in h.store.recent(START)] == [Seen.YES]

    searches(tmp_path, f)


def test_nor_is_it_lost_if_they_had_gone_on(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled = ("hurt",)
        await h.called()
        await h.senses.hears("robin i am")
        await asyncio.sleep(0.05)  # the look at that is on its way
        await h.senses.hears("hurt", again=True)
        h.senses.calls()
        await asyncio.sleep(3)
        [turn] = h.record.turns
        assert turn.heard == "robin i am hurt"
        assert [x.look for x in h.store.recent(START)] == [Seen.YES]

    searches(tmp_path, f)


def test_one_sentence_at_a_time_so_nobody_waits_for_all_of_it(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [f"{NOT_SURE} {BACK} Is anybody there?"]
        h.claude.answers("Hello.")
        await called_and_sent_on(h, legs)
        n = len(h.began)
        tries(legs)
        await h.until(lambda: len(h.began) > n)
        await h.says("hello")
        assert since(h) == [NOT_SURE, "Hello."]
        assert h.sent()["wheels"]["you_said"] == NOT_SURE
        by_himself = [x.words for x in h.store.by_himself(None)] + [
            x.words for x in h.record.unasked
        ]
        assert BACK not in by_himself and NOT_SURE in by_himself

    searches(tmp_path, f)


@pytest.mark.parametrize("what", ["somebody speaks", "a way again"])
def test_between_two_sentences_he_may_have_to_stop(tmp_path: Path, what: str) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [f"{NOT_SURE} {BACK}"]
        n = len(h.began)
        tries(legs)
        await h.until(lambda: len(h.began) > n)
        if what == "somebody speaks":
            h.senses.talking = True
        else:
            legs.goes_on()
        await asyncio.sleep(10)
        assert since(h) == [NOT_SURE]

    searches(tmp_path, f)


@pytest.mark.parametrize("heard", [Heard.PARTLY, Heard.NOT, Heard.UNKNOWN])
def test_if_one_sentence_wasnt_heard_the_next_isnt_said(
    tmp_path: Path, heard: Heard
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [f"{NOT_SURE} {BACK}"]
        say = h.senses.say

        def once(sentence: Signed, answers: int | None = None) -> None:
            h.senses.voiceless = sentence.words == NOT_SURE and heard is Heard.NOT
            say(sentence, answers)

        h.senses.say = once
        n = len(h.began)
        tries(legs)
        if heard is not Heard.NOT:
            await h.until(lambda: len(h.began) > n)
            await asyncio.sleep(0.5)
        if heard is Heard.PARTLY:
            h.senses.hush()
        elif heard is Heard.UNKNOWN:
            h.senses.sleeps()
        await asyncio.sleep(12)
        said = [x.words for x in h.store.by_himself(None)]
        assert said == [SAYS["off"], NOT_SURE]

    searches(tmp_path, f)


def test_he_doesnt_begin_over_somebody_who_has_begun_to_speak(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE, BACK]
        await called_and_sent_on(h, legs)
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        h.senses.talking = True
        await asyncio.sleep(10)
        assert since(h) == []
        h.senses.talking = False
        await asyncio.sleep(GAP.total_seconds())
        assert since(h) == [BACK]  # as it is by now

    searches(tmp_path, f)


def test_somebody_speaks_while_he_says_it(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        h.claude.answers("Hello.")
        await called_and_sent_on(h, legs)
        n = len(h.began)
        tries(legs)
        await h.until(lambda: len(h.began) > n)
        await h.says("hello")
        assert since(h) == [NOT_SURE, "Hello."]
        assert h.sent()["wheels"]["you_said"] == NOT_SURE

    searches(tmp_path, f)


def test_called_by_name_he_only_listens(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        await h.called()  # and his wheels' news comes later
        await asyncio.sleep(5)
        assert since(h) == []

    searches(tmp_path, f)


@pytest.mark.parametrize("saying", [False, True])
def test_stop_ends_it_all(tmp_path: Path, saying: bool) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        await called_and_sent_on(h, legs)
        n = len(h.began)
        tries(legs)
        await h.until(lambda: len(h.began) > n if saying else h.claude.remarked)
        await h.says("stop")
        assert legs.to == "" and since(h) == [SAYS["told"]]
        await asyncio.sleep(120)
        assert since(h) == [SAYS["told"]] and len(h.claude.remarked) == 1

    searches(tmp_path, f)


@pytest.mark.parametrize("words", ["be quiet", "goodbye"])
def test_told_to_be_quiet_he_looks_on_in_silence(tmp_path: Path, words: str) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE, BACK]
        h.claude.answers("All right.")
        await called_and_sent_on(h, legs)
        tries(legs)
        await asyncio.sleep(12)
        await h.says(words)  # between two of them
        tries(legs, MOVES)
        await asyncio.sleep(60)
        assert legs.to == PLANT
        assert (BACK in since(h)) == (words == "goodbye")  # that asks for nothing

    searches(tmp_path, f)


def test_told_to_be_quiet_while_he_thinks_of_one_he_doesnt_say_it(
    tmp_path: Path,
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        h.claude.remarks_take = 5.0
        h.claude.answers("All right.")
        await called_and_sent_on(h, legs)
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        await h.says("be quiet")  # and that's soon over
        await asyncio.sleep(60)
        assert NOT_SURE not in h.heard and legs.to == PLANT

    searches(tmp_path, f)


def test_on_the_next_trip_that_hes_asked_for_its_news_again(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE, BACK]
        h.claude.answers(uses("go", place=PLANT))
        h.claude.answers("Right.")
        tries(legs)
        await asyncio.sleep(12)
        legs.stopped(Why.CALLED)
        await h.called()
        await h.says("robin go to the plant")
        await asyncio.sleep(LOOKS + 3)
        tries(legs)
        await asyncio.sleep(12)
        assert since(h) == [NOT_SURE, "Right.", BACK]
        assert "you_said" not in h.claude.asked_by_himself[1]["wheels"]

    searches(tmp_path, f)


def test_never_while_somebody_may_be_in_trouble(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled = ("hurt",)
        h.claude.answers("Oh dear.")
        h.claude.remarks = [NOT_SURE]
        await called_and_sent_on(h, legs)
        await h.says("i am hurt")
        tries(legs)
        await asyncio.sleep(60)
        assert since(h) == ["Oh dear."] and h.claude.remarked == []

    searches(tmp_path, f)


# ---- when he can't, or shouldn't ----


def test_at_night_he_says_nothing_and_nobody_is_asked(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await asyncio.sleep(60)
        assert h.heard == [] and h.claude.remarked == [] and legs.to == PLANT

    searches(tmp_path, f, start=NIGHT)


def test_at_night_somebody_whos_answered_all_the_same_is_told(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.troubled = ("hurt",)
        h.claude.answers("Oh dear. I'm coming, but I can't see the way yet.")
        await called_and_sent_on(h, legs)
        tries(legs)
        await h.says("i am hurt")
        assert h.sent()["wheels"]["how"] == NO_WAY and h.claude.remarked == []

    searches(tmp_path, f, start=NIGHT)


@pytest.mark.parametrize("slow", [False, True])
def test_with_no_claude_he_goes_on_in_silence(tmp_path: Path, slow: bool) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        if slow:
            h.claude.remarks_take = 60.0
        h.claude.remarks = [NOT_SURE if slow else NOWHERE] * 20
        for n in range(20):
            tries(legs, WAITS, 15 * n)
            await asyncio.sleep(15)
        assert since(h) == [] and legs.to == PLANT
        assert len(h.claude.remarked) == TIMES
        assert h.lights[-1] is Health.DOWN  # for whoever looks after him

    searches(tmp_path, f)


def test_with_the_money_spent_he_goes_on_in_silence(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await asyncio.sleep(60)
        assert since(h) == [] and legs.to == PLANT and h.claude.remarked == []
        assert h.home.lines[Line.CAP] not in h.heard

    searches(tmp_path, f, cap=0.001)


def test_he_leaves_enough_for_whoever_speaks_next(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        h.claude.answers("Hello.")
        tries(legs)
        await asyncio.sleep(12)
        assert since(h) == [] and h.claude.remarked == []
        await called_and_sent_on(h, legs)
        await h.says("hello")
        assert since(h)[-1] == "Hello."

    searches(tmp_path, f, cap=0.6)


def test_with_no_money_left_for_the_check_he_says_nothing(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        room = h.mind._purse  # pyright: ignore[reportPrivateUsage]
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        room.spent = 1e6
        await asyncio.sleep(10)
        assert since(h) == [] and h.claude.checked == []

    searches(tmp_path, f, cap=1e6)


def test_what_it_costs_is_counted(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        day = f"{START:%Y-%m-%d}"
        h.claude.remarks = [NOT_SURE]
        before = h.store.spent(day)
        tries(legs)
        await asyncio.sleep(12)
        [asked] = h.claude.remarked
        costs = cost(asked.model, done(NOT_SURE).usage) + cost(CHECK, CHECKED)
        assert h.store.spent(day) - before == pytest.approx(costs)

    searches(tmp_path, f)


@pytest.mark.parametrize("dropped", ["asking", "checking", "too slow"])
def test_dropped_it_counts_as_what_it_cost_and_not_at_its_worst(
    tmp_path: Path, dropped: str
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        def spent() -> float:
            return h.store.spent(f"{START:%Y-%m-%d}")

        h.claude.remarks = [NOT_SURE]
        slow = dropped == "too slow"
        h.claude.remarks_take = PATIENCE + 2 if slow else 1.5
        await called_and_sent_on(h, legs)
        await asyncio.sleep(5)  # what's warmed by that
        before = spent()
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        checked = len(h.claude.checked)
        assert spent() - before > 0.02  # for as long as nobody knows
        if dropped == "checking":
            await h.until(lambda: len(h.claude.checked) > checked)
        if not slow:
            h.senses.sleeps()
            await h.called()
        else:
            await asyncio.sleep(PATIENCE + 1)
            assert spent() - before > 0.02  # he has given it up, and it's still asked
        await asyncio.sleep(5)
        assert since(h) == [] and 0.0005 < spent() - before < 0.01

    searches(tmp_path, f)


def test_if_he_stops_meanwhile_it_counts_at_its_worst(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        before = h.store.spent(f"{START:%Y-%m-%d}")
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        await h.mind.close()
        await asyncio.sleep(5)
        assert h.store.spent(f"{START:%Y-%m-%d}") - before > 0.02

    searches(tmp_path, f)


def test_while_his_voice_is_unwell_nobody_is_asked(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        h.mind.unwell(Unwell(Part.VOICE, well=False))
        tries(legs)
        await asyncio.sleep(30)
        assert h.claude.remarked == []
        h.mind.unwell(Unwell(Part.VOICE, well=True))
        await asyncio.sleep(10)
        assert since(h) == [NOT_SURE]

    searches(tmp_path, f)


def test_what_nobody_heard_he_hasnt_said(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE, BACK]
        h.senses.voiceless = True  # and nobody has told his mind yet
        tries(legs)
        await asyncio.sleep(12)
        tries(legs, MOVES)
        await asyncio.sleep(GAP.total_seconds())
        assert "you_said" not in h.claude.asked_by_himself[-1]["wheels"]

    searches(tmp_path, f)


@pytest.mark.parametrize("how", ["a way again", "there", "gave up"])
def test_what_isnt_so_any_more_isnt_said(tmp_path: Path, how: str) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        if how == "a way again":
            legs.goes_on()
        elif how == "there":
            h.mind.went(Going(PLANT, True, None))
        else:
            legs.stopped(Why.PAGE)
        await asyncio.sleep(30)
        assert NOT_SURE not in h.heard and len(h.claude.remarked) == 1

    searches(tmp_path, f)


@pytest.mark.parametrize("thinking", [False, True])
def test_once_hes_leaving_there_are_only_his_last_words(
    tmp_path: Path, thinking: bool
) -> None:
    off = list[bool]()

    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        h.claude.remarks_take = 3.0
        # An adult's switch is looked at each 15 s, and by now it's been 18.
        off.append(True)
        await asyncio.sleep(12 - 2 * thinking - 0.5)
        tries(legs)
        await asyncio.sleep(20)
        assert since(h) == [h.home.lines[Line.GOODBYE]]
        assert len(h.claude.remarked) == thinking

    searches(tmp_path, f, leave=lambda: bool(off))


@pytest.mark.parametrize("asleep", [False, True])
def test_after_his_last_words_he_says_nothing_of_it(
    tmp_path: Path, asleep: bool
) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        await (h.mind.time_is_up() if asleep else h.mind.goes())
        tries(legs)
        await asyncio.sleep(30)
        assert since(h) == [h.home.lines[Line.SLEEP if asleep else Line.GOODBYE]]
        assert h.claude.remarked == []

    searches(tmp_path, f)


def test_if_his_body_goes_away_he_doesnt_talk_to_nobody(tmp_path: Path) -> None:
    async def f(h: Alone, legs: PretendLegs) -> None:
        h.claude.remarks = [NOT_SURE]
        await called_and_sent_on(h, legs)
        tries(legs)
        await h.until(lambda: h.claude.remarked)
        h.senses.sleeps(Went.AWAY)
        legs.stopped(Why.CUT_OFF)
        await asyncio.sleep(30)
        assert since(h) == [] and len(h.claude.remarked) == 1

    searches(tmp_path, f)
