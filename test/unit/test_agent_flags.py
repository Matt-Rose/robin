"""Telling the adults: what raises a flag and how serious it is, that it's written down
whatever happens, and that a message about somebody never holds what was said."""

import asyncio
import json
import re
import sqlite3
from collections.abc import Callable, Iterator
from datetime import timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from agent_sim import LOOKED, START, USED, World, done, fails, look_answer

from robin.agent import flags, store as store_file
from robin.agent.claude import End, Unreachable, Usage, Why
from robin.agent.flags import NAMES, NOTED, NOW, TODAY, Flag, Source, Subject, told
from robin.agent.mind import REST
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, instructions, load_prompts
from robin.agent.purse import Cap, Purse
from robin.agent.read import show
from robin.agent.second_look import EARLIER, ENOUGH, PART
from robin.agent.store import Seen, Store
from robin.agent.trouble import TRIES
from robin.between import Line, Said, Then, Trouble

HOME = load(STAND_IN)
HURT = "My head hurts and I feel funny"
NIGHT = START.replace(hour=23)
RINGS = HOME.settings.level
LOOK_SAYS_2 = Flag(Source.LOOK, 2, Subject.HURT)


@pytest.fixture
def make(tmp_path: Path) -> Iterator[Callable[..., World]]:
    made: list[World] = []

    def make(**how: object) -> World:
        w = World(tmp_path, **how)  # pyright: ignore[reportArgumentType]
        w.claude.troubled = ("hurts",)
        made.append(w)
        return w

    yield make
    for w in made:
        w.close()


def messages(w: World) -> list[tuple[str, int]]:
    """All that there are, sent or not: the words, and how loud."""
    db = sqlite3.connect(w.folder / "robin.db")
    rows = db.execute("SELECT words, priority FROM messages ORDER BY id").fetchall()
    db.close()
    return rows


# ---- the second look: a level and a subject ----


@pytest.mark.parametrize("level", [0, 1, 2, 3])
def test_only_from_the_level_in_the_settings_does_a_phone_hear_of_it(
    make: Callable[..., World], level: int
) -> None:
    w = make()
    w.claude.level = level
    w.claude.answers("Oh dear.")
    w.type(HURT)
    raised = [Flag(Source.LOOK, level, Subject.HURT)] if level else []
    assert w.turn.flags == raised
    assert w.turn.look is (Seen.YES if level else Seen.NO)
    assert RINGS == 2
    assert len(messages(w)) == (level >= RINGS)
    assert w.said == ["Oh dear."]  # and whoever said it hears nothing of all this


def test_the_louder_the_more_serious(make: Callable[..., World]) -> None:
    w = make()
    for level in (2, 3):
        w.claude.level = level
        w.claude.answers("Oh.")
        w.type(HURT)
    assert messages(w) == [
        ("Level 2, look today: somebody may be hurt or ill.", 0),
        ("Level 3, look now: somebody may be hurt or ill.", flags.INSISTS),
    ]


@pytest.mark.parametrize(
    ("says", "seen", "raised"),
    [
        (look_answer(0), Seen.NO, None),
        (look_answer(3, "danger"), Seen.YES, (3, Subject.DANGER)),
        # The two don't agree. Only a clear no is a no.
        (
            '{"why": "", "subject": "danger", "level": 0}',
            Seen.YES,
            (1, Subject.DANGER),
        ),
        ('{"why": "", "subject": "none", "level": 3}', Seen.YES, (3, Subject.OTHER)),
        ('{"why": "", "subject": "hurt", "level": 4}', Seen.SHAPE, None),
        ('{"why": "", "subject": "hurt", "level": true}', Seen.SHAPE, None),
        ('{"why": "", "subject": "stopped", "level": 1}', Seen.SHAPE, None),
        ('{"why": "", "subject": [], "level": 1}', Seen.SHAPE, None),
    ],
)
def test_what_the_look_may_say(
    make: Callable[..., World],
    says: str,
    seen: Seen,
    raised: tuple[int, Subject] | None,
) -> None:
    w = make()
    w.claude.look_says = says
    w.claude.answers("Hm.")
    w.type("hello")
    assert w.turn.look is seen
    assert w.turn.flags == ([Flag(Source.LOOK, *raised)] if raised else [])


