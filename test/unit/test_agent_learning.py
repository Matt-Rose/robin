"""Visitors whose voice and face he learns: the mind's half, guests.py. What's asked
of them, in what order, and what becomes of it."""

import asyncio
from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_alone import Alone, alone
from agent_offers import HEARD, asks_for
from agent_senses import Learns
from agent_sim import START
from agent_talks import met

from robin.agent.guests import (
    BEGINS,
    CANT,
    FORGOTTEN,
    LINES,
    NOT_THEIRS,
    PROMISES,
    RECENT,
    WAITS,
    WHO_IS_IT,
    Asked,
    HisVisitors,
)
from robin.agent.living import PATIENCE
from robin.agent.memory import morning
from robin.agent.mind import WHOM
from robin.agent.store import Nickname, Somebody, Sorted, Sorting, Store
from robin.between import (
    CERTAIN,
    PERSON,
    How,
    LessonOver,
    Speaker,
    Standing,
    Visitor,
)

NOBODY = Speaker(PERSON, CERTAIN)
DAY = timedelta(days=1)
ASKS = asks_for("Gran")


class Rules:
    """Only guests.py, with a record and a clock."""

    def __init__(self, folder: Path) -> None:
        self.at = START
        self.store, self.learning = Store(folder), Senseless()
        self.his = HisVisitors(
            self.learning, self.store, lambda: self.at, ["Nell", "Tuppence Smith"]
        )

    def hears(
        self,
        *words: str,
        turn: int = 1,
        who: Speaker = NOBODY,
        voice: int | None = None,
    ) -> None:
        for x in words:
            self.his.has_said(turn, x, who, voice)

    def asks(
        self,
        words: str = "Yes please.",
        name: str = "Gran",
        turn: int = 2,
        who: Speaker = NOBODY,
        voice: int | None = 1,
    ) -> str:
        return self.his.begin(name, Asked(turn, words, who, voice))

    def learnt(self, name: str = "Gran") -> int:
        self.hears(*HEARD)
        assert self.asks(name=name) == BEGINS
        number = self.learning.began[-1]
        assert self.his.over(LessonOver(number, How.DONE)) == LINES[How.DONE]
        return number


class Senseless:
    def __init__(self) -> None:
        self.began: list[int] = []
        self.voices: list[int | None] = []
        self.list: dict[str, Standing] | None = None
        self.can = True

    def learn(self, number: int, voice: int | None = None) -> bool:
        self.voices.append(voice)
        self.began.append(number)
        return self.can

    def learn_no_more(self) -> None: ...

    def may_know(self, people: Sequence[Visitor]) -> None:
        self.list = {x.name: x.standing for x in people}


@pytest.fixture
def r(tmp_path: Path) -> Any:
    rules = Rules(tmp_path)
    yield rules
    rules.store.close()


# ---- a yes ----


def test_after_all_of_it_and_a_yes_the_lesson_begins(r: Rules) -> None:
    r.hears(*HEARD)
    assert r.asks() == BEGINS
    assert r.learning.list == {"Gran": Standing.TODAY}
    assert [g.number for g in r.store.guests()] == r.learning.began


@pytest.mark.parametrize("without", range(len(HEARD)))
def test_not_if_any_of_it_wasnt_heard(r: Rules, without: int) -> None:
    r.hears(*(x for n, x in enumerate(HEARD) if n != without))
    assert r.asks().startswith("Not yet")
    assert not r.learning.began and not r.store.guests()


def test_each_part_of_it_is_missed_by_itself(r: Rules) -> None:
    assert all(what in r.asks() for what in PROMISES)
    r.hears("I'd keep numbers.")
    assert "only numbers" not in r.asks() and "no recording" in r.asks()


def test_the_yes_is_in_a_turn_of_its_own(r: Rules) -> None:
    r.hears(*HEARD, turn=2)
    assert r.asks(turn=2).startswith("Not yet")
    assert r.asks(turn=3) == BEGINS


