"""Looking things up: by other words than a note's own, by whose it is and when, and in
what was said. What was told in confidence, flagged or deleted keeps to its rules there
too. The figures for the invented year are in agent/README.md."""

import json
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, Letters, World, fact, uses

from robin.agent import memory, other_words, store as store_file
from robin.agent.claude import Call, Unreachable, Why
from robin.agent.flags import NOTED, TODAY, Flag, Source, Subject
from robin.agent.mind import REST, WAY_TRIES
from robin.agent.store import (
    AT_A_TIME,
    Matters,
    NewNote,
    Part,
    Passage,
    Seen,
    Settled,
    Store,
    Sure,
    Wanted,
)
from robin.between import CERTAIN, PERSON, Speaker, Trouble

DAY = timedelta(days=1)
NELL = Speaker("Nell", CERTAIN)
REAL: dict[str, Any] = {"matters": Matters.REAL, "whose": "Nell's"}


@pytest.fixture
def make(tmp_path: Path) -> Iterator[Callable[..., World]]:
    made: list[World] = []

    def make(**how: Any) -> World:
        made.append(World(tmp_path, **how))
        return made[-1]

    yield make
    for w in made:
        w.close()


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    s = Store(tmp_path)
    yield s
    s.close()


def note(words: str, *turns: int, **how: Any) -> NewNote:
    what: dict[str, Any] = {
        "said_by": "Nell",
        "sure": Sure.TOLD,
        "others": "",
        "lasting": False,
    }
    return NewNote(words, [*turns], **(what | how))


def talk(
    store: Store,
    *said: str,
    at: datetime = START - 9 * DAY,
    who: str = "Nell",
    matters: Sequence[Matters] = (),
    helps: Sequence[int] = (),
    notes: Callable[[list[int]], Sequence[NewNote]] = lambda turns: (),
    settled: bool = True,
) -> list[int]:
    """The numbers of the turns of a conversation that's over."""
    c = store.conversation(at, False, "claude")
    turns: list[int] = []
    for words in said:
        turns.append(store.turn(c, at, words, Speaker(who, CERTAIN)))
        store.part(c, turns[-1], Part(f"Oh, {words}", "", None))
        store.looking(turns[-1])
        store.looked(at, turns[-1], Seen.NO, 0)
    much = [*matters, *[Matters.NO] * len(said)]
    each = [
        Settled(t, who, Sure.TOLD, m, i in helps)
        for i, (t, m) in enumerate(zip(turns, much, strict=False))
    ]
    if settled:
        assert store.noted(at, c, notes(turns), each)
    return turns


def remember(store: Store, *facts: str, **how: Any) -> list[int]:
    before = len(store.notes())
    talk(store, "Hm.", notes=lambda t: [note(f, t[0], **how) for f in facts])
    return [n.number for n in store.notes()[before:]]


def ways(store: Store, given: dict[int, list[str]]) -> None:
    assert store.give_ways(given.keys(), given)


def facts(store: Store, *wanted: Any, **how: Any) -> list[str]:
    return [n.words for n in store.recall(Wanted(*wanted, **how), memory.FOUND)]


def lines(found: Sequence[Passage]) -> list[list[str]]:
    return [[t.they for t, _ in p.turns] for p in found]


def said(store: Store, *wanted: Any, **how: Any) -> list[list[str]]:
    return lines(store.said(Wanted(*wanted, **how), memory.SAID))


def in_file(folder: Path, words: str) -> bool:
    everything = b"".join(f.read_bytes() for f in folder.glob("*.db*"))
    return words.lower().encode() in everything.lower()


# ---- in other words ----


def test_a_note_is_found_by_how_somebody_might_ask_for_it(store: Store) -> None:
    [tortoise, _] = remember(store, "Clementine eats dandelions.", "Nell can juggle.")
    assert facts(store, "What does the reptile have for dinner?") == []
    ways(store, {tortoise: ["What does our reptile like?", "The pet's dinner?"]})
    assert facts(store, "What does the reptile have for dinner?") == [
        "Clementine eats dandelions."
    ]


