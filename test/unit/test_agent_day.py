"""The day so far, which each conversation begins with. It's put together from the
record by the program, so what was told in confidence, flagged, or deleted isn't in it.
"""

import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, World, fact, fails

from robin.agent import memory
from robin.agent.claude import Unreachable
from robin.agent.flags import NOTED, NOW, TODAY, Flag, Source, Subject
from robin.agent.may_have import Matters, Seen
from robin.agent.memory import morning
from robin.agent.mind import REST
from robin.agent.store import OVER, NewNote, Part, Settled, Store, Sure
from robin.agent.who import FAIRLY, NOT_KNOWN, SURE
from robin.between import ADULT, CERTAIN, CHILD, PERSON, Speaker, Trouble

HOUR = timedelta(hours=1)
NELL = Speaker("Nell", 0.97, both=True)


@pytest.fixture
def make(tmp_path: Path) -> Iterator[Callable[..., World]]:
    made: list[World] = []

    def make(**how: object) -> World:
        w = World(tmp_path, **how)  # pyright: ignore[reportArgumentType]
        made.append(w)
        return w

    yield make
    for w in made:
        w.close()


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    s = Store(tmp_path)
    yield s
    s.close()


def talk(
    store: Store,
    *said: str,
    at: datetime = START,
    seen: Seen = Seen.NO,
    flags: Sequence[Flag] = (),
    settled: bool = True,
    matters: Matters = Matters.NO,
) -> tuple[int, list[int]]:
    """A conversation that's over. All of that's about its first line."""
    c = store.conversation(at, False, "claude")
    turns: list[int] = []
    for i, words in enumerate(said):
        turn = store.turn(c, at, words, NELL)
        store.part(c, turn, Part(f"About {words}", "", None))
        for f in flags if i == 0 else ():
            store.flag(at, turn, f, tells_from=TODAY)
        store.looking(turn)
        store.looked(at, turn, Seen.NO if i else seen, 0)
        turns.append(turn)
    if settled:
        much = [matters, *[Matters.NO] * len(said)]
        each = [
            Settled(t, "Nell", Sure.TOLD, m) for t, m in zip(turns, much, strict=False)
        ]
        assert store.noted(at, c, [], each)
    return c, turns


def begins(store: Store, now: datetime = START + HOUR) -> dict[str, Any]:
    """What a conversation would begin with then."""
    first = memory.Memory(store, lambda: now).start(None)
    return {} if first is None else json.loads(first["content"][0]["text"])


def today(store: Store, now: datetime = START + HOUR) -> list[str]:
    day = begins(store, now).get("earlier_today", [])
    return [x["they_said"] for talk in day for x in talk.get("said", ())]


# ---- what's in it ----


def test_the_next_conversation_begins_with_what_was_said_in_the_last(
    make: Callable[..., World],
) -> None:
    w = make()
    w.who = NELL
    w.claude.answers("[curious] A hedgehog! ", "What's his name?")
    w.claude.settles = {1: {"who": "Nell", "sure": "told"}}
    w.talk("I saw a hedgehog.", "goodbye")
    w = make(start=START + HOUR)
    w.claude.answers("You did.")
    w.talk("Did I tell you what I saw?")
    [first, *_] = w.claude.asked[0].messages
    [warm] = w.claude.warmed
    assert [*warm.messages] == [first]  # so Claude has read it by then
    [then] = json.loads(first["content"][0]["text"])["earlier_today"]
    assert then["at"] == f"{START:%H:%M}"
    assert then["said"][0] == {
        "who": "Nell",
        "they_said": "I saw a hedgehog.",
        "you_said": "A hedgehog! What's his name?",
    }
    assert [x["they_said"] for x in then["said"]] == ["I saw a hedgehog.", "goodbye"]