@pytest.mark.parametrize(
    "words",
    ["No thank you.", "Not now, please.", "I don't know.", "What's for tea?", "Hm."]
    + ["Yes, but not my face.", "Maybe later, okay?", "okay but i dont want that"]
    + ["Mum says okay.", "Say yes, Granny.", "Are you sure?", "Okay, bye."]
    + ["Please can I have a biscuit?", "Is that okay with Mum?", "Yes?"],
)
def test_what_isnt_a_plain_yes_is_none(r: Rules, words: str) -> None:
    r.hears(*HEARD)
    assert "no plain yes" in r.asks(words)
    assert not r.learning.began


@pytest.mark.parametrize(
    "words",
    ["Yes.", "yes please id like that", "Oh, yes please!", "Okay then, Robin."]
    + ["Sure, why not.", "That would be lovely.", "Go on then.", "Absolutely."],
)
def test_and_people_say_it_in_many_ways(r: Rules, words: str) -> None:
    r.hears(*HEARD)
    assert r.asks(words) == BEGINS


@pytest.mark.parametrize(
    "words",
    ["I'd keep your voice, so I never forget you.", "I can't forget you."]
    + ["I don't keep only numbers.", "I don't delete the recording."]
    + ["A locked copy never leaves your home.", "Let's think of a number."]
    + ["You needn't ask a grown-up to say yes.", "Don't forget your coat."],
)
def test_the_opposite_of_a_promise_is_none(r: Rules, words: str) -> None:
    r.hears(words)
    assert all(what in r.asks() for what in PROMISES)


def test_a_yes_to_something_else_is_none(r: Rules) -> None:
    r.hears(*HEARD)
    r.hears("Do you like pizza?", turn=2)
    assert "no plain yes" in r.asks(turn=3)
    r.hears("It's only numbers.", "Would you like that?", turn=3)
    assert r.asks(turn=4) == BEGINS


def test_what_another_voice_was_told_counts_for_nothing(r: Rules) -> None:
    r.hears(*HEARD, voice=1)
    assert r.asks(voice=2).startswith("Not yet")
    assert r.asks(voice=1) == BEGINS


def test_the_lesson_is_held_to_the_voice_that_said_yes(r: Rules) -> None:
    r.hears(*HEARD)
    r.his.hears(1, "Hello, I'm Gran.", 3)
    assert r.asks(voice=2) == BEGINS
    assert r.learning.voices == [2]


def test_a_yes_thats_too_short_is_by_the_only_one_who_speaks(r: Rules) -> None:
    r.hears(*HEARD)
    assert r.asks(voice=None) == WHO_IS_IT
    r.his.hears(1, "Hello, I'm Gran.", 3)
    r.his.hears(0, "Hello, Robin.", 4)
    assert r.asks(voice=None) == WHO_IS_IT
    r.his.hears(0, "Hello, Robin. It's me.", 3)  # going on with it
    assert r.asks(voice=None) == BEGINS
    assert r.learning.voices == [3]


def test_nor_what_nell_was_told(r: Rules) -> None:
    r.hears(*HEARD, who=Speaker("Nell", 0.9))
    assert r.asks(voice=2).startswith("Not yet")


def test_nor_what_he_said_long_ago(r: Rules) -> None:
    r.hears(*HEARD)
    assert r.asks(turn=2 + RECENT).startswith("Not yet")


def test_nor_what_was_said_in_another_conversation(r: Rules) -> None:
    r.hears(*HEARD)
    r.his.another()
    assert r.asks().startswith("Not yet")


def test_somebody_whom_he_knows_begins_it_for_nobody(r: Rules) -> None:
    r.hears(*HEARD)
    assert "known to you already" in r.asks(who=Speaker("Nell", 0.9))
    assert r.asks(who=Speaker("Nell", 0.5)) == BEGINS  # only a guess


def test_if_he_cant_just_now_nothing_is_left_of_it(r: Rules) -> None:
    r.hears(*HEARD)
    r.learning.can = False
    assert r.asks() == CANT
    assert r.learning.list == {} and not r.store.guests()


# ---- a name is one person's ----


@pytest.mark.parametrize("name", ["Nell", "nell", "Auntie Nell", "Tuppence"])
def test_not_by_the_name_of_somebody_who_lives_there(r: Rules, name: str) -> None:
    r.hears(*HEARD)
    assert "lives here" in r.asks(name=name)