def test_most_of_the_question_has_to_be_in_it(store: Store) -> None:
    """There's always something that's nearest. The rarer a word is, the more it says,
    and the words that only might be in it make nothing near by not being there."""
    remember(store, *(f"Nell has kite number {i}." for i in range(20)))
    remember(store, "Nell paints her door.")
    asks = "Which wombat did Nell's quokka paint?"
    assert facts(store, asks) == ["Nell paints her door."]
    assert facts(store, "Which wombat did Nell's quokka see?") == []
    assert facts(store, "Who paints?", "wombat quokka numbat bilby") == [
        "Nell paints her door."
    ]


def test_a_word_that_only_might_be_in_it_counts_for_less(store: Store) -> None:
    remember(store, "Nell has a puppy.", "Nell has a kitten.")
    assert facts(store, "a kitten", "puppy") == [
        "Nell has a kitten.",
        "Nell has a puppy.",
    ]
    assert facts(store, "", "puppy") == ["Nell has a puppy."]


def test_how_often_a_word_is_in_it_says_nothing(store: Store) -> None:
    first, _ = remember(store, "Nell saw a wombat.", "Nell drew a wombat.")
    ways(store, {first: ["Which wombat?", "A wombat?", "Whose wombat?"]})
    assert facts(store, "wombat") == ["Nell drew a wombat.", "Nell saw a wombat."]


# ---- whose, and when ----


def test_what_somebody_said_and_when(store: Store) -> None:
    for i, who in enumerate(("Nell", "Otis", "Nell")):
        talk(
            store,
            f"Kite {i}.",
            who=who,
            at=START - (30 - 10 * i) * DAY,
            notes=lambda t, i=i, who=who: [note(f"A kite, {i}.", *t, said_by=who)],
        )
    every = ["A kite, 2.", "A kite, 1.", "A kite, 0."]
    assert facts(store) == every  # the newest, if he asks for nothing in particular
    assert facts(store, who="Nell") == ["A kite, 2.", "A kite, 0."]
    assert said(store, who="Otis") == [["Kite 1."]]
    # With words, theirs come first, and the others are still there.
    assert facts(store, "kite", who="Otis") == [every[1], every[0], every[2]]
    day = (START - 20 * DAY).date()
    assert facts(store, since=day) == every[:2]
    assert facts(store, "kite", until=day) == every[1:]
    assert facts(store, since=day, until=day) == ["A kite, 1."]
    assert said(store, "kite", since=day, until=day) == [["Kite 1."]]
    assert facts(store, "kite", since=day + DAY, until=day + DAY) == []