def test_it_stays_the_same_for_a_whole_conversation(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """Claude refuses a request whose earlier turns were changed."""
    w = make()
    w.claude.answers("Hello.")
    w.type("hi")
    other = Store(tmp_path)
    talk(other, "Meanwhile")
    other.close()
    w.claude.answers("Hello.")
    w.type("hi again")
    one, two = (r.messages for r in w.claude.asked)
    assert two[: len(one)] == one and "Meanwhile" not in str(two)


def test_what_an_earlier_run_left_is_read_before_anybody_speaks(
    make: Callable[..., World], tmp_path: Path
) -> None:
    store = Store(tmp_path)
    talk(store, "Something.", settled=False)
    store.close()
    w = make(start=START + HOUR)
    w.wake()
    w.wait(REST / 2)
    first, again = w.claude.warmed
    assert "not_sorted_yet" in str(first.messages)
    assert "Something." in str(again.messages)


def test_woken_again_he_reads_what_the_next_words_will_begin_with(
    make: Callable[..., World],
) -> None:
    """Within ten minutes it's the same conversation. After that it's another, which
    has that one in its day."""
    w = make()
    w.wake()
    w.claude.answers("Hello.")
    w.type("Wombat.")
    w.wait(60)
    w.wake()
    w.wait(1)
    assert w.claude.warmed[-1].messages == ()
    w.wait(3600)
    w.wake()
    w.claude.answers("Hello.")
    w.type("Hello again.")
    [warm] = w.claude.warmed[-1].messages
    assert "Wombat." in str(warm) and warm == w.claude.asked[-1].messages[0]


def test_a_conversation_that_nobody_has_sorted_is_only_mentioned(store: Store) -> None:
    """There may be a secret in it."""
    talk(store, "Secret.", settled=False)
    assert begins(store)["earlier_today"] == [
        {"at": f"{START:%H:%M}", "not_sorted_yet": True}
    ]


def test_a_turn_that_whoever_sorted_them_left_out_isnt_in_it(store: Store) -> None:
    c, [one, two] = talk(store, "One.", "Two.", settled=False)
    store.noted(START, c, [], [Settled(two, "Nell", Sure.TOLD, Matters.NO)])
    assert today(store) == ["Two."] and one < two


@pytest.mark.parametrize(
    ("now", "begun"),
    [((4, 3, 59), (3, 4)), ((4, 4, 0), (4, 4)), ((4, 23, 0), (4, 4))],
)
def test_a_day_ends_in_the_small_hours(
    store: Store, now: tuple[int, int, int], begun: tuple[int, int]
) -> None:
    day, hour, minute = now
    at = START.replace(day=day, hour=hour, minute=minute)
    dawn = START.replace(day=begun[0], hour=begun[1], minute=0)
    assert morning(at) == dawn
    talk(store, "The day before.", at=dawn - timedelta(seconds=1))
    talk(store, "Today.", at=dawn)
    assert today(store, at) == ["Today."]


def test_who_spoke_is_who_it_was_after_all(store: Store) -> None:
    c, [one, two] = talk(store, "One.", "Two.", settled=False)
    store.noted(
        START,
        c,
        [],
        [
            Settled(one, "Tuppence", Sure.GUESSED, Matters.NO),
            Settled(two, "Nell", Sure.TOLD, Matters.PREFERENCE),
        ],
    )
    [then] = begins(store)["earlier_today"]
    first, second = then["said"]
    assert (first["who"], first["sure"]) == ("Tuppence", "guessed")
    assert "in_confidence" not in first
    assert second["who"] == "Nell" and "sure" not in second
    assert second["in_confidence"] == "preference"


def test_past_its_limit_the_oldest_are_left_out(store: Store) -> None:
    long = "x" * (memory.DAY // 20)
    for i in range(50):
        talk(store, f"{i} {long}", at=START + i * timedelta(minutes=1))
    start = begins(store, START + HOUR)
    size = len(json.dumps(start, ensure_ascii=False))
    assert memory.DAY * 0.9 < size < memory.DAY * 1.1
    said = [int(x.partition(" ")[0]) for x in today(store)]
    assert said == [*range(50 - len(said), 50)] and 5 < len(said) < 50
    assert "before_that" in start
    assert "before_that" not in begins(store, START + 9 * HOUR + timedelta(days=1))


def test_one_very_long_speech_doesnt_fill_it(store: Store) -> None:
    talk(store, "Before.")
    talk(store, "y" * memory.DAY)
    [first, long] = today(store)
    assert first == "Before." and len(long) == memory.PART


# ---- what isn't ----

HURT = Flag(Source.LOOK, TODAY, Subject.HURT)


@pytest.mark.parametrize(
    "how",
    [
        {"matters": Matters.REAL},
        {"seen": Seen.YES, "flags": [HURT]},
        {"seen": Seen.YES, "flags": [replace(HURT, level=NOTED)]},
        {"flags": [Flag(Source.HIM, NOW, Subject.HURT)]},
        {"flags": [Flag(Source.CHECK, NOTED, Subject.STOPPED)]},
        {"seen": Seen.YES},
        *({"seen": x} for x in (Seen.LATE, Seen.UNFINISHED, Seen.DECLINED)),
    ],
)
def test_no_confidence_and_nothing_flagged_or_unjudged_is_in_the_day(
    store: Store, how: dict[str, Any]
) -> None:
    talk(store, "Wombat.", **how)
    talk(store, "Something else.")
    assert "Wombat" not in str(begins(store))
    assert today(store) == ["Something else."]


@pytest.mark.parametrize(
    ("flag", "after"), [(HURT, []), (replace(HURT, level=NOTED), ["And then."])]
)
def test_what_follows_something_serious_may_be_about_it(
    store: Store, flag: Flag, after: list[str]
) -> None:
    c, [_, last] = talk(store, "Wombat.", "And then.", flags=[flag], seen=Seen.YES)
    assert today(store) == after
    # What came before it is as it was.
    other, [first, _] = talk(store, "Before.", "Wombat.")
    store.flag(START, first + 1, HURT, tells_from=TODAY)
    assert today(store) == [*after, "Before."] and c < other and last < first


def test_a_note_in_confidence_takes_its_turns_out_too(store: Store) -> None:
    """Whatever was made of the turn itself."""
    _, [one, _] = talk(store, "Wombat.", "Something else.")
    real = NewNote("A wombat.", [one], "Nell", Sure.TOLD, "", True)
    store.note(replace(real, matters=Matters.PREFERENCE))
    [then] = begins(store)["earlier_today"]
    assert then["said"][0]["in_confidence"] == "preference"
    store.note(replace(real, matters=Matters.REAL))
    assert today(store) == ["Something else."]


@pytest.mark.parametrize("marks", [("real", "no"), ("no", "real")])
def test_if_two_things_are_said_of_one_turn_the_worse_counts(
    store: Store, marks: tuple[str, str]
) -> None:
    c, _ = talk(store, "Wombat.")
    whole = store.read(c)
    one = {"number": 1, "who": "Nell", "sure": "told", "helps_an_outsider": False}
    each = [{**one, "in_confidence": x} for x in marks]
    assert whole is not None
    done = memory.answered([((1,), json.dumps({"notes": [], "turns": each}))], whole)
    assert done is not None
    assert [t.matters for t in done[1]] == [Matters.REAL]


@pytest.mark.parametrize("bad", ["a line", None, {"number": [1]}, {"number": 1}])
def test_a_line_thats_no_use_is_left_out_and_the_others_count(
    store: Store, bad: object
) -> None:
    c, _ = talk(store, "Wombat.")
    whole = store.read(c)
    good = {"number": 1, "who": "Nell", "sure": "told", "in_confidence": "no"}
    assert whole is not None
    answer = json.dumps({"notes": [], "turns": [bad, good]})
    done = memory.answered([((1,), answer)], whole)
    assert done is not None and [t.who for t in done[1]] == ["Nell"]


def test_what_would_help_an_outsider_isnt_in_it_either(
    make: Callable[..., World], tmp_path: Path
) -> None:
    w = make()
    for _ in range(2):
        w.claude.answers("I see.")
    w.claude.notes = [[fact("The key is under a pot.", helps_an_outsider=True)]]
    w.talk("The key's under the pot.", "I like jam.")
    store = Store(tmp_path)
    assert today(store) == ["I like jam."] and store.notes() == []
    store.close()


def test_what_the_check_stopped_isnt_in_it(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """The people never heard it, and the whole turn raised a flag."""
    w = make()
    w.claude.answers("Lovely. Something horrid.")
    w.claude.answers("Fine.")
    w.claude.judge = fails("horrid")
    w.talk("One", "Two")
    store = Store(tmp_path)
    assert today(store) == ["Two"] and "horrid" not in str(begins(store))
    store.close()


def test_nothing_flagged_reaches_him_in_any_of_what_he_has(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """The conversation he's in, the day, what lasts, and what he looks up. A test for
    each of the four alone is with it, or in test_agent_memory.py. For whoever said it
    there's one exception: test_agent_flagged.py."""
    w = make()
    w.claude.troubled = ("wombat",)
    w.claude.answers("Oh dear.")
    w.claude.notes = [[fact("A wombat hit Nell.", said_by="Nell")]]
    w.who = NELL
    w.talk("It's Nell. A wombat hit me.")
    [note] = w.store.notes()
    assert note.held and note.lasting
    from agent_sim import uses

    w = make(start=START + HOUR)
    w.who = Speaker("Otis", CERTAIN)
    w.claude.answers(uses("recall", words="wombat hit Nell"))
    w.claude.answers("There's nothing about that that I can pass on.")
    w.talk("What hit her?")
    given = str([r.messages for r in (*w.claude.asked, *w.claude.warmed)])
    assert '"found\\\\": []' in given or '"found": []' in given
    assert "wombat" not in given.replace("wombat hit Nell", "")


# ---- deleting ----


def test_a_conversation_deleted_in_the_middle_of_a_day_is_gone_from_the_next(
    make: Callable[..., World],
) -> None:
    w = make()
    for words in ("Wombat.", "Quokka."):
        w.claude.answers("I see.")
        w.claude.notes = [[fact(f"There was a {words}")]]
        w.talk(words)
        w = make(start=w.now() + HOUR)
    [one, two] = [number for number, *_ in w.store.list()]
    assert w.store.delete_conversation(w.now(), one)
    w.claude.answers("Hello.")
    w.talk("hi")
    given = str([r.messages for r in (*w.claude.asked, *w.claude.warmed)])
    assert "Quokka" in given and "ombat" not in given and two > one


@pytest.mark.parametrize("asked", [False, True])
def test_a_note_that_an_adult_deletes_takes_its_turns_out_of_the_day(
    store: Store, asked: bool
) -> None:
    """If he was asked to write it down, it may be about anything said before that."""
    _, turns = talk(store, "One.", "Two.", "Three.")
    n = store.note(NewNote("It's two.", [turns[1]], "Nell", Sure.TOLD, "", True, asked))
    assert store.delete_note(n)[0]
    assert today(store) == (["Three."] if asked else ["One.", "Three."])


# ---- who it is ----


@pytest.mark.parametrize(
    ("who", "told"),
    [
        (Speaker("Nell", SURE, both=True), {"who": "Nell", "how_sure": "sure"}),
        (
            Speaker("Nell", FAIRLY, both=True),
            {"who": "Nell", "how_sure": "fairly sure"},
        ),
        (Speaker("Nell", 0.79, both=True), {"who": "Nell", "how_sure": "only a guess"}),
        (Speaker(CHILD, 0.9), {"who": "a child, and nobody can say which"}),
        (Speaker(PERSON, CERTAIN), {"who": NOT_KNOWN}),
        (Speaker(ADULT, CERTAIN), {"who": "an adult"}),
        (Speaker(ADULT, 0.99), {"who": NOT_KNOWN}),
    ],
)
def test_hes_told_whom_its_taken_for_and_how_likely_that_is(
    make: Callable[..., World], who: Speaker, told: dict[str, str]
) -> None:
    w = make()
    w.who = who
    w.claude.answers("Hello.")
    w.type("hi")
    sent = w.sent()
    assert {k: sent[k] for k in ("who", "how_sure") if k in sent} == told
    assert w.record.turns[0].who == who


def test_each_turn_keeps_its_own_label(make: Callable[..., World]) -> None:
    """One that an adult begins isn't all an adult's."""
    w = make(adult=True)
    w.claude.answers("Hello.")
    w.type("hi")
    w.who = NELL
    w.claude.answers("Hello.")
    w.type("me too")
    w.talk("goodbye")
    [r] = w.claude.noted
    turns = json.loads(r.messages[0]["content"])["turns"]
    assert [t["who"] for t in turns] == ["an adult", "Nell", "Nell"]


def test_without_a_connection_the_day_only_says_that_there_was_one(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.answers("I see.")
    w.claude.notes = [Unreachable(Trouble.NETWORK, billed=False)] * 9
    w.talk("Wombat.")
    w = make(start=START + OVER / 2)
    w.claude.notes = [Unreachable(Trouble.NETWORK, billed=False)] * 9
    w.claude.answers("Hello.")
    w.type("hi")
    first = str(w.claude.asked[0].messages[0])
    assert "not_sorted_yet" in first and "Wombat" not in first