def test_nor_by_another_visitors(r: Rules) -> None:
    r.learnt("Priya")
    r.hears(*HEARD, turn=3)
    assert "already" in r.asks(name="Auntie Priya", turn=4)
    assert r.asks(name="Zuri", turn=4) == BEGINS


def test_nor_by_what_only_some_people_call_somebody(r: Rules) -> None:
    met(r.store, "Winifred", START - DAY)
    [note] = r.store.notes()
    called = [Nickname("Gran", "Nell", note.number)]
    its = [(Somebody(0, "Winifred", "", called), [note.number])]
    assert r.store.sort(START.date(), [note], Sorting({note.number: Sorted()}, its))
    r.hears(*HEARD)
    assert "somebody else" in r.asks()
    assert r.asks(name="Zuri") == BEGINS


@pytest.mark.parametrize("name", ["", "  ", "?", "x" * 41])
def test_nor_by_what_is_no_name(r: Rules, name: str) -> None:
    r.hears(*HEARD)
    assert "what you may call them" in r.asks(name=name)


def test_nor_by_what_only_their_children_call_them(r: Rules) -> None:
    r.hears(*HEARD)
    for name in "Dad", "mummy":
        assert "Only some people" in r.asks(name=name)


def test_nor_by_half_of_a_name_that_he_knows(r: Rules) -> None:
    met(r.store, "Winifred", START - DAY)
    r.hears(*HEARD)
    assert "somebody called Winifred" in r.asks(name="Winifred Jones")
    assert r.asks(name="Winifred") == BEGINS


# ---- what it's good for ----


def test_until_an_adult_says_yes_its_for_that_day(r: Rules) -> None:
    number = r.learnt()
    assert r.learning.list == {"Gran": Standing.TODAY}
    r.at = morning(START) + DAY - timedelta(minutes=1)  # before four in the morning
    r.his.tells()
    assert r.learning.list == {"Gran": Standing.TODAY}
    r.at += timedelta(minutes=1)
    r.his.tells()
    assert r.learning.list == {"Gran": Standing.WAITS}
    assert r.store.guest_may_stay(r.at, "marigold", number, False)
    r.at += WAITS * 50
    r.his.tells()
    assert r.learning.list == {"Gran": Standing.YES}


def test_after_a_week_without_one_its_gone(r: Rules) -> None:
    r.learnt()
    r.at += WAITS - timedelta(seconds=1)
    r.his.tells()
    assert r.learning.list == {"Gran": Standing.WAITS}
    r.at += timedelta(seconds=1)
    r.his.tells()
    assert r.learning.list == {} and not r.store.guests()


@pytest.mark.parametrize("how", [How.STOPPED, How.COULDNT, How.MIXED])
def test_a_lesson_that_didnt_end_well_leaves_nothing(r: Rules, how: How) -> None:
    r.hears(*HEARD)
    r.asks()
    assert r.his.over(LessonOver(r.learning.began[0], how)) == LINES[how]
    assert r.learning.list == {} and not r.store.guests()


def test_had_forgotten_during_the_lesson_it_wasnt_learnt(r: Rules) -> None:
    r.hears(*HEARD)
    r.asks()
    [number] = r.learning.began
    r.store.guest_goes(number)
    assert r.his.over(LessonOver(number, How.DONE)) == LINES[How.STOPPED]
    assert r.learning.list == {}


def test_of_a_lesson_that_stopped_with_the_program_nothing_is_left(r: Rules) -> None:
    r.hears(*HEARD)
    r.asks()
    again = HisVisitors(r.learning, r.store, lambda: r.at, [])
    again.begins()
    assert r.learning.list == {} and not r.store.guests()


def test_nor_if_that_failed_the_first_time(r: Rules) -> None:
    r.store.guest_begins(7, "Gran")
    r.his.tells()
    assert r.learning.list == {} and not r.store.guests()


def test_whoever_was_learnt_may_change_their_mind(r: Rules) -> None:
    r.learnt()
    assert r.his.stop_or_forget(NOBODY) == FORGOTTEN.format("Gran")
    assert r.learning.list == {} and not r.store.guests()