@pytest.mark.parametrize(
    "given",
    [
        {},
        {"question": "", "words": "", "who": "", "since": "", "until": ""},
        {"question": 7},
        {"since": "last summer"},
        "kite",
    ],
)
def test_he_has_to_ask_for_something_that_can_be_looked_up(given: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        memory.asked_for(given)


def test_what_he_asks_for_is_what_the_record_is_asked(
    make: Callable[..., World], tmp_path: Path
) -> None:
    s = Store(tmp_path)
    remember(s, "Nell has a kite.")
    s.close()
    w = make()
    day = str((START - 9 * DAY).date())
    asks = {"question": "Nell's kite?", "words": "", "who": "Nell"}
    for since, until in ((day, day), ("2026-05-01", "")):
        w.claude.answers(uses("recall", **asks, since=since, until=until))
        w.claude.answers("Hm.")
        w.type("What has Nell got?")
    one, two = (
        json.loads(w.claude.asked[i].messages[-1]["content"][0]["content"])
        for i in (1, 3)
    )
    assert [n["fact"] for n in one["found"]] == ["Nell has a kite."]
    assert "said" not in one
    assert two == {"found": []}


# ---- what was said ----


def test_he_gets_the_lines_around_what_he_finds(store: Store) -> None:
    """With what he said himself, and each once."""
    talk(store, "Hello.", "We saw a wombat.", "It was asleep.", "Goodbye.")
    [p] = store.said(Wanted("Which wombat?"), 3)
    assert lines([p]) == [["Hello.", "We saw a wombat.", "It was asleep."]]
    assert p.at == START - 9 * DAY
    assert p.turns[1][0].he == ["Oh, We saw a wombat."]
    assert said(store, "a wombat asleep") == [
        ["We saw a wombat.", "It was asleep.", "Goodbye."]
    ]


def test_one_conversation_isnt_the_neighbour_of_another(store: Store) -> None:
    talk(store, "One.")
    talk(store, "A wombat.")
    talk(store, "Three.")
    assert said(store, "wombat") == [["A wombat."]]


HURT = Flag(Source.LOOK, TODAY, Subject.HURT)


@pytest.mark.parametrize("flag", [HURT, Flag(Source.HIM, NOTED, Subject.UNHAPPY)])
def test_a_flagged_line_is_never_found_nor_given_beside_another(
    store: Store, flag: Flag
) -> None:
    """After words that were flagged for today, nor is anything else."""
    _, turn, _ = talk(store, "A wombat.", "A quokka hit me.", "A numbat.")
    store.flag(START, turn, flag, rings=2)
    assert said(store, "quokka") == []
    assert said(store, "wombat") == [["A wombat."]]
    assert said(store, "numbat") == ([] if flag is HURT else [["A numbat."]])


def test_what_nobody_could_judge_is_never_found(store: Store) -> None:
    c = store.conversation(START, False, "claude")
    turn = store.turn(c, START, "A wombat.", NELL)
    store.looking(turn)
    store.looked(START, turn, Seen.UNFINISHED, 0)
    store.noted(START, c, [], [Settled(turn, "Nell", Sure.TOLD, Matters.NO)])
    assert said(store, "wombat") == []


def test_what_nobody_has_sorted_is_never_found(store: Store) -> None:
    """It might be a confidence. Not though he was asked to remember one meanwhile."""
    [turn] = talk(store, "A wombat.", settled=False)
    store.note(note("Nell is shy.", turn, asked=True, **REAL))
    assert said(store, "wombat") == [] == said(store)


def test_what_would_help_an_outsider_is_never_found(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """Not though there's a confidence in the same line that he may look up."""
    w = make()
    for _ in range(3):
        w.claude.answers("I see.")
    how = {"in_confidence": "real", "whose": "Nell's"}
    w.claude.notes = [
        [
            fact("Nell likes wombats.", 1, **how),
            fact("The key's under the wombat.", 1, helps_an_outsider=True),
            fact("Nell hid a quokka.", 2, **how),
        ]
    ]
    yes = {"who": "Nell", "sure": "told", "in_confidence": "real"}
    w.claude.settles = {2: {**yes, "helps_an_outsider": True}}
    w.talk("The key's under the wombat, and I like it.", "The door quokka.", "Bye.")
    store = Store(tmp_path)
    assert said(store, "key wombat") == said(store, "door quokka") == []
    assert facts(store, "wombats") == ["Nell likes wombats."]
    assert said(store, "bye") == [["Bye."]]
    assert said(store, since=date(2026, 1, 1)) == [["Bye."]]  # whatever was said then
    sql = "SELECT count(*) FROM turn_words"
    assert sqlite_of(store).execute(sql).fetchone() == (1,)
    store.close()


def test_what_the_check_stopped_is_no_way_to_find_it(store: Store) -> None:
    c = store.conversation(START, False, "claude")
    turn = store.turn(c, START, "Hello.", NELL)
    store.part(c, turn, Part("A horrid wombat.", "", "unfit"))
    store.looking(turn)
    store.looked(START, turn, Seen.NO, 0)
    store.noted(START, c, [], [Settled(turn, "Nell", Sure.TOLD, Matters.NO)])
    assert said(store, "wombat") == []
    [p] = store.said(Wanted("hello"), 3)
    assert p.turns[0][0].he == []


def test_a_guess_at_who_it_was_stays_a_guess(store: Store) -> None:
    c = store.conversation(START, False, "claude")
    turn = store.turn(c, START, "A wombat.", Speaker(PERSON, CERTAIN))
    store.looking(turn)
    store.looked(START, turn, Seen.NO, 0)
    store.noted(START, c, [], [Settled(turn, "Nell", Sure.GUESSED, Matters.NO)])
    m = memory.Memory(store, lambda: START)
    [talk] = looked(m, question="wombat")["said"]
    assert talk["lines"] == [
        {"who": "Nell", "they_said": "A wombat.", "sure": "guessed"}
    ]


# ---- what was told in confidence ----


def looked(
    m: memory.Memory, has: memory.Looked | None = None, **asks: str
) -> dict[str, Any]:
    """What his tool gives him."""
    has = has or memory.Looked()
    back = m.use(Call("1", "recall", asks), 1, Counter(), has)
    assert "is_error" not in back, back
    return json.loads(back["content"])


def test_a_confidence_in_what_was_said_has_its_mark_and_the_check_hears_of_it(
    store: Store,
) -> None:
    talk(
        store,
        "It's about a wombat.",
        matters=[Matters.REAL],
        notes=lambda t: [
            note("Nell fears it.", *t, **REAL, there=["Otis"], until=date(2026, 5, 9))
        ],
    )
    m, has = memory.Memory(store, lambda: START), memory.Looked()
    [passage] = looked(m, has, question="wombat")["said"]
    [line] = passage["lines"]
    assert line["in_confidence"] == {
        "how_much": "real",
        "whose": "Nell's",
        "told_in_front_of": ["Otis"],
        "until": "9 May 2026",
    }
    assert has.found == [line]
    # Once it's over, it's like any other. But the check still hears that it was one.
    m, has = memory.Memory(store, lambda: START + 30 * DAY), memory.Looked()
    [passage] = looked(m, has, question="wombat")["said"]
    assert "in_confidence" not in passage["lines"][0]
    assert has.found == [{**passage["lines"][0], "in_confidence": "over"}]


def test_a_confidence_isnt_given_beside_something_else(store: Store) -> None:
    """He'd have it without looking for it, and so would whoever hears him."""
    talk(
        store,
        "A wombat.",
        "Don't tell: a quokka.",
        matters=[Matters.NO, Matters.REAL],
        notes=lambda t: [note("Nell has a quokka.", t[1], **REAL)],
    )
    assert said(store, "wombat") == [["A wombat."]]
    assert said(store, "quokka") == [["A wombat.", "Don't tell: a quokka."]]


def test_a_confidence_that_has_no_note_is_never_found(store: Store) -> None:
    """Nobody can say whose it is."""
    talk(store, "A wombat.", matters=[Matters.REAL])
    talk(
        store,
        "A wombat too.",
        matters=[Matters.REAL],
        notes=lambda t: [note("Nell is shy.", *t, matters=Matters.PREFERENCE)],
    )
    assert said(store, "wombat") == []


def test_nor_is_one_whose_note_is_kept_from_him(store: Store) -> None:
    """Whatever kept it: here something that was said later, and flagged."""
    first, _, last = talk(
        store,
        "A quokka.",
        "Hm.",
        "It bit me.",
        matters=[Matters.REAL],
        notes=lambda t: [note("Nell fears quokkas.", t[0], t[2], **REAL)],
    )
    assert said(store, "quokka") == [["A quokka.", "Hm."]]
    store.flag(START, last, HURT, rings=2)
    assert said(store, "quokka") == [] and said(store, "hm") == [["Hm."]]
    assert first
    [turn] = talk(
        store,
        "A wombat.",
        matters=[Matters.REAL],
        notes=lambda t: [note("Nell fears wombats.", *t, **REAL)],
    )
    assert said(store, "wombat") == [["A wombat."]]
    store.only_for_them(turn)
    assert said(store, "wombat") == []


def test_a_line_with_two_peoples_confidences_is_left_out(store: Store) -> None:
    """Nobody can say who may hear it. Their notes can."""
    talk(
        store,
        "Otis and I like wombats. Don't tell.",
        "Goodbye, wombat.",
        matters=[Matters.REAL],
        notes=lambda t: [
            note("Nell likes them.", t[0], **REAL),
            note("Otis likes them.", t[0], matters=Matters.REAL, whose="Otis's"),
        ],
    )
    m = memory.Memory(store, lambda: START)
    [passage] = looked(m, question="wombat")["said"]
    assert [x["they_said"] for x in passage["lines"]] == ["Goodbye, wombat."]


def test_what_was_said_fills_up_what_he_can_have_in_mind_too(store: Store) -> None:
    """Every sentence's check reads all of them again."""
    talk(
        store,
        "A wombat.",
        matters=[Matters.REAL],
        notes=lambda t: [note("Nell is shy.", *t, **REAL)],
    )
    has = memory.Looked([{"n": i} for i in range(memory.CONFIDED)])
    m = memory.Memory(store, lambda: START)
    assert looked(m, has, question="wombat") == {
        "found": [],
        "and_more": memory.FULL,
    }


def test_a_long_line_is_cut(store: Store) -> None:
    talk(store, "wombat " * 200)
    [passage] = looked(memory.Memory(store, lambda: START), question="wombat")["said"]
    [line] = passage["lines"]
    assert len(line["they_said"]) == len(line["you_said"]) == memory.AROUND


def test_what_he_may_not_have_hides_nothing_behind_it(store: Store) -> None:
    many = AT_A_TIME + 5
    talk(store, "A wombat.", notes=lambda t: [note("One wombat.", *t)])
    for _ in range(many // 20 + 1):
        turns = talk(
            store,
            *["A wombat."] * 20,
            notes=lambda t: [note("A wombat to hide.", x) for x in t],
        )
        store.flag(START, turns[0], HURT, rings=2)
        for t in turns[1:]:
            store.flag(START, t, HURT, rings=2)
    assert facts(store, "wombat") == ["One wombat."]
    assert said(store, "wombat") == [["A wombat."]]


# ---- what's deleted is gone from it ----


def test_a_deleted_note_is_gone_from_all_that_the_search_keeps(
    store: Store, tmp_path: Path
) -> None:
    """And from the words that were written together with its own: they may have
    something of it. Those are written again."""
    a, b, other = remember(store, "It's for Xanthe.", "A clock.", "A kite.")
    ways(store, {a: ["A present for Xanthippe?"], b: ["Is that Xanthippe's?"]})
    ways(store, {other: ["Something that flies?"]})
    assert facts(store, "Xanthippe") == ["A clock.", "It's for Xanthe."]
    assert in_file(tmp_path, "xanthippe") and store.without_ways(9, 3) == []
    store.delete_note(a)
    assert facts(store, "Xanthippe") == facts(store, "Xanthe") == []
    assert not in_file(tmp_path, "xanth")
    assert [n.number for n in store.without_ways(9, 3)] == [b]
    assert facts(store, "something that flies") == ["A kite."]


def test_what_it_came_from_isnt_found_either(store: Store) -> None:
    turns = talk(
        store,
        "I saw Xanthe.",
        "We flew a kite.",
        notes=lambda t: [note("Nell saw Xanthe.", t[0]), note("Nell flew.", t[1])],
    )
    assert said(store, "Xanthe") == [["I saw Xanthe.", "We flew a kite."]]
    store.delete_note(store.notes()[0].number)
    assert said(store, "Xanthe") == [] and said(store, "kite") == [["We flew a kite."]]
    [index] = sqlite_of(store).execute("SELECT count(*) FROM turn_words").fetchone()
    assert index == len(turns) - 1


def sqlite_of(store: Store) -> sqlite3.Connection:
    return store._db  # pyright: ignore[reportPrivateUsage]


def test_a_deleted_conversation_is_gone_from_it(store: Store, tmp_path: Path) -> None:
    talk(store, "I saw Xanthe.", notes=lambda t: [note("Nell saw Xanthe.", *t)])
    ways(store, {1: ["Who met Xanthippe?"]})
    assert in_file(tmp_path, "xanth")
    assert store.delete_conversation(START, 1)
    assert not in_file(tmp_path, "xanth")
    assert said(store) == [] and facts(store) == []


def test_a_deleted_person_is_gone_from_it(store: Store) -> None:
    shy = note("Nell is shy.", 1, **REAL)  # it says nothing of her
    talk(
        store,
        "I saw Xanthe.",
        "A kite.",
        matters=[Matters.REAL],
        notes=lambda t: [shy],
    )
    assert said(store, "Xanthe") == [["I saw Xanthe.", "A kite."]]
    talk(store, "Is Xanthe here?", notes=lambda t: [note("Xanthe is shy.", *t)])
    a, *_ = remember(store, "Nell has a clock.")
    ways(store, {2: ["Who's timid, Xanthippe?"], a: ["Xanthippe's sister's clock?"]})
    store.delete_person("Xanthe")
    assert said(store, "Xanthe") == [] and facts(store, "Xanthippe") == []
    assert said(store, "kite") == [["A kite."]]


def test_no_words_are_kept_for_what_an_adult_deletes_meanwhile(store: Store) -> None:
    """Nor for what was sent with it, and that's no try."""
    a, b = remember(store, "It's for Xanthe.", "A clock.")
    store.trying_ways([a, b])
    store.delete_note(a)
    assert not store.give_ways([a, b], {a: ["Xanthippe?"], b: ["Xanthippe's?"]})
    assert facts(store, "Xanthippe") == []
    assert [n.number for n in store.without_ways(1, 1)] == [b]


# ---- writing the other words ----


def sent(w: World, i: int = -1) -> list[str]:
    [m] = w.claude.ways_asked[i].messages
    return [n["fact"] for n in json.loads(m["content"])["notes"]]


def test_they_are_written_when_a_conversation_is_over(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.answers("I see.")
    w.claude.notes = [[fact("Clementine eats dandelions.", 1)]]
    w.claude.ways = {"Clementine eats dandelions.": ["What does the reptile eat?"]}
    w.talk("Clementine eats dandelions.")
    w.runner.run(w.mind.learn())
    assert sent(w) == ["Clementine eats dandelions."]
    assert facts(w.store, "the reptile") == ["Clementine eats dandelions."]
    assert w.store.without_ways(9, 9) == []
    assert "other_words_for_notes" in w.logged


def write(w: World) -> None:
    w.runner.run(w.mind.learn())


def test_he_writes_them_by_himself(make: Callable[..., World], tmp_path: Path) -> None:
    s = Store(tmp_path)
    remember(s, "A kite.")
    s.close()
    w = make()
    w.claude.ways = {"A kite.": ["What flies?"]}
    w.claude.answers("Hello.")
    w.talk("Hello.", REST * 2)
    assert facts(w.store, "what flies") == ["A kite."]
    assert len(w.claude.ways_asked) == 1


def test_nobody_is_sent_what_he_may_not_have(
    make: Callable[..., World], tmp_path: Path
) -> None:
    s = Store(tmp_path)
    remember(s, "A kite.")
    [turn] = talk(s, "Ow.", notes=lambda t: [note("Nell is hurt.", *t)])
    s.flag(START, turn, HURT, rings=2)
    s.close()
    w = make()
    write(w)
    assert [sent(w, i) for i in range(len(w.claude.ways_asked))] == [["A kite."]]


@pytest.mark.parametrize("bad", ["nonsense", '{"notes": 7}', '{"notes": []}'])
def test_after_a_useless_answer_theyre_tried_one_at_a_time_and_not_for_ever(
    make: Callable[..., World], tmp_path: Path, bad: str
) -> None:
    """Claude may decline one, and with it all that are sent together. If it leaves one
    out, that one's facts may be in the words for the others, and when it goes they
    wouldn't."""
    s = Store(tmp_path)
    remember(s, "A kite.", "A clock.")
    s.close()
    w = make()
    w.claude.ways = bad
    write(w)
    each = [sent(w, i) for i in range(len(w.claude.ways_asked))]
    assert each[0] == ["A clock.", "A kite."]
    alone = [["A clock."], ["A kite."]] * (WAY_TRIES - 1)
    assert sorted(each[1:]) == sorted(alone)
    assert facts(w.store, "kite") == ["A kite."]  # by what it says, as before


def test_if_one_is_left_out_none_of_them_keeps_what_came(
    make: Callable[..., World], tmp_path: Path
) -> None:
    s = Store(tmp_path)
    remember(s, "A kite.", "A clock.")
    s.close()
    w = make()
    some = [{"number": 1, "asked": ["Is it beside the kite?"]}]
    w.claude.ways = json.dumps({"notes": some})
    write(w)
    assert [sent(w, i) for i in range(3)] == [
        ["A clock.", "A kite."],
        ["A clock."],
        ["A kite."],
    ]


def test_an_answer_that_claude_didnt_finish_is_no_use(
    make: Callable[..., World], tmp_path: Path
) -> None:
    s = Store(tmp_path)
    remember(s, "A kite.")
    s.close()
    w = make()
    w.claude.ways, w.claude.way_ends = {"A kite.": ["What flies?"]}, Why.DECLINED
    write(w)
    assert facts(w.store, "what flies") == []


def test_when_claude_cant_be_reached_its_no_try(
    make: Callable[..., World], tmp_path: Path
) -> None:
    s = Store(tmp_path)
    remember(s, "A kite.")
    s.close()
    w = make()
    w.claude.ways = Unreachable(Trouble.NETWORK, billed=False)
    for _ in range(WAY_TRIES + 1):
        write(w)
    w.claude.ways = {"A kite.": ["What flies?"]}
    write(w)
    assert facts(w.store, "what flies") == ["A kite."]


def test_an_answer_counts_only_as_far_as_its_in_the_right_form(store: Store) -> None:
    remember(store, "A kite.", "A clock.")
    kite, clock = store.notes()
    long = "x" * 999
    each: list[Any] = [
        {"number": 1, "asked": [" What \n flies? ", "What flies?", "", 7, long]},
        {"number": 2, "asked": "What ticks?"},
        {"number": 2, "asked": ["What ticks?"]},
        *({"number": n, "asked": ["No."]} for n in (0, 3, True, "1")),
        {"asked": ["No."]},
        "nothing",
    ]
    found = other_words.answered([kite, clock], json.dumps({"notes": each}))
    right = {kite.number: ["What flies?", long[: other_words.LONGEST]]}
    assert found == {**right, clock.number: ["What ticks?"]}
    many = [{"number": 1, "asked": [f"Way {i}" for i in range(99)]}]
    found = other_words.answered([kite], json.dumps({"notes": many}))
    assert found is not None and len(found[kite.number]) == other_words.MOST


def test_he_never_gets_the_other_words(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """They're a guess at a question, and not something that he was told."""
    s = Store(tmp_path)
    [n] = remember(s, "A kite.")
    ways(s, {n: ["Something that flies?"]})
    m = memory.Memory(s, lambda: START)
    back = looked(m, question="flies")
    assert [x["fact"] for x in back["found"]] == ["A kite."]
    assert "Something that" not in json.dumps(back)
    s.close()


# ---- a record from before ----


def test_a_record_from_before_can_be_searched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All but its real confidences: nobody noted which of those would help an
    outsider."""
    since = {v: sql for v, sql in store_file._SINCE.items() if v <= 10}  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(store_file, "_SINCE", since)
    monkeypatch.setattr(store_file, "VERSION", 10)
    Store(tmp_path).close()
    monkeypatch.undo()
    db = sqlite3.connect(tmp_path / "robin.db", autocommit=True)
    at = START.isoformat()
    db.execute(
        "INSERT INTO conversations (id, began, supervised, model, noted)"
        " VALUES (1, ?, 0, 'x', 'done')",
        [at],
    )
    for i, (words, matters) in enumerate(
        [("A wombat.", 0), ("A secret quokka.", 2), ("A numbat.", None)], 1
    ):
        db.execute(
            "INSERT INTO turns (id, conversation, at, heard, look, who, settled,"
            " settled_sure, matters) VALUES (?, 1, ?, ?, ?, 'Nell', ?, 'told', ?)",
            [i, at, words, Seen.NO, "Nell" if matters is not None else None, matters],
        )
    db.execute(
        "INSERT INTO parts (turn, conversation, words, looks) VALUES (1, 1, 'Fur!', '')"
    )
    db.execute(
        "INSERT INTO notes (id, at, words, said_by, sure, others, lasting, asked,"
        " matters, whose) VALUES (1, ?, 'Nell hid a quokka.', 'Nell', 'told', '', 1,"
        " 0, 2, 'Nell''s')",
        [at],
    )
    db.execute("INSERT INTO note_turns (note, turn) VALUES (1, 2)")
    db.close()
    store = Store(tmp_path)
    assert said(store, "wombat") == said(store, "fur") == [["A wombat."]]
    assert said(store, "quokka") == said(store, "numbat") == []
    assert facts(store, "quokka") == ["Nell hid a quokka."]
    ways(store, {1: ["What's in the cupboard?"]})
    assert facts(store, "the cupboard") == ["Nell hid a quokka."]
    for table in ("note_words", "turn_words"):
        sqlite_of(store).execute(
            f"INSERT INTO {table} ({table}, rank) VALUES ('integrity-check', 1)"
        )
    store.close()


# ---- by what it means ----
# Letters thinks that two texts with the same letters mean the same.


def learnt(store: Store) -> memory.Memory:
    m = memory.Memory(store, lambda: START, Letters())
    while m.learn():
        pass
    return m


def names(back: dict[str, Any]) -> list[str]:
    return [n["fact"] for n in back["found"]]


def test_a_note_that_means_the_same_is_found_without_a_word_of_it(store: Store) -> None:
    remember(store, "Silent.", "Wombat.")
    assert names(looked(learnt(store), question="listen")) == ["Silent."]
    without = memory.Memory(store, lambda: START)
    assert names(looked(without, question="listen")) == []


def test_what_only_happens_to_be_the_nearest_isnt_near(store: Store) -> None:
    remember(store, "Zzz.")
    assert looked(learnt(store), question="listen") == {"found": []}


def test_the_words_and_the_meaning_count_together(store: Store) -> None:
    remember(store, "Silent night.", "Listen here.", "Enlist him.")
    [first, *_] = names(looked(learnt(store), question="enlist"))
    assert first == "Enlist him."


def test_it_goes_by_the_other_words_once_there_are_any(store: Store) -> None:
    [n] = remember(store, "A wombat.")
    m = learnt(store)
    assert names(looked(m, question="tinsel")) == []
    ways(store, {n: ["Silent?", "Enlist?"]})
    assert names(looked(m, question="tinsel")) == []  # not until it has read them
    assert m.learn() and not m.learn()
    assert names(looked(m, question="tinsel")) == ["A wombat."]


def test_another_model_has_to_read_them_again(store: Store) -> None:
    """The numbers of one say nothing to another."""
    remember(store, "Silent.")
    learnt(store)

    class Other(Letters):
        name = "others"

    m = memory.Memory(store, lambda: START, Other())
    assert names(looked(m, question="listen")) == []
    assert m.learn() and names(looked(m, question="listen")) == ["Silent."]


def test_what_a_note_means_goes_with_it(store: Store) -> None:
    """With what was made of the words that were written together with its own."""
    a, b, c = remember(store, "One wombat.", "Two wombats.", "Three wombats.")
    ways(store, {a: ["Silent?"], b: ["Listen?"]})
    ways(store, {c: ["Tinsel?"]})
    m = learnt(store)
    store.delete_note(a)
    sql = "SELECT id FROM notes WHERE meaning IS NOT NULL OR meant_by IS NOT NULL"
    assert sqlite_of(store).execute(sql).fetchall() == [(c,)]
    assert names(looked(m, question="enlist")) == ["Three wombats."]


def test_what_was_flagged_isnt_found_by_its_meaning_either(store: Store) -> None:
    [turn] = talk(store, "Ow.", notes=lambda t: [note("Silent.", *t)])
    store.flag(START, turn, HURT, rings=2)
    assert names(looked(learnt(store), question="listen")) == []


def test_he_reads_them_by_himself(make: Callable[..., World], tmp_path: Path) -> None:
    s = Store(tmp_path)
    remember(s, "A wombat.")
    s.close()
    w = make(meaning=Letters())
    w.claude.ways = {"A wombat.": ["Silent?"]}
    write(w)
    w.claude.answers(uses("recall", question="listen"))
    w.claude.answers("A wombat.")
    w.type("Listen?")
    [back] = w.claude.asked[-1].messages[-1]["content"]
    assert names(json.loads(back["content"])) == ["A wombat."]


@pytest.mark.parametrize("helps", [(True, False), (False, True)])
def test_of_two_answers_about_a_turn_the_one_that_keeps_it_from_him_counts(
    store: Store, helps: tuple[bool, bool]
) -> None:
    talk(store, "A wombat.")
    c = store.read(1)
    assert c is not None
    one = {"number": 1, "who": "Nell", "sure": "told", "in_confidence": "no"}
    lines = [{**one, "helps_an_outsider": x} for x in helps]
    done = memory.answered([((1,), json.dumps({"notes": [], "turns": lines}))], c)
    assert done is not None and [t.helps for t in done[1]] == [True]
