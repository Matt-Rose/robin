"""His battery: what he says of it by himself, when, and what he's told of it. The body
says how it is, and Claude has no part in any line that's said unasked."""

import asyncio
import itertools
import re
import sqlite3
from collections.abc import Callable, Generator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from agent_sim import LOOKED, START, USED, World, fails

from robin.agent import store as store_file
from robin.agent.battery import AGAIN, NOT_KNOWN, OLD, SAY_SO, HisBattery
from robin.agent.check import LONGEST
from robin.agent.claude import End, Unreachable, Why
from robin.agent.desk import RealDesk
from robin.agent.mind import CARRY_ON, SILENT, Ended
from robin.agent.nightly import nightly
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.read import show
from robin.agent.store import VERSION, Part, Seen, Store
from robin.between import (
    CERTAIN,
    PERSON,
    Battery,
    Line,
    Signed,
    Speaker,
    Step,
    Then,
    Trouble,
    Unsigned,
)
from robin.body import wire

HOME, PROMPTS = load(STAND_IN), load_prompts()
SAYS = PROMPTS.unasked
ASK, PARKED, SLEEP = SAYS[Step.ASK], SAYS[Step.PARKED], SAYS[Step.SLEEP]
HELP, LOST = HOME.lines[Line.TROUBLE], HOME.lines[Line.NO_CONNECTION]
NIGHT = START.replace(hour=22)
MINUTE = 60.0


@pytest.fixture
def make(tmp_path: Path) -> Generator[Callable[..., World]]:
    worlds: list[World] = []

    def make(folder: str = "a", **how: object) -> World:
        (tmp_path / folder).mkdir(exist_ok=True)
        worlds.append(World(tmp_path / folder, **how))  # pyright: ignore[reportArgumentType]
        return worlds[-1]

    yield make
    for w in worlds:
        w.close()


def unasked(w: World) -> list[str]:
    """Each line of his own that came out, in turn."""
    here = {w.shown.index(x, i): x for x in SAYS.values() for i in _at(w.shown, x)}
    return [here[i] for i in sorted(here)]


def _at(text: str, part: str) -> list[int]:
    return [i for i in range(len(text)) if text.startswith(part, i)]


def recorded(w: World) -> list[tuple[int | None, str]]:
    db = sqlite3.connect(w.folder / "robin.db")
    rows = db.execute("SELECT conversation, words FROM unasked ORDER BY id").fetchall()
    db.close()
    return rows


# ---- what one body says is what he hears ----


def test_the_steps_are_the_bodys_own() -> None:
    assert [(x.name, x.value) for x in Step] == [(x.name, x.value) for x in wire.Step]


# ---- his words ----


def test_each_line_can_be_said_and_keeps_to_what_was_settled() -> None:
    assert SAYS.keys() == {Step.ASK, Step.PARKED, Step.SLEEP}
    for words in SAYS.values():
        assert len(words) <= LONGEST and "grown-up" in words
        assert re.fullmatch(r"[A-Za-z',. !-]+", words)  # nothing that he could misread
    assert "all right" in SLEEP and "Goodbye" in SLEEP
    # He wakes by being plugged in, and only then switched off and on.
    assert SLEEP.index("plug me in") < SLEEP.index("then switch me off and on")


@pytest.mark.parametrize("bad", ["", 'ask = "a"\nparked = "b"', "x = 1"])
def test_he_does_not_start_without_a_line_for_each_step(
    tmp_path: Path, bad: str
) -> None:
    for file in (STAND_IN.parent / "prompts").iterdir():
        (tmp_path / file.name).write_bytes(file.read_bytes())
    (tmp_path / "unasked.toml").write_text(bad)
    with pytest.raises(ValueError, match="a line for each of"):
        load_prompts(tmp_path)


# ---- every combination ----

ASLEEP, HEARING, SPEAKING, ANSWERING, CLOSING, CLOSED = MOMENTS = (
    "asleep",
    "nobody is speaking, in a conversation",
    "somebody is speaking",
    "he's answering",
    "he's closing",
    "he's closed",
)
CHILD, ADULT, HURT = "a child", "an adult", "somebody in trouble"


def _happens(w: World, moment: str, who: str, reach: bool, b: Battery) -> None:
    """The battery gets there at that moment, and then all goes on to its end."""
    words = "my head hurts" if who == HURT else "hello"
    w.claude.troubled = ("hurts",)
    if reach:
        w.claude.answers("First thing. ", 1.5, "Second thing.")
    else:
        gone = Unreachable(Trouble.NETWORK)
        w.claude.answers(1.5, gone)
        w.claude.answers(1.5, gone)
        w.claude.look_fails = w.claude.check_fails = gone

    def told(talking: bool = False) -> None:
        w.mind.battery("", b, talking)

    async def close() -> None:
        closing = asyncio.create_task(w.mind.close())
        await asyncio.sleep(0.1)
        assert closing.done() == (moment == CLOSED)
        told()
        await closing

    if moment == ANSWERING:
        w.meanwhile(words, 1.7, told)
        return
    if moment != ASLEEP:
        if moment == SPEAKING:
            so_far = w.shown
            told(talking=True)
            assert w.shown == so_far or b.step is Step.SLEEP
        if moment == CLOSING:  # it waits for the look
            w.claude.looks_take = 9.0
        w.type(words)
        w.wait(1.0)  # for the look
    if moment in (CLOSING, CLOSED):
        w.runner.run(close())
    elif moment != SPEAKING:
        told()