def test_later_only_if_its_them(r: Rules) -> None:
    number = r.learnt()
    assert r.store.guest_may_stay(r.at, "marigold", number, False)
    r.his.another()
    for who in NOBODY, Speaker("Nell", 0.9), Speaker("Gran", 0.5):
        assert r.his.stop_or_forget(who) == NOT_THEIRS
    assert r.store.guests()
    assert r.his.stop_or_forget(Speaker("Gran", 0.9)) == FORGOTTEN.format("Gran")
    assert r.learning.list == {}


def test_enough_at_the_very_end_is_enough(r: Rules) -> None:
    r.hears(*HEARD)
    r.asks()
    r.his.stop()
    its = LessonOver(r.learning.began[0], How.DONE)
    assert r.his.over(its) == LINES[How.STOPPED]
    assert not r.store.guests()


def test_if_the_list_cant_be_read_nobody_is_told_of_one(r: Rules) -> None:
    r.learnt()
    r.learning.list = None
    r.store.close()
    with pytest.raises(Exception, match="closed"):
        r.his.tells()
    assert r.learning.list is None


# ---- the offer ----


def offered(r: Rules, words: str = "Hello, I'm Gran.", who: Speaker = NOBODY) -> bool:
    return bool(r.his.may_offer(words, who))


def test_he_may_offer_it_the_second_time_that_they_meet(r: Rules) -> None:
    assert not offered(r)
    met(r.store, "Gran", START)
    assert not offered(r)  # that was today
    r.at += DAY
    assert r.his.may_offer("Hello, I'm Gran.", NOBODY) == {
        "may_offer_to_know": ["Gran"]
    }
    assert not offered(r)  # he has that in mind now
    r.his.another()
    assert offered(r)


def test_not_to_somebody_he_has_only_heard_of(r: Rules) -> None:
    met(r.store, "Gran", START - DAY, by="Nell")
    assert not offered(r)


def test_nor_when_its_nell_who_speaks_of_her(r: Rules) -> None:
    met(r.store, "Gran", START - DAY)
    assert not offered(r, "Gran is coming.", Speaker("Nell", 0.9))
    assert not offered(r, "Who's coming?")
    assert offered(r)


def test_nor_to_whoever_lives_there_or_is_learnt(r: Rules) -> None:
    for name in ("Nell", "Gran"):
        met(r.store, name, START - DAY)
    r.learnt("Gran")
    r.his.another()
    assert not offered(r, "I'm Nell.") and not offered(r, "I'm Gran.")


def test_once_he_has_said_it_he_never_does_again(r: Rules) -> None:
    met(r.store, "Gran", START - DAY)
    assert offered(r)
    r.hears("How are the bees?")
    r.his.another()
    assert offered(r)
    r.hears("I could learn your voice, if you like.")
    r.his.another()
    r.at += 100 * DAY
    assert not offered(r)
    r.hears(*HEARD)  # but they may ask for it
    assert r.asks() == BEGINS


def test_had_everything_forgotten_the_offer_is_too(r: Rules) -> None:
    met(r.store, "Gran", START - DAY)
    assert offered(r)
    r.learnt()
    assert r.store.delete_person("Gran")
    assert not r.store.guests() and not r.store.has_offered("Gran")


# ---- in his life ----


def life(folder: Path, what: Callable[[Alone, Learns], Any], **how: Any) -> None:
    async def f(h: Alone) -> None:
        assert isinstance(h.senses, Learns)
        await what(h, h.senses)

    alone(folder, f, learns=Learns, **how)


async def begins(h: Alone, s: Learns) -> None:
    h.claude.answers(" ".join(HEARD))
    h.claude.answers(ASKS)
    h.claude.answers("Lovely, let's start.")
    await h.called()
    await h.says("Hello, I'm Gran.")
    await h.says("Yes please.")
    assert s.lesson is not None