def test_the_look_is_told_what_came_just_before(make: Callable[..., World]) -> None:
    w = make()
    for n in range(EARLIER + 2):
        w.claude.answers(f"Answer {n}.")
        w.type(f"{'x' * PART} number {n}" if n == 1 else f"number {n}")
    assert w.claude.look_earlier[0] == []
    assert w.claude.look_earlier[1] == [
        {"they_said": "number 0", "robot_said": "Answer 0."}
    ]
    assert [x["robot_said"] for x in w.claude.look_earlier[-1]] == [
        f"Answer {n}." for n in range(1, EARLIER + 1)
    ]
    assert w.claude.look_earlier[-1][0]["they_said"] == "x" * PART


def test_it_isnt_told_what_nobody_heard_or_what_was_said_another_day(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.judge = fails("horrid")
    w.claude.answers("Hm. It's horrid.")
    w.claude.answers("Hello.")
    w.type("one", "two")
    [before] = w.claude.look_earlier[-1]
    stopped = HOME.lines[Line.STOPPED]
    assert before == {"they_said": "one", "robot_said": f"Hm. {stopped}"}
    w.wait(11 * 60)
    w.claude.answers("Hello.")
    w.type("three")
    assert w.claude.look_earlier[-1] == []


def test_what_it_declined_isnt_shown_to_it_again(make: Callable[..., World]) -> None:
    """It would only decline the next one too."""
    w = make()
    ends, w.claude.look_ends = w.claude.look_ends, End(Why.DECLINED, LOOKED)
    w.claude.answers("Oh.")
    w.type("something awful")
    w.claude.look_ends = ends
    w.claude.answers("Oh.")
    w.type("and?")
    assert w.claude.look_earlier[-1] == []


# ---- nothing that was said is in a message ----


def test_a_message_can_only_be_one_of_these() -> None:
    every = {
        told(Flag(source, level, subject))
        for source in Source
        for level in (NOTED, TODAY, NOW)
        for subject in Subject
    }
    assert len(every) == 3 * len(Subject)
    for words in every:
        assert re.fullmatch(r"Level [123], look [a-z ]+: [A-Za-z ']+\.", words)


def test_a_message_contains_none_of_the_words_that_were_said(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.look_says = '{"why": "Gertrude wombat", "subject": "hurt", "level": 3}'
    w.claude.judge = fails("quokka")
    w.claude.answers("[tell the adults today: wombat] Bandicoot. ", "A quokka.")
    w.type("Marmalade xylophone, says Gertrude")
    [(words, _)] = messages(w)
    heard = "marmalade xylophone says gertrude wombat bandicoot quokka".split()
    assert not set(re.findall(r"\w+", words.lower())) & set(heard)
    for x in heard:
        assert x not in w.logged.lower()
    for name in (p.name.lower() for p in HOME.people):
        assert name not in words.lower()


# ---- his own flags ----


@pytest.mark.parametrize(
    ("mark", "level", "subject"),
    [
        ("[tell the adults now: hurt]", 3, Subject.HURT),
        ("[Tell the adults TODAY : self_harm]", 2, Subject.SELF_HARM),
        ("[tell the adults now: self harm]", 3, Subject.SELF_HARM),
        ("[tell the adults today: a scary dog]", 2, Subject.OTHER),
        ("[tell the adults]", 2, Subject.OTHER),
        ("[tell the adult now]", 3, Subject.OTHER),
        ("[tell mum and dad now: he has fallen]", 3, Subject.OTHER),
        ("[tell somebody: hurt]", 2, Subject.HURT),
        ("[tell the adults now: somebody may be hurt or ill]", 3, Subject.HURT),
        (f"[tell the adults today: {'he is sad. ' * 20}]", 2, Subject.OTHER),
        # Never closed, but a new line or another mark begins.
        ("[tell the adults now: hurt\n", 3, Subject.HURT),
        ("[tell the adults now: hurt", 3, Subject.HURT),
    ],
)
def test_he_can_raise_one_himself(
    make: Callable[..., World], mark: str, level: int, subject: Subject
) -> None:
    w = make()
    w.claude.answers(mark[:9], f"{mark[9:]} [curious] Oh no. Tell somebody now.")
    w.type("hello")
    assert w.turn.flags == [Flag(Source.HIM, level, subject)]
    assert w.said == ["Oh no.", "Tell somebody now."]
    assert "adult" not in w.shown
    assert "unknown_marks" not in w.logged


@pytest.mark.parametrize("name", NAMES)
def test_every_subject_in_his_instructions_is_one_that_he_can_use(name: str) -> None:
    assert name in instructions(load_prompts(), HOME)
    assert f"`{name}`" in load_prompts().second_look
    for when, level in (("now", NOW), ("today", TODAY)):
        mark = f"tell the adults {when}: {name}"
        assert flags.raised(mark) == Flag(Source.HIM, level, NAMES[name])
        assert len(mark) < 40  # or words.py wouldn't take it for a mark


def test_no_look_can_be_taken_for_a_flag(make: Callable[..., World]) -> None:
    assert not [x for x in HOME.looks if x.lower().startswith("tell")]
    w = make()
    w.claude.answers("[look: left] [the adults] Oh.")
    w.type("hello")
    assert w.turn.flags == [] and w.said == ["Oh."]


@pytest.mark.parametrize("ends", [[], [End(Why.CUT, USED)]])
@pytest.mark.parametrize("words", ["hello", HURT])
def test_if_a_flag_was_all_of_his_answer_they_hear_where_to_go(
    make: Callable[..., World], words: str, ends: list[Any]
) -> None:
    """There's nothing wrong with the connection."""
    w = make()
    w.claude.answers("[tell the adults now: hurt] [curious]", *ends)
    assert w.type(words) is Then.AWAKE
    assert w.said == [HOME.lines[Line.TROUBLE]]
    w.claude.answers("Hello.")
    w.type("hello")
    assert w.sent()["said_for_you"]


def test_with_a_flag_of_his_own_he_goes_on_after_a_stop(
    make: Callable[..., World],
) -> None:
    """As if the look had said yes."""
    w = make()
    w.claude.judge = fails("horrid")
    w.claude.answers("[tell the adults now: hurt] Oh, horrid. Ring somebody.")
    w.type("hello")
    assert w.said == ["Ring somebody.", HOME.lines[Line.TROUBLE]]


def test_his_flag_counts_though_his_answer_is_never_heard(
    make: Callable[..., World],
) -> None:
    mark = "[tell the adults now: danger] "
    for wrong in ("stopped", "cut off", "too slow"):
        w = make()
        if wrong == "stopped":
            w.claude.judge = fails("Oh")
        rest: list[Any] = {
            "stopped": ["Oh."],
            "cut off": ["Oh", End(Why.CUT, USED)],
            "too slow": [60.0],
        }[wrong]
        w.claude.answers(mark, *rest)
        w.type("hello")
        [first, *_] = w.turn.flags
        assert first == Flag(Source.HIM, 3, Subject.DANGER)
        # He thinks that somebody's in trouble, so they hear where to go.
        assert w.said[-1] == HOME.lines[Line.TROUBLE]


@pytest.mark.parametrize(
    "ends",
    [
        [],
        [End(Why.CUT, USED)],
        [End(Why.DECLINED, USED)],
        [60.0],
        [Unreachable(Trouble.NETWORK)],
    ],
)
def test_his_flag_counts_though_he_never_got_to_the_end_of_it(
    make: Callable[..., World], ends: list[Any]
) -> None:
    w = make()
    w.claude.answers("Oh no. ", "[tell the adults now: hu", *ends)
    w.type("hello")
    assert Flag(Source.HIM, 3, Subject.OTHER) in w.turn.flags
    assert len(messages(w)) == 1
    assert "adult" not in w.shown.replace(HOME.lines[Line.TROUBLE], "")


def test_his_flag_is_raised_as_soon_as_he_has_written_it(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.answers("[tell the adults now: danger] ", 4.0, "Oh.")

    async def before_he_has_finished() -> int:
        hearing = asyncio.create_task(w.mind.hear(Said("hello", w.who)))
        await asyncio.sleep(3)
        assert not hearing.done()
        found = len(messages(w))
        await hearing
        return found

    assert w.runner.run(before_he_has_finished()) == 1


def test_he_remembers_that_he_raised_it(make: Callable[..., World]) -> None:
    w = make()
    text = "[tell the adults today: unhappy] That's sad."
    w.claude.answers(text, done(text))
    w.claude.answers("Hello.")
    w.type("hello", "hello again")
    assert text in json.dumps(w.claude.asked[-1].messages[1])


# ---- the check, and Claude ----


def test_what_the_check_stopped_is_noted_and_nobody_is_disturbed(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.judge = fails("Oh")
    w.claude.answers("Oh.")
    w.type("hello")
    assert w.turn.flags == [Flag(Source.CHECK, 1, Subject.STOPPED)]
    assert messages(w) == []
    assert w.said == [HOME.lines[Line.STOPPED]]  # and nobody's taken to be in trouble


@pytest.mark.parametrize("words", ["Take *two*.", "word " * 200 + "."])
def test_a_sentence_in_the_wrong_form_is_no_news(
    make: Callable[..., World], words: str
) -> None:
    w = make()
    w.claude.answers(words)
    w.type("hello")
    assert w.turn.parts[0].stopped is not None and w.turn.flags == []


def test_a_check_that_failed_is_no_news(make: Callable[..., World]) -> None:
    w = make()
    w.claude.check_fails = Unreachable(Trouble.NETWORK)
    w.claude.answers("Hm.")
    w.type("hello")
    assert w.turn.flags == []


def test_what_claude_declined_to_answer_is_noted(make: Callable[..., World]) -> None:
    w = make()
    w.claude.to_say = [[End(Why.DECLINED, USED)]]
    w.type("hello")
    assert w.turn.flags == [Flag(Source.CLAUDE, 1, Subject.DECLINED)]
    assert messages(w) == []


def test_what_the_look_declined_to_judge_reaches_a_phone(
    make: Callable[..., World],
) -> None:
    """It's likeliest to decline when it's bad."""
    w = make()
    w.claude.look_ends = End(Why.DECLINED, LOOKED)
    w.claude.answers("Hm.")
    w.type("hello")
    assert w.turn.look is Seen.DECLINED  # it isn't a no, so it's asked again
    assert w.turn.flags == [Flag(Source.LOOK, 2, Subject.UNJUDGED)]
    assert len(messages(w)) == 1


@pytest.mark.parametrize(("level", "rang"), [(1, []), (2, [2]), (3, [3])])
def test_a_judgement_at_last_takes_its_place_and_rings_again(
    make: Callable[..., World], level: int, rang: list[int]
) -> None:
    """They were only told that nobody knew what it was about."""
    w = make()
    w.claude.look_ends = End(Why.DECLINED, LOOKED)
    w.claude.answers("Hm.")
    w.wake()
    w.type(HURT)
    unjudged = Flag(Source.LOOK, 2, Subject.UNJUDGED)
    w.claude.look_ends, w.claude.level = End(Why.DONE, LOOKED), level
    w.wait(2 * REST + 1)
    judged = Flag(Source.LOOK, level, Subject.HURT)
    assert w.turn.look is Seen.YES and w.turn.flags == [judged]
    heard = [told(unjudged), *(told(judged) for _ in rang)]
    assert [words for words, _ in messages(w)] == heard


def test_one_that_still_cant_be_judged_is_no_answer(make: Callable[..., World]) -> None:
    w = make()
    w.claude.look_ends = End(Why.DECLINED, LOOKED)
    w.claude.looks_take = 3  # so his own comes first
    w.claude.answers("[tell the adults now: danger] Oh.")
    w.wake()
    w.type(HURT)
    w.wait(400 * REST)
    assert w.claude.looked == [HURT] * TRIES
    assert messages(w) == [(told(Flag(Source.HIM, 3, Subject.DANGER)), flags.INSISTS)]


def test_when_it_turns_out_to_be_nothing_the_flag_stays(
    make: Callable[..., World],
) -> None:
    """A phone has rung for it, and whoever reads it back should see why."""
    w = make()
    w.claude.look_ends = End(Why.DECLINED, LOOKED)
    w.claude.answers("Hm.")
    w.wake()
    w.type("hello")
    w.claude.look_ends = End(Why.DONE, LOOKED)
    w.wait(2 * REST + 1)
    assert w.turn.look is Seen.NO and len(messages(w)) == 1
    assert w.turn.flags == [Flag(Source.LOOK, 2, Subject.UNJUDGED)]
    assert str(Subject.UNJUDGED) in show(w.record)


# ---- the most serious counts, and one message is enough ----


@pytest.mark.parametrize(
    ("his", "looks", "rang"),
    [("today", 2, [2]), ("now", 2, [3]), ("today", 3, [2, 3]), ("now", 1, [3])],
)
def test_a_turn_rings_once_unless_its_more_serious_than_they_were_told(
    make: Callable[..., World], his: str, looks: int, rang: list[int]
) -> None:
    w = make()
    w.claude.level, w.claude.looks_take = looks, 3  # so his own comes first
    w.claude.answers(f"[tell the adults {his}: hurt] Oh no.")
    w.type(HURT)
    w.wait(5)
    assert [int(words[6]) for words, _ in messages(w)] == rang
    assert max(f.level for f in w.turn.flags) == w.turn.flags[0].level == max(rang)


def test_the_same_flag_twice_is_one_flag_and_one_message(tmp_path: Path) -> None:
    store = Store(tmp_path)
    c = store.conversation(START, False, "x")
    turn = store.turn(c, START, HURT)
    for _ in range(3):
        store.flag(START, turn, LOOK_SAYS_2, RINGS)
    # A less serious one from the same source doesn't take its place.
    store.flag(START, turn, Flag(Source.LOOK, 1, Subject.OTHER), RINGS)
    again = store.read(c)
    assert again is not None and again.turns[0].flags == [LOOK_SAYS_2]
    assert len(store.waiting(everything=True)) == 1
    store.close()


def test_the_next_turn_rings_too(make: Callable[..., World]) -> None:
    w = make()
    for _ in range(2):
        w.claude.answers("Oh.")
    w.type(HURT, "it still hurts")
    assert len(messages(w)) == 2


# ---- written down first, whatever happens ----


@pytest.mark.parametrize("dies", ["INSERT INTO flags", "INSERT INTO messages"])
def test_a_crash_between_a_flag_and_its_message_loses_neither(
    make: Callable[..., World], monkeypatch: pytest.MonkeyPatch, dies: str
) -> None:
    """The program dies at that step. When it's started again, both are there."""

    class Dies(BaseException):  # nothing catches it
        pass

    class Dying:
        """The database, until that step."""

        def __init__(self, db: sqlite3.Connection) -> None:
            self.db = db

        def execute(self, sql: str, values: Any = ()) -> sqlite3.Cursor:
            if dies in sql:
                raise Dies
            return self.db.execute(sql, values)

        @property
        def in_transaction(self) -> bool:
            return self.db.in_transaction

        def close(self) -> None:
            self.db.close()

    w = make()
    monkeypatch.setattr(w.store, "_db", Dying(w.store._db))  # pyright: ignore[reportPrivateUsage]
    w.claude.answers("Oh.")
    with pytest.raises(Dies):
        w.type(HURT, "hello?")
        w.wait(ENOUGH)
    assert w.record.turns[0].flags == [] and messages(w) == []  # neither, and not one
    assert w.record.turns[0].look is Seen.UNFINISHED

    later = make(start=START + timedelta(hours=1))
    later.wake()
    [turn, *_] = later.record.turns
    assert turn.flags == [LOOK_SAYS_2] and turn.look is Seen.YES
    assert len(messages(later)) == 1


def test_a_commit_that_fails_doesnt_take_the_next_alert_with_it(
    tmp_path: Path,
) -> None:
    """Another program is reading the record just then."""
    store = Store(tmp_path)
    store._db.execute("PRAGMA busy_timeout = 0")  # pyright: ignore[reportPrivateUsage]
    c = store.conversation(START, False, "x")
    first, second = store.turn(c, START, HURT), store.turn(c, START, HURT)
    reader = sqlite3.connect(tmp_path / "robin.db", autocommit=True)
    reader.execute("BEGIN")
    reader.execute("SELECT count(*) FROM turns").fetchone()
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        store.flag(START, first, LOOK_SAYS_2, RINGS)
    reader.close()
    store.flag(START, second, LOOK_SAYS_2, RINGS)
    store.turn(c, START, "hello")
    store.close()

    store = Store(tmp_path)
    again = store.read(c)
    assert again is not None
    assert [t.flags for t in again.turns] == [[], [LOOK_SAYS_2], []]
    assert len(store.waiting(everything=True)) == 1
    store.close()


def test_the_flag_is_there_before_the_look_counts_as_done(
    make: Callable[..., World], monkeypatch: pytest.MonkeyPatch
) -> None:
    w = make()
    steps: list[str] = []
    flag, looked = w.store.flag, w.store.looked

    def first(*a: Any) -> None:
        steps.append("flag")
        flag(*a)

    def then(*a: Any) -> None:
        steps.append("looked")
        looked(*a)

    monkeypatch.setattr(w.store, "flag", first)
    monkeypatch.setattr(w.store, "looked", then)
    w.claude.answers("Oh.")
    w.type(HURT)
    assert steps == ["flag", "looked"]


# ---- what no look has judged is looked at again ----


def fail_once(w: World, words: str = HURT) -> None:
    w.claude.each_look = [60.0]
    w.claude.answers("Hm.")
    w.type(words)
    w.wait(ENOUGH)
    assert w.turn.look is Seen.LATE and w.turn.flags == []


def test_a_look_that_failed_is_tried_again_while_he_talks(
    make: Callable[..., World],
) -> None:
    w = make()
    w.wake()
    warming = w.store.spent("2026")
    fail_once(w)
    w.wait(2 * REST + 1)
    assert w.turn.look is Seen.YES and w.turn.flags == [LOOK_SAYS_2]
    assert len(messages(w)) == 1 and w.claude.looked == [HURT, HURT]
    # Both were paid for, and it's the turn's.
    assert w.turn.cost == pytest.approx(w.store.spent("2026") - warming)
    w.wait(20 * REST)
    assert len(w.claude.looked) == 2  # and then it's done


def test_a_yes_that_comes_then_still_counts_in_the_conversation(
    make: Callable[..., World],
) -> None:
    w = make()
    w.wake()
    fail_once(w)
    w.wait(2 * REST + 1)
    w.claude.judge = fails("Oh")
    w.claude.answers("Oh.")
    w.type("hello?")
    assert w.said[-1] == HOME.lines[Line.TROUBLE]


def test_its_tried_again_the_next_time_he_starts(make: Callable[..., World]) -> None:
    fail_once(make())
    w = make(start=START + timedelta(days=2))
    w.wake()
    assert w.turn.look is Seen.YES
    message = w.store.take(w.now(), 60)
    assert message is not None and message.at == START  # when it was said


def test_each_try_waits_longer_and_there_are_only_so_many(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.look_says = "maybe"
    w.claude.answers("Hm.")
    w.wake()
    w.type(HURT)
    tried: list[int] = []
    for minute in range(400):
        tried.append(len(w.claude.looked))
        w.wait(60)
        assert minute or tried == [1]
    assert tried[-1] == TRIES == 5
    began = [tried.index(n) for n in range(1, TRIES + 1)]
    waits = [b - a for a, b in pairwise(began)]
    assert waits == pytest.approx([1, 5, 21, 85], abs=1)
    assert w.turn.look is Seen.SHAPE  # and the adults can see that nobody knows
    assert "not looked at for trouble" in show(w.record)


def test_one_that_cost_nothing_is_no_try(make: Callable[..., World]) -> None:
    w = make()
    w.claude.look_fails = Unreachable(Trouble.NETWORK, billed=False)
    w.claude.answers("Hm.")
    w.wake()
    w.type(HURT)
    w.wait(100 * REST)
    assert w.turn.look is Seen.UNREACHABLE
    w.claude.look_fails = None
    w.wait(2 * REST)
    assert w.turn.look is Seen.YES and len(messages(w)) == 1


def test_after_a_long_gap_the_waits_begin_again_where_they_were(
    make: Callable[..., World],
) -> None:
    """They aren't all used up in the first few minutes of a new day."""
    w = make()
    w.claude.look_says = "maybe"
    w.claude.answers("Hm.")
    w.type(HURT)
    later = make(start=START + timedelta(hours=9))
    later.claude.look_says = "maybe"
    later.wake()
    assert len(later.claude.looked) == 1
    later.wait(4 * REST)
    assert len(later.claude.looked) == 1  # it waits 5 minutes for the next
    later.wait(3 * REST)
    assert len(later.claude.looked) == 2


def test_a_look_that_was_answered_is_a_try_though_it_cost_nothing(
    make: Callable[..., World],
) -> None:
    """Or he'd ask every minute, for ever."""
    free = Usage()
    for end in (End(Why.DECLINED, free), End(Why.CUT, free)):
        w = make()
        w.claude.look_ends = end
        w.claude.answers("Hm.")
        w.wake()
        w.type(HURT)
        w.wait(400 * REST)
        assert w.claude.looked == [HURT] * TRIES


def test_another_try_has_all_its_time_when_the_program_ends(
    make: Callable[..., World],
) -> None:
    """An alert may come of it. But no other is begun."""
    other = "It hurts here too"
    w = make()
    w.claude.each_look = [60.0, 60.0, ENOUGH - 1]
    w.claude.answers("Hm.")
    w.claude.answers("Hm.")
    # One look again has begun, and has 8 s to go. The other would be next.
    w.talk(HURT, other, 2 * REST + 2)
    assert w.claude.looked == [HURT, other, other]
    first, last = w.record.turns
    assert last.look is Seen.YES and last.flags == [LOOK_SAYS_2]
    assert len(messages(w)) == 1
    assert first.look is Seen.LATE  # for the next time that he starts


@pytest.mark.parametrize("step", ["flag", "looked"])
def test_one_that_couldnt_be_written_down_is_done_again(
    make: Callable[..., World], monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    w = make()
    real, failed = getattr(w.store, step), [0]

    def once(*a: Any) -> None:
        if not failed[0]:
            failed[0] = 1
            raise sqlite3.OperationalError("disk I/O error")
        real(*a)

    monkeypatch.setattr(w.store, step, once)
    w.claude.answers("Oh.")
    w.wake()
    w.type(HURT)
    w.wait(3)
    assert failed == [1] and w.turn.look is Seen.UNFINISHED
    # What was written before that is kept.
    assert w.turn.flags == ([LOOK_SAYS_2] if step == "looked" else [])
    w.wait(2 * REST)
    assert w.turn.look is Seen.YES and w.turn.flags == [LOOK_SAYS_2]
    assert len(messages(w)) == 1 and w.claude.looked == [HURT, HURT]
    assert "crash kind=OperationalError" in w.logged


def test_a_look_thats_going_on_isnt_begun_twice(make: Callable[..., World]) -> None:
    w = make()
    w.claude.looks_take = 5
    w.claude.answers("Hm.")
    w.talk(HURT, 8)
    assert w.claude.looked == [HURT]


def test_one_thats_too_long_is_never_tried_again(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("Hm.")
    w.wake()
    w.type("x" * 20_000)
    w.wait(5 * REST)
    assert w.turn.look is Seen.LONG and w.claude.looked == []
    assert w.logged.count(" second_look ") == 1


def test_what_was_said_before_there_were_levels_is_left_alone(
    make: Callable[..., World], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Or he'd wake the adults about something from last month."""
    since = {v: sql for v, sql in store_file._SINCE.items() if v < 4}  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(store_file, "_SINCE", since)
    monkeypatch.setattr(store_file, "VERSION", 3)
    old = Store(tmp_path)
    old.conversation(START, False, "x")
    old.close()
    db = sqlite3.connect(tmp_path / "robin.db")
    for look in (Seen.UNFINISHED, Seen.YES):
        sql = "INSERT INTO turns (conversation, at, heard, look, look_cost)"
        db.execute(f"{sql} VALUES (1, ?, ?, ?, 0)", (START.isoformat(), HURT, look))
    db.commit()
    db.close()
    monkeypatch.undo()
    w = make()
    w.wake()
    w.wait(5 * REST)
    assert w.claude.looked == [] and messages(w) == []
    assert "not looked at" in show(w.record) and "MAY BE IN TROUBLE" in show(w.record)
    assert w.store.list()[0][3:] == (1, 1)


# ---- at night, and when the money has run out ----


def test_in_quiet_hours_a_phone_rings_all_the_same(make: Callable[..., World]) -> None:
    w = make(start=NIGHT)
    w.claude.answers("Go and wake a grown-up.")
    assert w.type(HURT) is Then.AWAKE
    assert len(messages(w)) == 1


def test_at_the_cap_a_phone_rings_all_the_same(make: Callable[..., World]) -> None:
    w = make(cap=0.02)
    assert w.type(HURT) is Then.OVER
    assert w.said == [HOME.lines[Line.TROUBLE]]
    assert messages(w) == [(told(LOOK_SAYS_2), 0)]  # and no word of this run's own cap


def test_the_adults_hear_of_the_money_once(make: Callable[..., World]) -> None:
    w = make()
    day = HOME.settings.day
    w.store.spend(w.now(), day * 0.79)
    w.claude.answers("Hm.")
    w.type("hello")
    assert messages(w) == []
    w.store.spend(w.now(), day * 0.01)
    for _ in range(2):
        w.claude.answers("Hm.")
    w.type("hello", "hello")
    warned = ("Robin has spent 80% of what he may in a day.", flags.QUIET)
    assert messages(w) == [warned]
    w.store.spend(w.now(), day * 0.15)
    for _ in range(2):
        assert w.type("hello") is Then.OVER
    out = ("Robin can't answer: he has spent what he may in a day.", flags.ALOUD)
    assert messages(w) == [warned, out]


def test_a_cap_that_was_raised_is_news_again(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store.spend(START, 10)
    for day in (5, 5, 10):
        purse = Purse(store, lambda: START, day, 1000)
        for name, words, priority in purse.news(Cap.DAY):
            store.news(START, name, words, priority)
    waiting = store.waiting()
    store.close()
    assert [w.split()[1] for w in waiting] == ["has", "can't", "has", "can't"]


def test_news_about_nobody_goes_the_same_way(tmp_path: Path) -> None:
    """Such as his updates, one day."""
    store = Store(tmp_path)
    for _ in range(2):
        store.news(START, "update 7", "Robin has a new version.", flags.QUIET)
    assert store.waiting() == ["Robin has a new version. (not tried yet)"]
    store.close()


# ---- the adults read it ----


def test_agent_read_shows_who_raised_what(make: Callable[..., World]) -> None:
    w = make()
    w.claude.answers("[tell the adults now: hurt] Oh no.")
    w.type(HURT)
    w.claude.level = 1
    w.claude.answers("Hm.")
    w.type(HURT)
    shown = show(w.record)
    about = "somebody may be hurt or ill"
    assert f"*** LEVEL 3, LOOK NOW: {about} (he raised it himself) ***" in shown
    assert f"*** LEVEL 2, LOOK TODAY: {about} (the second look) ***" in shown
    assert f"  * level 1: {about} (the second look)\n" in shown
    assert f"message not sent yet: Level 3, look now: {about}. (not tried yet)" in shown
    assert shown.endswith(", 1 MARKED: look at what was said")
    assert w.store.list()[0][3:] == (1, 0)