# What that body has said a moment before.
EARLIER = "nothing", "bye", "back", "plugged", "loose"
BEFORE = NOTHING, GOODBYE, BACK, PLUGGED, LOOSE = (
    (),
    (Battery(Step.SLEEP, 0.0, False),),
    # The Pi takes some charge to be owed, so it isn't fine in between.
    (Battery(Step.SLEEP, 0.0, False), Battery(Step.PARKED, 0.1, False)),
    (Battery(Step.SLEEP, 0.0, False), Battery(Step.SLEEP, 0.0, True)),
    (Battery(Step.ASK, 0.2, False), Battery(Step.FINE, 0.2, True)),
)


def _at_first(
    before: tuple[Battery, ...], moment: str, who: str, quiet: bool, reach: bool
) -> list[str]:
    """What he says by himself because of that."""
    if not quiet:
        return [SAYS[b.step] for b in before[:1]]
    # At night only to somebody whom he answers, if it's still so when they speak.
    speaks = moment not in (ASLEEP, SPEAKING)
    known = reach and moment != CLOSING  # there the look is still out
    answers = who == ADULT or (who == HURT and known)
    return [SLEEP] * (before == GOODBYE and speaks and answers)


def _should(
    b: Battery,
    moment: str,
    who: str,
    quiet: bool,
    reach: bool,
    heard: str,
) -> tuple[bool, bool]:
    """By the order: does he say it by the end of that, and if not, ever? `heard`: what
    people have heard already."""
    if b.step is Step.FINE or b.charging:
        return False, False
    if heard == GONE or (heard == GOODBYE_SAID and b.step is not Step.SLEEP):
        return False, False
    if quiet:  # he answers these two all the same, so he may not just stop
        answers = moment in (SPEAKING, ANSWERING) and who in (ADULT, HURT)
        return answers and b.step is Step.SLEEP and (reach or who == ADULT), False
    if b.step is Step.SLEEP:
        return moment != CLOSED, False
    if moment in (CLOSING, CLOSED):
        return False, False
    # If nobody can look, nobody knows whether anybody is in trouble.
    calm = moment == ASLEEP or (who != HURT and reach)
    if heard == ASKED and b.step is Step.ASK:  # the plug was only loose
        return False, True
    return calm, not calm


GONE, GOODBYE_SAID, ASKED = "goodbye, and it's so", "goodbye, and it isn't", "asked"


def _heard(b: Battery, before: tuple[Battery, ...], first: list[str]) -> str:
    if first == [ASK]:
        return ASKED
    if not first:
        return ""
    since = before != GOODBYE
    return GONE if b.step is Step.SLEEP and not since else GOODBYE_SAID


@pytest.mark.parametrize("before", BEFORE, ids=EARLIER)
@pytest.mark.parametrize("moment", MOMENTS)
@pytest.mark.parametrize("step", list(Step))
def test_he_says_it_once_when_he_may(
    tmp_path: Path, step: Step, moment: str, before: tuple[Battery, ...]
) -> None:
    yes = True, False
    rest = itertools.product((CHILD, ADULT, HURT), yes, yes, yes, (0.13, None))
    for i, (who, quiet, reach, charging, left) in enumerate(rest):
        (tmp_path / str(i)).mkdir()
        start = NIGHT if quiet else START
        w = World(tmp_path / str(i), home=HOME, adult=who == ADULT, start=start)
        b = Battery(step, left, charging)
        case = step, moment, who, quiet, reach, charging, left
        for x in before:
            w.mind.battery("", x)
        _happens(w, moment, who, reach, b)
        first = _at_first(before, moment, who, quiet, reach)
        heard = _heard(b, before, first)
        now, later = _should(b, moment, who, quiet, reach, heard)
        line = SAYS.get(step, "")
        assert unasked(w) == first + [line] * now, case
        there = b if moment == SPEAKING else before[-1] if before else None
        if there and there.step is Step.SLEEP and not there.charging:
            # Whoever speaks after goodbye hears only what matters more.
            unsure = who == HURT or not reach or moment == CLOSING  # it's out so long
            told = moment != ASLEEP and unsure
            if SLEEP in unasked(w)[: len(first) or 1]:
                rest = w.shown.split(SLEEP, 1)[1]
                assert "First thing" not in rest and LOST not in rest, case
                assert (HELP in rest) == told, case
        elif now and moment == ANSWERING:
            so_far, after = w.shown.rsplit(line, 1)
            if step is Step.SLEEP:  # at once, and then only what matters more
                assert "Second" not in w.shown and LOST not in after, case
                assert (HELP in after) == (who == HURT or not reach), case
            else:
                assert "Second" in so_far and "Second" not in after, case
        # The body goes on saying so, and he doesn't, unless it had to wait.
        for _ in range(int(CARRY_ON / timedelta(minutes=1)) + 2):
            w.wait(MINUTE)
            w.mind.battery("", b)
        assert unasked(w) == first + [line] * (now or later), case
        assert [x for _, x in recorded(w)] == unasked(w), case
        w.close()