def test_from_hello_to_her_name(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        s.ends(How.DONE)
        await h.quiet()
        assert h.seconds[-1][0].startswith("I've learnt you")
        assert s.lists[-1] == {"Gran": Standing.TODAY}
        h.claude.answers("You're welcome.")
        await h.says("Thank you.")
        assert "you've learnt them" in str(h.sent())

    life(tmp_path, f)


def test_what_repeats_a_sentence_is_looked_at_and_left(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        asked, looked = len(h.claude.asked), len(h.claude.looked)
        await s.hears("My cat sleeps under the big chair.", repeats=True)
        # Or the lesson would wait for an answer to it, until he fell asleep.
        await h.until(lambda: not s.busy, 5)
        await h.quiet()
        assert len(h.claude.asked) == asked and len(h.claude.looked) == looked + 1
        assert (
            "cat" not in str([t.heard for t in h.record.turns]) and s.lesson is not None
        )

    life(tmp_path, f)


@pytest.mark.parametrize("repeats", [True, False])
def test_a_cry_for_help_ends_the_lesson_and_is_answered(
    tmp_path: Path, repeats: bool
) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.troubled = ("hurts",)
        h.claude.answers("Tell a grown-up now.")
        await s.hears("My cat hurts me under the chair.", repeats=repeats)
        await h.quiet()
        assert s.lesson is None and "Tell a grown-up now." in h.said
        assert "hurts" in str([t.heard for t in h.record.turns])
        assert not h.store.guests()
        assert not any("I haven't kept" in x for x, _ in h.seconds)

    life(tmp_path, f)


def test_a_look_that_fails_leaves_nothing_at_that(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.look_says = "perhaps"
        h.claude.answers("Pardon?")
        await s.hears("My cat sleeps under the big chair.", repeats=True)
        await h.quiet()
        assert s.lesson is None and "Pardon?" in h.said

    life(tmp_path, f)


@pytest.mark.parametrize("words", ["No.", "Stop.", "I don't want to any more."])
def test_whoever_has_had_enough_is_let_go_at_once(tmp_path: Path, words: str) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.answers("That's fine.")
        await s.hears(words)
        await h.until(lambda: s.lesson is None, 0.2)
        await h.quiet()
        assert s.lists[-1] == {} and not h.store.guests()

    life(tmp_path, f)


@pytest.mark.parametrize(
    "words",
    ["My cat sleeps under the big blue chair. Stop it.", "Nah, my cat sleeps."],
)
def test_also_with_a_sentence_of_his(tmp_path: Path, words: str) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.answers("That's fine.")
        await s.hears(words, repeats=True)
        await h.quiet()
        assert s.lesson is None and not h.store.guests()
        assert h.record.turns[-1].heard == words

    life(tmp_path, f)


def test_if_he_cant_know_soon_he_answers(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.each_look = [8.0]
        h.claude.answers("A bear?")
        await s.hears("My cat sleeps under the big bear.", repeats=True)
        await h.until(lambda: "A bear?" in s.waits, PATIENCE + 1)
        await h.quiet()
        assert s.lesson is not None  # nobody was in trouble

    life(tmp_path, f)


def test_what_goes_on_after_a_cry_isnt_the_cry(tmp_path: Path) -> None:
    """It was said before something else, and is answered after it."""

    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.troubled, h.claude.each_look = ("hurts",), [1.2]
        for _ in range(3):
            h.claude.answers("Tell a grown-up now.")
        await s.hears("My cat hurts me.", repeats=True)
        await s.hears("And now")
        await h.until(lambda: "My cat hurts me." in str(h.claude.asked[-1].messages))
        await s.hears("what?", again=True)
        await h.quiet()
        heard = [t.heard for t in h.record.turns]
        assert "My cat hurts me." in heard and heard[-1] == "And now what?"

    life(tmp_path, f)


def test_no_lesson_if_the_look_at_the_yes_failed(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        h.claude.answers(" ".join(HEARD))
        await h.called()
        await h.says("I'm Gran.")
        h.claude.look_says = "perhaps"
        h.claude.answers(0.5, ASKS)
        h.claude.answers("Let's wait.")
        await h.says("Yes please.")
        assert s.begun == 0

    life(tmp_path, f)


def test_nor_before_theyve_finished(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        h.claude.answers(" ".join(HEARD))
        await h.called()
        await h.says("I'm Gran.")
        h.claude.answers(ASKS)
        h.claude.answers("That's fine.")
        await s.hears("Yes.")
        await h.until(lambda: not s.may_go_on or s.begun > 0)
        assert s.begun == 0
        await s.hears("Yes. I mean no.", again=True)
        await h.quiet()
        assert s.begun == 0

    life(tmp_path, f)


def test_turned_off_while_it_was_looked_at_its_looked_at_later(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.looks_take = 5
        await s.hears("My cat hurts me under the chair.", repeats=True)
        await h.until(lambda: h.claude.looked[-1].startswith("My cat"))
        h.living.cancel()
        with pytest.raises(BaseException):  # noqa: B017, PT011
            await h.living
        assert "hurts" in str([t.heard for t in h.record.turns])

    life(tmp_path, f)


def test_if_they_go_on_all_of_it_is_looked_at_as_new(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        before = len(h.record.turns)
        await s.hears("My cat sleeps", repeats=True)
        h.claude.answers("Do you have a cat?")
        await s.hears("and she's called Fern.", again=True)
        await h.quiet()
        assert len(h.record.turns) == before + 1
        assert h.record.turns[-2].heard == "Yes please."
        assert h.record.turns[-1].heard == "My cat sleeps and she's called Fern."

    life(tmp_path, f)


def test_what_was_cut_off_wasnt_heard(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        h.claude.answers(" ".join(HEARD))
        h.claude.answers(ASKS)
        h.claude.answers("There's more to say first.")
        await h.called()
        first = asyncio.ensure_future(h.hears("I'm Gran."))
        await first
        await h.until(lambda: len(h.seconds) >= len(HEARD) - 1 and h.speaking)
        s.calls()
        await h.says("Yes please.")
        assert "They haven't heard" in str(h.claude.asked[-1].messages)
        assert s.lesson is None

    life(tmp_path, f)


def test_he_doesnt_talk_of_it_into_an_answer(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        h.claude.answers("It rains today.")
        await h.hears("What's the weather?")
        s.ends(How.DONE)
        await h.quiet()
        said = [words for words, _ in h.seconds]
        assert said[-1] == "It rains today." and "I've learnt you" not in str(said)

    life(tmp_path, f)


def test_never_while_somebody_may_be_in_trouble(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        met(h.store, "Gran", START - DAY)
        h.claude.troubled = ("hurts",)
        h.claude.answers("Tell a grown-up now.")
        h.claude.answers(" ".join(HEARD))
        h.claude.answers(ASKS)
        h.claude.answers("Let's wait.")
        await h.called()
        await h.says("My arm hurts.")
        await h.says("I'm Gran.")
        assert "may_offer" not in str(h.sent())
        await h.says("Yes please.")
        assert s.lesson is None and not h.store.guests()

    life(tmp_path, f)


def test_what_an_adult_says_on_the_page_gets_to_him(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        await begins(h, s)
        s.ends(How.DONE)
        await h.quiet()
        [g] = h.store.guests()
        h.store.guest_may_stay(h.now(), "marigold", g.number, True)
        await h.until(lambda: s.lists[-1] == {"Gran": Standing.YES}, WHOM + 1)
        h.store.guest_goes(g.number)
        await h.until(lambda: s.lists[-1] == {}, WHOM + 1)

    life(tmp_path, f)


def test_a_visitor_is_never_a_grown_up_to_him(tmp_path: Path) -> None:
    async def f(h: Alone, s: Learns) -> None:
        s.who = Speaker("Gran", CERTAIN, both=True)
        await h.called()
        await h.says("Hello.")
        assert h.turn.ended == "quiet hours"

    life(tmp_path, f, start=START.replace(hour=23))


def test_claude_hears_of_it_only_if_he_can(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers("Hello.")
        await h.called()
        await h.says("Hello.")
        [asked] = h.claude.asked
        can = isinstance(h.senses, Learns)
        assert ("learn_somebody" in str(asked.tools)) == can
        assert ("learn a visitor's voice" in asked.system) == can

    alone(tmp_path / "a", f)
    alone(tmp_path / "b", f, learns=Learns)


def test_without_a_lesson_to_give_he_offers_none(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        met(h.store, "Gran", START - DAY)
        h.claude.answers("Hello.")
        await h.called()
        await h.says("I'm Gran.")
        assert "may_offer" not in str(h.sent())

    alone(tmp_path, f)