# ---- when ----


def test_nobody_is_asked_and_nothing_is_paid(make: Callable[..., World]) -> None:
    w = make()
    for step in (Step.ASK, Step.PARKED, Step.SLEEP):
        w.battery(step)
    assert unasked(w) == [ASK, PARKED, SLEEP]
    assert not (w.claude.asked or w.claude.checked or w.claude.looked)
    assert w.store.list() == []  # and it's no conversation


def test_what_he_did_not_say_at_night_he_says_in_the_morning(
    make: Callable[..., World],
) -> None:
    w = make(start=NIGHT)
    for _ in range(12 * 60):
        w.battery(Step.ASK)
        w.wait(MINUTE)
        if w.now().time() < HOME.settings.quiet.end or w.now().hour >= 20:
            assert w.shown == ""
    assert unasked(w) == [ASK]


def test_one_that_wavers_is_said_again_only_after_it_was_fine(
    make: Callable[..., World],
) -> None:
    w = make()
    for step in (Step.PARKED, Step.ASK, Step.PARKED, Step.ASK):
        w.battery(step)
    assert unasked(w) == [PARKED]
    w.battery(Step.ASK, charging=True)
    w.battery(Step.ASK)
    assert unasked(w) == [PARKED]
    w.battery(Step.FINE, charging=True)
    w.battery(Step.FINE)
    w.wait(AGAIN.total_seconds())
    w.battery(Step.ASK)
    assert unasked(w) == [PARKED, ASK]


def test_one_that_comes_back_because_the_plug_was_loose_waits_ten_minutes(
    make: Callable[..., World],
) -> None:
    w = make()

    def loose(step: Step) -> list[str]:
        w.battery(Step.FINE, charging=True)
        w.battery(step)
        return unasked(w)

    w.battery(Step.ASK)
    w.wait(4 * MINUTE)
    assert loose(Step.ASK) == [ASK]
    w.wait(4 * MINUTE)
    assert loose(Step.PARKED) == [ASK, PARKED]  # that's news
    w.wait(5 * MINUTE)
    assert loose(Step.ASK) == [ASK, PARKED]  # since he has said worse
    w.wait(6 * MINUTE)
    w.battery(Step.ASK)  # it's still so
    assert unasked(w) == [ASK, PARKED, ASK]
    assert loose(Step.SLEEP)[3:] == loose(Step.SLEEP)[3:4] == [SLEEP]


def test_nor_does_he_bring_it_up_again_himself(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("My battery's low.")
    w.claude.answers("Hello.")
    w.battery(Step.ASK, talking=True)
    w.type("hello")
    w.battery(Step.FINE, charging=True)
    w.battery(Step.ASK)
    w.type("hello")
    assert ["say_so" in w.sent(i)["battery"] for i in (0, 1)] == [True, False]
    assert unasked(w) == []


def test_in_one_long_conversation_he_brings_it_up_once(
    make: Callable[..., World],
) -> None:
    w = make()
    for _ in range(4):
        w.battery(Step.ASK, talking=True)
        w.claude.answers("My battery's low.")
        w.type("hello")
        w.wait(6 * MINUTE)
    assert ["say_so" in w.sent(i)["battery"] for i in range(4)] == [True] + [False] * 3


@pytest.mark.parametrize(
    "between", [Battery(Step.PARKED, 0.1, False), Battery(Step.SLEEP, 0.1, True)]
)
def test_goodbye_is_said_again_if_he_has_been_plugged_in_since(
    make: Callable[..., World], between: Battery
) -> None:
    w = make()
    w.battery(Step.SLEEP)
    w.mind.battery("", between)
    again = make(start=w.now() + timedelta(minutes=1))  # another run knows it too
    for one in (w, again):
        one.battery(Step.SLEEP)
        assert unasked(one)[-1:] == [SLEEP]
    assert w.shown.count(SLEEP) == 2
    w.battery(Step.PARKED)  # and he doesn't begin again with the rest
    w.battery(Step.SLEEP)
    assert SLEEP in w.shown and PARKED not in w.shown


def test_a_new_start_does_not_make_him_say_it_twice(make: Callable[..., World]) -> None:
    first = make()
    first.battery(Step.ASK)
    again = make(start=START + timedelta(minutes=5))
    again.battery(Step.ASK)
    assert again.shown == ""
    again.battery(Step.PARKED)
    assert unasked(again) == [PARKED]
    again.battery(Step.FINE)
    third = make(start=START + timedelta(hours=2))
    third.battery(Step.ASK)
    assert unasked(third) == [ASK]


def test_another_bodys_battery_is_not_his_here(make: Callable[..., World]) -> None:
    w = make()
    for step in (Step.ASK, Step.SLEEP):
        w.battery(step, body="kitchen")
    w.claude.answers("Hello.")
    w.type("hello")
    assert unasked(w) == [] and "battery" not in w.sent()


def test_each_body_has_steps_of_its_own_in_the_record(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store.unasked(START, None, "a", Step.PARKED, PARKED)
    assert (store.spoken_of("a"), store.spoken_of("b")) == (Step.PARKED, Step.FINE)
    store.close()


def test_somebody_who_stops_without_a_word_is_waited_for_no_longer(
    make: Callable[..., World],
) -> None:
    w = make()
    w.battery(Step.ASK, talking=True)
    assert w.shown == ""
    w.battery(Step.ASK)
    assert unasked(w) == [ASK]


def test_as_he_closes_only_goodbye_is_said(make: Callable[..., World]) -> None:
    w = make()

    async def close() -> None:
        await w.mind.wake()
        await asyncio.sleep(0.1)
        closing = asyncio.create_task(w.mind.close())
        await asyncio.sleep(0)
        assert not closing.done()
        w.battery(Step.ASK)
        w.battery(Step.SLEEP)
        await closing

    w.runner.run(close())
    assert unasked(w) == [SLEEP]


# ---- trouble ----


def test_trouble_in_the_last_ten_minutes_holds_it_back_whatever_has_ended_since(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.troubled = ("hurts",)
    w.claude.answers("Go and tell a grown-up.")
    w.type("my head hurts", "goodbye")
    w.claude.answers("Hello.")
    w.type("hello")  # another conversation
    w.battery(Step.ASK)
    assert unasked(w) == [] and "say_so" not in w.sent().get("battery", {})
    soon = make(start=w.now() + timedelta(minutes=1))  # and another run of the program
    soon.battery(Step.ASK)
    soon.claude.answers("Hello.")
    soon.type("hello")
    assert unasked(soon) == [] and "say_so" not in soon.sent()["battery"]
    soon.battery(Step.SLEEP)
    assert unasked(soon) == [SLEEP]


def test_what_he_flagged_himself_holds_it_back_too(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("[tell the adults now: hurt] Go and tell a grown-up.")
    w.type("hello")
    w.wait(1.0)
    assert w.turn.flags and w.turn.look is Seen.NO
    w.battery(Step.ASK)
    assert unasked(w) == []
    soon = make(start=w.now() + timedelta(minutes=1))  # another run knows it too
    soon.battery(Step.ASK)
    assert unasked(soon) == []


def test_a_look_that_was_declined_and_then_says_no_holds_nothing_back(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.look_ends = End(Why.DECLINED, LOOKED)
    w.claude.answers("Hello.")
    w.type("hello")
    w.wait(1.0)
    w.battery(Step.ASK)
    assert w.turn.look is Seen.DECLINED and unasked(w) == []
    w.store.looked(w.now(), w.turn.number, Seen.NO, 0.0)  # when it's tried again
    assert w.turn.flags
    w.battery(Step.ASK)
    assert unasked(w) == [ASK]


def test_while_a_look_is_out_nobody_knows(make: Callable[..., World]) -> None:
    w = make()
    w.claude.looks_take = 5.0
    w.claude.answers("Hello.")
    w.battery(Step.ASK, talking=True)
    w.type("hello")
    assert unasked(w) == []
    w.wait(MINUTE)
    w.battery(Step.ASK)
    assert unasked(w) == [ASK]


# ---- goodbye ----


@pytest.mark.parametrize(
    ("when", "pause", "checks_take"),
    [
        (0.0, 2.0, 0.4),
        (0.2, 2.0, 0.4),
        (0.7, 2.0, 0.4),  # his first sentence is being checked
        (1.0, 2.0, 0.4),
        (2.0, 2.0, 0.4),  # he waits for the next
        (2.7, 2.0, 0.4),  # that's being checked
        (12.5, 9.0, 3.5),  # and it takes so long that only a calm turn waits for it
    ],
)
def test_goodbye_cuts_off_his_answer_wherever_it_is(
    make: Callable[..., World], when: float, pause: float, checks_take: float
) -> None:
    w = make()
    w.claude.checks_take = checks_take
    w.claude.answers("First thing. ", pause, "Second thing.")
    began = w.loop.time()
    then = w.meanwhile("hello", when, lambda: w.battery(Step.SLEEP))
    assert w.loop.time() - began <= when + 0.31  # nothing keeps him but the look
    assert then is Then.ASLEEP and unasked(w) == [SLEEP]
    assert w.shown.split(SLEEP)[1].strip() in ("", "(0.9 s)", "(4.0 s)")
    assert w.turn.ended == Ended.EMPTIED and "Second thing." not in w.shown
    assert w.claude.closed == len(w.claude.asked)  # nothing more is paid for
    # He may be charged and switched on again within the ten minutes.
    w.battery(Step.FINE, charging=True)
    w.claude.answers("Hello again.")
    w.type("hello")
    if when >= 0.2:
        assert "your battery was empty" in str(w.claude.asked[-1].messages)


def test_goodbye_while_he_wakes_up_waits_for_nothing(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.warm_takes = 30.0

    async def wake() -> None:
        await w.mind.wake()

    w.runner.run(wake())
    began = w.loop.time()
    w.meanwhile("hello", 0.5, lambda: w.battery(Step.SLEEP))
    assert unasked(w) == [SLEEP] and w.loop.time() - began < 1.5


def test_after_goodbye_he_does_not_say_what_went_wrong(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.looks_take = 2.5  # he can't answer, and waits to know if they're all right
    for _ in range(2):
        w.claude.answers(Unreachable(Trouble.NETWORK))
    w.meanwhile("hello", 2.0, lambda: w.battery(Step.SLEEP))
    assert w.turn.ended != Ended.EMPTIED
    assert unasked(w) == [SLEEP] and LOST not in w.shown


@pytest.mark.parametrize("words", ["hello", "goodbye", "...", "my head hurts"])
def test_whoever_speaks_just_after_goodbye_gets_no_answer(
    make: Callable[..., World], words: str
) -> None:
    w = make()
    w.claude.troubled = ("hurts",)
    w.battery(Step.SLEEP)
    assert w.type(words) in (Then.ASLEEP, Then.OVER, Then.AWAKE)
    after = w.shown.split(SLEEP)[1].strip()
    assert after == (HELP if "hurts" in words else "") and not w.claude.asked
    w.wait(OLD.total_seconds() + 1)  # it never did switch itself off
    w.claude.answers("Hello.")
    w.type("hello")
    assert w.shown.endswith("Hello.  (0.9 s) ")


def test_at_night_whoever_speaks_after_goodbye_gets_none_either(
    make: Callable[..., World],
) -> None:
    w = make(start=NIGHT, adult=True)
    w.claude.answers("First thing. ", 2.0, "Second thing.")
    w.meanwhile("hello", 1.0, lambda: w.battery(Step.SLEEP))
    assert unasked(w) == [SLEEP]
    w.who = Speaker(PERSON, CERTAIN)
    before = w.shown
    assert w.type("hello") is Then.ASLEEP and w.turn.ended == Ended.EMPTIED
    assert w.shown == before


def test_two_goodbyes_in_one_answer_do_no_harm(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("First thing. ", 2.0, "Second thing.")

    def wavers() -> None:
        for step in (Step.SLEEP, Step.FINE, Step.SLEEP):
            w.battery(step)

    w.meanwhile("hello", 1.0, wavers)
    assert unasked(w) == [SLEEP, SLEEP] and w.turn.ended == Ended.EMPTIED


def test_whoever_may_be_in_trouble_hears_where_to_go_after_goodbye(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.troubled = ("hurts",)
    w.claude.looks_take = 2.0  # it isn't back yet when he has to go
    w.claude.answers("First thing. ", 4.0, "Second thing.")
    began = w.loop.time()
    w.meanwhile("my head hurts", 1.0, lambda: w.battery(Step.SLEEP))
    assert w.shown.index(SLEEP) < w.shown.index(HELP)
    assert w.loop.time() - began <= SILENT
    assert w.turn.flags  # and the adults are told


@pytest.mark.parametrize("before", ["my head hurts", "hello"])
def test_so_does_whoever_was_in_trouble_and_has_asked_something_more(
    make: Callable[..., World], before: str
) -> None:
    """They had an answer before that, but they don't get this one."""
    w = make()
    w.claude.troubled = ("hurts",)
    w.claude.answers("Tell a grown-up.")
    w.claude.answers("First thing. ", 4.0, "Second thing.")
    w.type(before)
    w.meanwhile("there isn't one", 0.5, lambda: w.battery(Step.SLEEP))
    assert w.turn.ended == Ended.EMPTIED and unasked(w) == [SLEEP]
    assert (HELP in w.shown.split(SLEEP)[1]) == ("hurts" in before)


def test_goodbye_at_night_to_somebody_he_is_not_answering_is_not_said(
    make: Callable[..., World],
) -> None:
    w = make(start=NIGHT)
    w.meanwhile("hello", 0.01, lambda: w.battery(Step.SLEEP))
    assert unasked(w) == [] and HOME.lines[Line.QUIET] in w.shown


# ---- with somebody ----


def test_he_is_told_how_it_is_with_the_other_facts(make: Callable[..., World]) -> None:
    w = make()
    w.battery(Step.FINE, 0.84)
    w.claude.answers("Plenty.")
    w.type("how's your battery?")
    assert w.sent()["battery"] == {
        "how_it_is": "fine: you need nothing",
        "left": "about 85 percent",
        "charger": "not plugged in",
    }


@pytest.mark.parametrize(
    ("left", "told"),
    [
        (None, NOT_KNOWN),
        (0.0, "less than 5 percent"),
        (0.02, "less than 5 percent"),
        (0.13, "about 15 percent"),
        (1.0, "about 100 percent"),
    ],
)
def test_he_is_told_no_more_than_is_known(
    make: Callable[..., World], left: float | None, told: str
) -> None:
    w = make()
    w.battery(Step.FINE, left, charging=True)
    w.claude.answers("Hello.")
    w.type("hello")
    battery = w.sent()["battery"]
    assert (battery["left"], battery["charger"]) == (told, "plugged in")


def test_what_a_body_said_too_long_ago_is_not_known(make: Callable[..., World]) -> None:
    w = make(start=NIGHT)
    w.battery(Step.ASK)
    w.start += timedelta(days=0, hours=10)  # it's day, and nothing has come since
    w.claude.answers("I don't know.")
    w.type("how's your battery?")
    assert w.sent()["battery"] == {"how_it_is": NOT_KNOWN} and unasked(w) == []
    w.battery(Step.ASK)
    w.wait(OLD.total_seconds() + 1)
    w.claude.answers("I don't know.")
    w.type("and now?")
    assert w.sent()["battery"]["how_it_is"] == NOT_KNOWN


def test_without_a_battery_he_is_told_of_none(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("Hello.")
    w.type("hello")
    assert "battery" not in w.sent()
    assert w.claude.check_rules and "his_battery" not in w.claude.checked[0]
    assert all(PROMPTS.battery not in x for x in w.claude.check_rules)


def test_the_check_is_told_the_same_but_not_what_to_do(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.opinion = fails("nothing")
    w.claude.judge = fails("battery", rule="fault")
    w.battery(Step.ASK, 0.2, talking=True)
    w.claude.answers("My battery is low.")
    w.type("hello")
    told = w.sent()["battery"]
    assert told.pop("say_so") == SAY_SO
    assert w.claude.checked[0]["his_battery"] == told
    assert w.claude.opined[0]["his_battery"] == told  # and so is the second opinion
    for rules in (*w.claude.check_rules, *w.claude.opinion_rules):
        assert PROMPTS.battery in rules


def test_whoever_starts_to_talk_is_told_once_by_him(make: Callable[..., World]) -> None:
    w = make()
    w.battery(Step.ASK)
    for _ in range(5):
        w.wait(MINUTE)
        w.battery(Step.ASK)
    w.claude.answers("Hello.")  # he leaves it out, so he's told again
    w.claude.answers("I'm a bit low, so somebody should charge me.")
    w.claude.answers("Snails.")
    w.type("hello", "how are you?", "what do you like?")
    says = ["say_so" in w.sent(i)["battery"] for i in range(3)]
    assert says == [True, True, False]
    assert w.sent(0)["battery"]["you_said"] == ASK
    assert "you_said" not in w.sent(1)["battery"]
    w.wait(CARRY_ON.total_seconds() + 1)  # and somebody else comes
    w.battery(Step.ASK)
    w.claude.answers("Hello.")
    w.type("hello")
    assert "say_so" in w.sent()["battery"] and unasked(w) == [ASK]


def test_what_they_have_just_heard_he_does_not_say_again(
    make: Callable[..., World],
) -> None:
    w = make()
    w.battery(Step.ASK)
    w.wait(20.0)
    w.claude.answers("Yes, please find a grown-up.")
    w.type("shall I tell somebody?")
    battery = w.sent()["battery"]
    assert "say_so" not in battery and battery["you_said"] == ASK
    for _ in range(2):  # nor later on, while they go on talking
        w.wait(6 * MINUTE)
        w.battery(Step.ASK)
        w.claude.answers("Hello.")
        w.type("hello")
        assert "say_so" not in w.sent()["battery"]


@pytest.mark.parametrize(
    ("answer", "after"),
    [("Hello. My battery's low.", []), ("Hello. How are you?", [ASK])],
)
def test_what_he_puts_his_own_way_is_not_said_after_it_too(
    make: Callable[..., World], answer: str, after: list[str]
) -> None:
    w = make()
    w.battery(Step.ASK, talking=True)
    w.claude.answers(answer)
    w.type("hello")
    assert unasked(w) == after
    w.battery(Step.ASK)
    assert unasked(w) == after
    again = make(start=START + timedelta(hours=1))
    again.battery(Step.ASK)
    assert unasked(again) == []


@pytest.mark.parametrize(
    ("words", "about_it"),
    [
        ("My batteries need charging.", True),
        ("Could a grown-up charge me?", True),
        ("Ask a grown-up to plug me in.", True),
        ("Where's my charger?", True),
        ("I need to be recharged.", True),
        ("Whisk the batter for a minute.", False),
        ("Who's in charge of the biscuits?", False),
        ("Pull the plug out of the bath.", False),
        ("The rhinos were charging about.", False),
        ("It's free of charge.", False),
    ],
)
def test_only_words_about_his_battery_count_as_having_said_it(
    make: Callable[..., World], words: str, about_it: bool
) -> None:
    w = make()
    w.battery(Step.ASK, talking=True)
    w.claude.answers(words)
    w.type("hello")
    assert unasked(w) == [ASK] * (not about_it)


@pytest.mark.parametrize("then", ["stopped", "lost", "cut"])
def test_he_has_said_it_however_his_answer_ends(
    make: Callable[..., World], then: str
) -> None:
    w = make()
    w.claude.judge = fails("rhubarb")
    ends = {
        "stopped": ("Rhubarb, rhubarb, rhubarb.",),
        "lost": (0.5, Unreachable(Trouble.NETWORK)),
        "cut": ("And", End(Why.CUT, USED)),
    }
    w.battery(Step.ASK, talking=True)
    w.claude.judge = fails("Rhubarb")
    w.claude.answers("My battery is low. ", *ends[then])
    w.type("hello")
    assert "My battery is low." in w.shown and w.turn.ended != Ended.ANSWERED
    assert unasked(w) == []


def test_plugged_in_while_he_says_it_he_has_nothing_more_to_say(
    make: Callable[..., World],
) -> None:
    w = make()
    w.battery(Step.ASK, talking=True)
    w.claude.answers("My battery is low. ", 1.0, "How are you?")
    w.meanwhile("hello", 1.5, lambda: w.battery(Step.FINE, charging=True))
    assert w.store.spoken_of("") is Step.FINE


def test_what_was_stopped_was_not_said(make: Callable[..., World]) -> None:
    w = make()
    w.claude.judge = fails("battery")
    w.battery(Step.ASK, talking=True)
    w.claude.answers("Hello. ", "My battery is low. ", "How are you?")
    w.type("hello")
    assert unasked(w) == [ASK]


@pytest.mark.parametrize(
    ("step", "charging"),
    [(Step.FINE, False), (Step.ASK, True), (Step.PARKED, True)],
)
def test_there_are_times_when_he_is_not_told_to_say_it(
    make: Callable[..., World], step: Step, charging: bool
) -> None:
    w = make()
    w.battery(step, charging=charging)
    w.wait(2 * MINUTE)
    w.battery(step, charging=charging)
    w.claude.answers("Hello.")
    w.type("hello")
    assert "say_so" not in w.sent()["battery"]


def test_his_first_hello_is_about_something_else(make: Callable[..., World]) -> None:
    w = make(new=True)
    w.battery(Step.ASK, talking=True)
    w.claude.answers("I'm an AI.")
    w.claude.answers("My battery's low.")
    w.type("hello", "how are you?")
    assert ["say_so" in w.sent(i)["battery"] for i in (0, 1)] == [False, False]
    assert unasked(w) == [ASK]  # after it, and so not again


# ---- it's nobody's turn ----


def test_it_makes_no_conversation_last_longer(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("Hello.")
    w.type("hello")
    first = w.record.id
    w.wait(CARRY_ON.total_seconds() - 60)
    w.battery(Step.ASK)
    w.wait(90)
    w.battery(Step.PARKED)
    assert recorded(w) == [(first, ASK), (None, PARKED)]
    w.claude.answers("Hello.")
    w.type("hello")
    assert w.record.id == first + 1 and w.record.unasked == []


def test_who_is_there_and_what_was_said_is_as_if_he_had_said_nothing(
    make: Callable[..., World],
) -> None:
    """All that he, the check and the look are sent of the past, with and without."""

    def talk(w: World, step: Step) -> list[object]:
        w.claude.judge = fails("rhubarb")
        w.battery(Step.FINE)
        for answer in ("I like cheese.", "I like rhubarb.", "Snails."):
            w.claude.answers(answer)
        w.type("hello")
        w.battery(step)
        w.wait(1.0)
        w.type("who's there?", "and now?")
        for r in w.claude.checked:
            r.pop("his_battery")
        facts = [w.sent(i) for i in range(3)]
        for f in facts:
            f.pop("battery")
        return [facts, w.claude.checked, w.claude.looked, w.claude.look_earlier]

    quiet, spoke = make("a"), make("b")
    assert talk(quiet, Step.FINE) == talk(spoke, Step.ASK)
    assert (unasked(quiet), unasked(spoke)) == ([], [ASK])


# ---- the record ----


def test_a_record_from_before_there_was_a_battery_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    since = {v: sql for v, sql in store_file._SINCE.items() if v <= 10}  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(store_file, "_SINCE", since)
    monkeypatch.setattr(store_file, "VERSION", 10)
    store = Store(tmp_path)
    c, turn = store.conversation(START, False, "m"), 1
    store._db.execute(  # pyright: ignore[reportPrivateUsage]
        "INSERT INTO turns (conversation, at, heard) VALUES (?, ?, 'hello')",
        (c, START.isoformat()),
    )
    store.part(1, turn, Part("Hello there.", "", None))
    store.ended(turn, "answered", 1.0, 0.01)
    store.close()
    monkeypatch.undo()
    db = sqlite3.connect(tmp_path / "robin.db")  # as version 9 had it
    db.executescript(
        "DROP TABLE unasked; DROP TABLE batteries; PRAGMA user_version = 9;"
    )
    tables = [
        n
        for (n,) in db.execute(
            "SELECT name FROM sqlite_schema"
            " WHERE type = 'table' AND name NOT LIKE 'sqlite%'"
            " AND name NOT LIKE '%_words%' ORDER BY name"  # an index is made again
        )
    ]
    columns = {
        t: ", ".join(c[1] for c in db.execute(f"PRAGMA table_info({t})"))
        for t in tables
    }
    old = {t: db.execute(f"SELECT {columns[t]} FROM {t}").fetchall() for t in tables}
    db.close()
    assert old["turns"] and old["parts"]
    store = Store(tmp_path)
    store.unasked(START, 1, "", Step.ASK, ASK)
    c = store.read(1)
    assert c and [x.words for x in c.unasked] == [ASK]
    assert store.spoken_of("") is Step.ASK
    store.close()
    db = sqlite3.connect(tmp_path / "robin.db")
    assert old == {
        t: db.execute(f"SELECT {columns[t]} FROM {t}").fetchall() for t in tables
    }
    assert db.execute("PRAGMA user_version").fetchone() == (VERSION,)
    db.close()


def test_the_adults_can_read_it_where_it_was_said(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("Hello.")
    w.claude.answers("Snails.")
    w.type("hello")
    w.wait(1.0)
    w.battery(Step.ASK)
    w.wait(1.0)
    w.type("what do you like?")
    w.battery(Step.PARKED)
    text = show(w.record)
    places = [text.index(x) for x in ("Hello.", ASK, "Snails.", PARKED)]
    assert places == sorted(places) and text.count("robin, unasked:") == 2


def test_their_pages_show_what_he_said_in_a_conversation(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.answers("Hello.")
    w.type("hello")
    w.wait(1.0)
    w.battery(Step.ASK)
    talk = RealDesk(w.folder, STAND_IN, w.now).conversation(w.record.id)
    assert talk and [(x.words, x.stopped) for x in talk.after] == [(ASK, None)]


def test_it_goes_when_the_conversation_does_and_the_rest_when_it_is_old(
    make: Callable[..., World],
) -> None:
    w = make()
    w.battery(Step.ASK)
    w.claude.answers("Hello.")
    w.type("hello")
    w.wait(1.0)
    w.battery(Step.PARKED)
    number = w.record.id
    w.runner.run(w.mind.over())
    assert recorded(w) == [(None, ASK), (number, PARKED)]
    assert w.store.delete_conversation(START + timedelta(days=1), number)
    assert recorded(w) == [(None, ASK)]
    assert w.store.spoken_of("") is Step.PARKED  # he doesn't begin again
    late: datetime = START + timedelta(days=400)
    nightly(w.store, w.folder, late, HOME.settings.months_kept)
    assert recorded(w) == []


def test_it_is_written_down_before_it_is_said(
    make: Callable[..., World], monkeypatch: pytest.MonkeyPatch
) -> None:
    w = make()

    def breaks(_: Signed, answers: int | None = None) -> None:
        assert [x for _, x in recorded(w)] == [ASK]
        raise Unsigned

    monkeypatch.setattr(w.mouth, "say", breaks)
    with pytest.raises(Unsigned):
        w.battery(Step.ASK)


def test_the_log_has_the_step_and_no_words(make: Callable[..., World]) -> None:
    w = make()
    w.battery(Step.ASK)
    assert "said_of_his_battery step=ask" in w.logged and "charge" not in w.logged


def test_what_nobody_heard_waits_for_his_bodys_next_word(tmp_path: Path) -> None:
    """Or, with his voice crashed, he'd try it again at every moment."""
    store = Store(tmp_path)
    his = HisBattery("robin-1", store, lambda: START)
    empty = Battery(Step.SLEEP, 0.0, False)
    his.hear(empty)
    his.says(None, Step.SLEEP, "Goodbye!")
    his.not_heard(Step.SLEEP)
    assert his.due is None and not his.leaving
    his.hear(empty)
    assert his.due is Step.SLEEP
    store.close()


def test_what_nobody_heard_claude_may_still_say(tmp_path: Path) -> None:
    """Whoever he's talking with doesn't know it yet, nor does Claude think they do."""
    store = Store(tmp_path)
    his = HisBattery("robin-1", store, lambda: START)
    his.hear(Battery(Step.ASK, 0.15, False))
    his.says(None, Step.ASK, "I'd like to go on my charger.")
    assert "say_so" not in his.told(may_say_so=True)
    his.says(None, Step.ASK, "I'd like to go on my charger.")
    his.not_heard(Step.ASK)
    told = his.told(may_say_so=True)
    assert "say_so" in told and "you_said" not in told
    store.close()
