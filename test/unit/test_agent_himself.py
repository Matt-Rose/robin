"""His own page: what he did with people, what he said he'd do, and what happened to
him. That only what really happened gets there, that nobody's confidence does, and that
it goes when it's deleted."""

import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, World, plainly, uses

from robin.agent import dream, memory, night, put_right
from robin.agent.desk import RealDesk
from robin.agent.flags import TODAY, Flag, Source, Subject
from robin.agent.life import CANNOT, Life
from robin.agent.memory import answered
from robin.agent.pages import Met, Pages
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.store import (
    HIMSELF,
    NOT_HIS,
    His,
    Matters,
    NewNote,
    Note,
    Part,
    Seen,
    Store,
    Sure,
)
from robin.between import CERTAIN, Fault, Speaker
from robin.body import faults

DAY = timedelta(days=1)
TONIGHT = START.date()
NELL, OTIS = Speaker("Nell", CERTAIN), Speaker("Otis", CERTAIN)
CHESS = "Robin played chess with Otis, and Otis won."
REMEMBERS = [
    *("fact", "said_by", "sure", "in_confidence", "whose", "told_in_front_of"),
    *("until", "helps_an_outsider"),
]
ASK = "Robin told Nell that it would ask her how the fair was."


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    s = Store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def make(tmp_path: Path) -> Iterator[Callable[..., World]]:
    made: list[World] = []

    def make(**how: Any) -> World:
        made.append(World(tmp_path, **how))
        made[-1].claude.dreams = plainly
        return made[-1]

    yield make
    for w in made:
        w.close()


# ---- what's taken from a conversation ----


def talk(s: Store, *said: tuple[str, str], who: Speaker = OTIS) -> int:
    """What they said, and what he answered. A "!" before that is what was stopped."""
    c = s.conversation(START - DAY, False, "claude")
    for they, he in said:
        turn = s.turn(c, START - DAY, they, who)
        why = "a rule" if he.startswith("!") else None
        s.part(c, turn, Part(he.lstrip("!"), "", why))
        s.looking(turn)
        s.looked(START - DAY, turn, Seen.NO, 0)
        s.ended(turn, "he answered", 1.0, 0)
    return c


def own(fact: str, its_words: str, *turns: int, **how: Any) -> dict[str, Any]:
    what: dict[str, Any] = {
        "fact": fact,
        "what": "did",
        "turns": [*turns],
        "its_words": its_words,
        "others_there": "Otis",
        "in_confidence": "no",
        "helps_an_outsider": False,
        "lasting": True,
    }
    return what | how


def theirs(fact: str, *turns: int, **how: Any) -> dict[str, Any]:
    one = own(fact, "", *turns) | {"said_by": "Otis", "sure": "told"}
    one |= {"whose": "", "told_in_front_of": [], "until": ""}
    del one["what"], one["its_words"]
    return one | how


def taken(
    s: Store,
    c: int,
    *its: dict[str, Any],
    notes: Sequence[dict[str, Any]] = (),
    marks: Sequence[str] | None = None,
    outsider: bool = False,
) -> Sequence[NewNote]:
    """What comes of it. `marks`: how private each turn is, or None for one that was
    left out."""
    conversation = s.read(c)
    assert conversation is not None
    many = len(conversation.turns)
    turns = [
        {
            "number": i,
            "who": "Otis",
            "sure": "told",
            "in_confidence": much,
            "helps_an_outsider": outsider,
        }
        for i, much in enumerate(marks or ["no"] * many, 1)
        if much
    ]
    text = json.dumps({"turns": turns, "notes": [*notes], "its_own": [*its]})
    private = s.private_until(c)
    found = answered([(range(1, many + 1), text)], conversation, private)
    assert found is not None
    return found[0]


def test_what_he_did_and_what_he_said_hed_do_are_notes_of_his_own(store: Store) -> None:
    c = talk(
        store,
        ("Checkmate!", "You've won. Well played, Otis!"),
        ("Bye", "I'll ask Nell."),
    )
    [did, will] = taken(
        store,
        c,
        own(CHESS, "well played otis", 1),
        own(ASK, "I'll ask Nell", 2, what="promised"),
    )
    assert (did.words, did.his, did.said_by) == (CHESS, His.DID, HIMSELF)
    assert (will.words, will.his) == (ASK, His.PROMISED)
    assert did.matters is will.matters is Matters.NO


@pytest.mark.parametrize(
    "quote",
    [
        "I'll take you to the moon",  # nobody said it
        "you promised me a story",  # he didn't
        "of course I did",  # and nobody heard that
        "comes round tomorrow",  # nor is it in the turns that it's said to be from
        "",
        None,
        "…",  # no words at all, as in what was stopped
        "I",  # that's in nearly everything
        "I don't",
        "Did I",  # that's one word more, and only half of what he said there
    ],
)
def test_it_has_to_be_in_his_own_words_and_somebody_heard_them(
    store: Store, quote: str | None
) -> None:
    c = talk(
        store,
        ("You promised me a story", "Did I? I don't remember."),
        ("You did!", "!Of course I did."),
        ("When, then?", "When Nell comes round tomorrow."),
    )
    assert taken(store, c, own("A story.", quote, 1, 2, what="promised")) == []  # type: ignore[arg-type]
    assert taken(store, c, own("A story.", "I don't remember", 1, 2)) != []


@pytest.mark.parametrize(
    "bad", [{"what": "felt"}, {"what": None}, {"turns": []}, {"helps_an_outsider": 1}]
)
def test_one_thats_no_use_is_left_out(store: Store, bad: dict[str, Any]) -> None:
    c = talk(store, ("Checkmate!", "Well played!"))
    good = own(CHESS, "Well played", 1)
    assert [n.words for n in taken(store, c, good | bad, good)][-1:] == (
        [] if "helps_an_outsider" in bad else [CHESS]
    )


def test_an_answer_from_before_he_had_a_page_still_counts(store: Store) -> None:
    c = talk(store, ("I've a kite", "Lovely!"))
    conversation = store.read(c)
    assert conversation is not None
    old = json.dumps({"turns": [], "notes": [theirs("Otis has a kite.", 1)]})
    found = answered([([1], old)], conversation)
    assert found is not None and [n.words for n in found[0]] == ["Otis has a kite."]


FOR_HIMSELF = "Robin told Otis that it would keep something to itself."
SWIM = "Otis can't swim."


def test_what_he_did_while_somebody_told_him_a_secret_isnt_kept(store: Store) -> None:
    """Or it would show that there is one."""
    c = talk(store, ("I can't swim", "I'll keep that to myself."), ("Bye", "Bye now!"))
    ours = own(FOR_HIMSELF, "keep that to myself", 1, what="promised")
    real, no = {"in_confidence": "real", "whose": "Otis"}, ["no", "no"]
    assert len(taken(store, c, ours)) == 1
    secret = theirs(SWIM, 1, **real)
    assert [n.words for n in taken(store, c, ours, notes=[secret])] == [SWIM]
    # A party that's secret for a week, and something that's secret for good.
    party = theirs("Nell's party is on 9 May.", 1, **real | {"until": "2026-05-09"})
    for some in ([party, secret], [secret, party]):
        assert len(taken(store, c, ours, notes=some)) == 2
    assert taken(store, c, ours, marks=["real", "no"]) == []
    assert taken(store, c, ours, marks=["", "no"]) == []  # nobody has judged that one
    assert taken(store, c, ours | {"in_confidence": "real"}, marks=no) == []
    assert taken(store, c, ours | {"in_confidence": "I think so"}, marks=no) == []
    # What was said in another turn isn't in it.
    bye = own("Robin said goodbye.", "Bye now", 2)
    [_, n] = taken(store, c, bye, notes=[secret], marks=["real", "no"])
    assert n.matters is Matters.NO


def test_if_he_was_asked_to_remember_a_secret_nothing_before_that_is_kept(
    store: Store,
) -> None:
    """It may be about any of it, and whoever takes the notes isn't told that it is."""
    c = talk(
        store,
        ("Guess whom I fancy", "I can't guess that."),
        ("Remember that I fancy Zuri", "I won't tell anybody."),
        ("Checkmate!", "Well played, Otis!"),
    )
    conversation = store.read(c)
    assert conversation is not None and store.private_until(c) == 0
    asked = conversation.turns[1].number
    its: dict[str, Any] = {"asked": True, "matters": Matters.REAL, "whose": "Otis"}
    note = NewNote("Otis fancies Zuri.", [asked], "Otis", Sure.TOLD, "", True, **its)
    store.note(note)
    both = own("Robin guessed.", "I can't guess", 1), own(CHESS, "Well played, Otis", 3)
    assert store.private_until(c) == asked
    assert [n.words for n in taken(store, c, *both)] == [CHESS]


def test_whoever_takes_the_notes_neednt_know_that_he_was_asked(
    make: Callable[..., World],
) -> None:
    w = make()
    w.who = OTIS
    fancies = theirs("Otis fancies Zuri.", 1, in_confidence="real", whose="Otis")
    asks = {k: v for k, v in fancies.items() if k in REMEMBERS}
    for says in "I can't guess that.", uses("remember", **asks), "I won't tell.":
        w.claude.answers(says)

    def takes(asked: dict[str, Any]) -> str:
        turns = [
            {"number": t["number"], "who": "Otis", "sure": "told"}
            | {"in_confidence": "no", "helps_an_outsider": False}
            for t in asked["turns"]
        ]
        its = [own("Robin tried to guess.", "I can't guess that", 1)]
        return json.dumps({"turns": turns, "notes": [], "its_own": its})

    w.claude.takes_notes = takes
    w.talk("Guess whom I fancy!", "Zuri. Remember that!", "goodbye")
    assert [n.words for n in w.store.notes()] == ["Otis fancies Zuri."]


def test_a_secret_counts_even_if_its_note_is_no_use(store: Store) -> None:
    c = talk(store, ("I can't swim", "I'll keep that to myself."))
    ours = own(FOR_HIMSELF, "keep that to myself", 1)
    real = theirs("x" * (memory.LONGEST + 1), 1, in_confidence="real", whose="Otis")
    assert taken(store, c, ours, notes=[real]) == []
    chat = [theirs(f"Fact {i}.", 1) for i in range(memory.MOST)]
    lost = theirs(SWIM, 1, 99, in_confidence="real", whose="Otis")  # there's no 99
    assert taken(store, c, ours, notes=[lost]) == []
    late = theirs(SWIM, 1, in_confidence="real", whose="Otis")
    assert len(taken(store, c, ours, notes=[*chat, late])) == memory.MOST


def test_so_does_something_that_he_was_asked_to_remember_for_them(store: Store) -> None:
    c = talk(store, ("I've a bear. Don't say!", "I'll remember your bear, Otis."))
    conversation = store.read(c)
    assert conversation is not None
    its: dict[str, Any] = {"asked": True, "matters": Matters.PREFERENCE}
    turn = conversation.turns[0].number
    store.note(NewNote("A bear.", [turn], "Otis", Sure.TOLD, "", True, **its))
    ours = own("Robin told Otis that it'd remember.", "I'll remember your bear", 1)
    assert taken(store, c, ours) == []


def test_what_was_said_is_found_though_he_did_something_then(store: Store) -> None:
    c = talk(store, ("I still watch Teletubbies", "I like them too, Otis."))
    conversation = store.read(c)
    assert conversation is not None
    prefers = {"in_confidence": "preference", "whose": "Otis's"}
    note = theirs("Otis watches Teletubbies.", 1, **prefers)
    ours = own("Robin told Otis that it likes them.", "I like them too", 1)
    mark = {"number": 1, "who": "Otis", "sure": "told", "helps_an_outsider": False}
    mark |= {"in_confidence": "preference"}
    text = json.dumps({"turns": [mark], "notes": [note], "its_own": [ours]})
    found = answered([([1], text)], conversation)
    assert found is not None and len(found[0]) == 2
    assert store.noted(START, c, *found)
    [[x]] = [p.lines for p in store.said(memory.Wanted("Teletubbies"), 5)]
    given = memory._then(x, TONIGHT)  # pyright: ignore[reportPrivateUsage]
    assert given and given["in_confidence"]["whose"] == "Otis's"


def test_what_somebody_would_rather_not_have_repeated_is_theirs(store: Store) -> None:
    """Never his own, or he might take it for his to tell."""
    c = talk(store, ("I'm no good at chess", "You'll get better, Otis."))
    ours = own("Robin told Otis that he'd get better.", "you'll get better", 1)
    [n] = taken(store, c, ours, marks=["preference"])
    assert (n.matters, n.whose, n.until) == (Matters.PREFERENCE, "Otis", None)
    said = theirs("Otis is no good at chess.", 1, in_confidence="preference")
    [_, n] = taken(store, c, ours, notes=[said | {"whose": "Otis's"}])
    assert n.whose == "Otis's"


def test_whoever_he_did_it_with_is_on_it_whatever_was_written(store: Store) -> None:
    c = talk(store, ("Once upon a time", "Captain Bolt set sail."))
    story = own("Robin made up Captain Bolt.", "Captain Bolt set", 1, others_there="")
    [n] = taken(store, c, story)
    assert n.others == "Otis"
    assert store.noted(START, c, [n])
    assert store.delete_person("Otis") == 1


def test_if_what_was_said_there_would_help_an_outsider_he_did_nothing(
    store: Store,
) -> None:
    c = talk(store, ("The key's under the pot", "I'll forget that."))
    ours = own("Robin told Otis that it would forget it.", "I'll forget that", 1)
    key = theirs("The key is under the pot.", 1, helps_an_outsider=True)
    assert taken(store, c, ours) != []
    assert taken(store, c, ours, notes=[key]) == []
    assert taken(store, c, ours, outsider=True) == []  # only the turn's mark says so


# ---- his page ----


def tell(
    s: Store,
    *facts: str,
    his: His = His.DID,
    at: datetime = START - DAY,
    others: str = "",
    **how: Any,
) -> list[int]:
    found: list[int] = []
    for words in facts:
        c = s.conversation(at, False, "claude")
        turn = s.turn(c, at, "Hm.", OTIS)
        s.looking(turn)
        s.looked(at, turn, Seen.NO, 0)
        by = HIMSELF if his else "Otis"
        n = NewNote(words, [turn], by, Sure.TOLD, others, True, his=his, **how)
        assert s.noted(at, c, [n])
        found.append(s.notes()[-1].number)
    return found


def page(s: Store, today: date = TONIGHT) -> list[str]:
    return [x.words for x in s.page_about(today, s.himself)]


def dreams(w: World) -> None:
    w.runner.run(w.mind.dream())


FIRST = "Robin talked with people here for the first time on 3 May 2026."


def test_at_night_he_writes_a_page_of_his_own(make: Callable[..., World]) -> None:
    w = make()
    tell(w.store, CHESS, ASK)
    tell(w.store, "Otis has a kite.", his=His.NO)
    dreams(w)
    assert page(w.store) == [CHESS, ASK, FIRST]
    # Written as it's said to write his, and not as anybody else's is.
    rules = load_prompts().dreams.himself
    assert any(rules in str(x) or rules == x for x in w.claude.dream_rules.values())
    begins = Pages(w.store, w.now).start()
    assert begins["what_you_did"]["lines"] == [CHESS, ASK, FIRST]
    assert "Robin" not in [p["name"] for p in begins["people"]]


def test_with_nothing_of_his_own_there_is_no_page(make: Callable[..., World]) -> None:
    w = make()
    tell(w.store, "Otis has a kite.", his=His.NO)
    dreams(w)
    assert page(w.store) == [] and "what_you_did" not in Pages(w.store, w.now).start()


def test_no_confidence_is_sent_to_whoever_writes_it(make: Callable[..., World]) -> None:
    w = make()
    secret: dict[str, Any] = {"matters": Matters.REAL, "whose": "Otis's"}
    tell(w.store, "Robin promised to say nothing of the bracelet.", **secret)
    [n] = tell(w.store, "Robin told Otis whom to ring.")
    tell(w.store, CHESS)
    c = w.store.read(
        next(x.conversation or 0 for x in w.store.notes() if x.number == n)
    )
    assert c is not None
    w.store.flag(START, c.turns[0].number, Flag(Source.LOOK, TODAY, Subject.HURT), 2)
    dreams(w)
    assert page(w.store) == [CHESS, FIRST]
    sent = json.dumps(w.claude.dreamt)
    assert "bracelet" not in sent and "whom to ring" not in sent


def test_what_was_flagged_only_later_goes_from_it(make: Callable[..., World]) -> None:
    w = make()
    tell(w.store, CHESS)
    dreams(w)
    c = w.store.read(1)
    assert c is not None and page(w.store) == [CHESS, FIRST]
    w.store.flag(START, c.turns[0].number, Flag(Source.LOOK, TODAY, Subject.HURT), 2)
    assert page(w.store) == [FIRST]


@pytest.mark.parametrize("whole", [False, True])
def test_whats_deleted_is_off_at_once(make: Callable[..., World], whole: bool) -> None:
    w = make()
    game = "Robin lost at draughts."
    [n, _] = tell(w.store, CHESS, game, others="Otis")
    tell(w.store, ASK)
    dreams(w)
    assert len(page(w.store)) == 4
    if whole:  # what he did with somebody is about them too
        assert w.store.delete_person("Otis") == 2
    else:
        w.store.delete_note(n)
    assert page(w.store) == [*([] if whole else [game]), ASK, FIRST]


def test_nobody_is_ever_taken_for_him(make: Callable[..., World]) -> None:
    """The memories that he's in have his name, and people say it all day."""
    w = make()
    tell(w.store, CHESS)
    dreams(w)
    assert [p.name for p in w.store.people(TONIGHT)] == ["Otis"]
    told, _ = Pages(w.store, w.now).told("Robin, who won?", NELL, [], Met())
    assert told == {}
    assert "nobody like that" in Pages(w.store, w.now).about(Met(), 0, "Robin")


def test_somebody_else_may_have_his_name() -> None:
    def sorts(his: His) -> Sequence[str]:
        with_him = _note("Robin plays the harp.", his)
        a = dream.to_sort(TONIGHT, [with_him], [], [], "", "")
        found = dream.as_sorted(a, json.dumps(plainly("sort", _sent(a))), [])
        assert found is not None
        return [who.name for who, _ in found.people]

    assert sorts(His.NO) == ["Robin"] and sorts(His.DID) == []


def _sent(a: dream.Asked) -> dict[str, Any]:
    return json.loads(a.request.messages[0]["content"])


def _note(words: str, his: His) -> Note:
    return Note(
        *(1, START, words, "Otis", Sure.TOLD, "", True, Matters.NO, "", (), None),
        *(False, 1),
        his=his,
    )


def test_what_he_did_is_on_no_page_of_somebody_elses_with_his_name(
    make: Callable[..., World],
) -> None:
    w = make()
    s = w.store
    tell(s, "Robin plays the harp.", his=His.NO)
    dreams(w)
    [harpist] = [p for p in s.people(TONIGHT) if p.name == "Robin"]
    w.wait(DAY.total_seconds())
    today, at = TONIGHT + DAY, w.now() - timedelta(hours=20)
    tell(s, CHESS, at=at)
    put_right.put_right(s, w.now(), "Robin won.", str(s.himself), [])
    dreams(w)
    lines = [x.words for x in s.page_about(today, harpist.number)]
    assert lines == ["Robin plays the harp."]
    assert {CHESS, "Robin won."} <= {*page(s, today)}
    assert len([p for p in s.people(today) if p.name == "Robin"]) == 1
    assert s.delete_person("Robin") == 1  # and he keeps what he did
    assert {CHESS, "Robin won."} <= {*page(s, today)}


def test_an_adults_line_about_him_makes_nobody_else(make: Callable[..., World]) -> None:
    w = make()
    tell(w.store, CHESS)
    dreams(w)
    put_right.put_right(w.store, w.now(), "Robin won that game.", "Robin", [])
    w.wait(DAY.total_seconds())
    dreams(w)
    assert [p.name for p in w.store.people(TONIGHT + DAY)] == ["Otis"]


def test_whats_sorted_only_later_still_gets_there(make: Callable[..., World]) -> None:
    """Nobody has looked at that turn yet, and until then it's kept from everybody."""
    w = make()
    tell(w.store, CHESS)
    [n] = tell(w.store, ASK, his=His.PROMISED)
    c = next(x.conversation or 0 for x in w.store.notes() if x.number == n)
    turn = w.store.read(c)
    assert turn is not None
    number = turn.turns[0].number
    w.store.looking(number)
    dreams(w)
    assert ASK not in page(w.store)
    w.store.looked(w.now(), number, Seen.NO, 0)
    w.wait(DAY.total_seconds())
    dreams(w)
    assert ASK in page(w.store, TONIGHT + DAY)


@pytest.mark.parametrize(
    ("words", "by", "closes"),
    [
        ("Robin asked her.", HIMSELF, True),
        ("Nell says that it needn't.", "Nell", True),
        ("Otis says that Robin has asked Nell.", "Otis", False),
        ("Robin needn't.", "somebody", False),
    ],
)
def test_who_can_say_that_its_done(words: str, by: str, closes: bool) -> None:
    old = replace(_note(ASK, His.PROMISED), at=START - DAY, said_by=HIMSELF)
    his = His.DID if by == HIMSELF else His.NO
    new = replace(_note(words, his), number=2, said_by=by)
    a = dream.to_sort(TONIGHT, [new], [old], [], "", "")
    [older] = _sent(a)["older"]
    [sent] = _sent(a)["memories"]
    line: dict[str, Any] = {"number": sent["number"], "day": "", "month": ""}
    line |= {"every_year": False, "instead_of": [older["number"]]}
    found = dream.as_sorted(a, json.dumps({"people": [], "memories": [line]}), [])
    assert found is not None
    assert [*found.notes[2].instead] == ([1] if closes else [])


def test_each_part_of_a_long_conversation_has_its_own(store: Store) -> None:
    """Whoever takes the notes of the second part is told what came before it, and may
    write that down again."""
    c = talk(
        store, ("Checkmate!", "Well played, Otis!"), ("Bye", "Goodbye then, Otis.")
    )
    conversation = store.read(c)
    assert conversation is not None
    marks = [
        {"number": i, "who": "Otis", "sure": "told", "in_confidence": "no"}
        | {"helps_an_outsider": False}
        for i in (1, 2)
    ]
    its = [own(CHESS, "Well played, Otis", 1)]
    text = json.dumps({"turns": marks, "notes": [], "its_own": its})
    found = answered([([1], text), ([2], text)], conversation)
    assert found is not None and [n.words for n in found[0]] == [CHESS]


@pytest.mark.parametrize("his", [His.DID, His.NO])
@pytest.mark.parametrize("same", [True, False])
def test_it_may_have_begun_before_he_promised_it(his: His, same: bool) -> None:
    """A game, then a promise, and then what he promised, all told in one note. Or they
    didn't want it any more. Only one of the two can take the other's place."""
    promise = replace(_note(ASK, His.PROMISED), number=2, said_by=HIMSELF)
    other = replace(promise, number=1, at=START - timedelta(hours=1), his=his)
    other = replace(other, said_by="Nell", conversation=1 if same else 2)
    a = dream.to_sort(TONIGHT, [other, promise], [], [], "", "")
    both = [m["number"] for m in _sent(a)["memories"]]
    lines = [
        {"number": i, "day": "", "month": "", "every_year": False}
        | {"instead_of": [x for x in both if x != i]}
        for i in both
    ]
    found = dream.as_sorted(a, json.dumps({"people": [], "memories": lines}), [])
    assert found is not None
    taken = {n: [*x.instead] for n, x in found.notes.items()}
    assert taken == ({1: [2], 2: []} if same else {1: [], 2: [1]})


def test_many_promises_leave_room_for_the_rest(make: Callable[..., World]) -> None:
    """The oldest of so many fade."""
    w = make()
    many = [f"Robin told Nell that it would tell her joke {i}." for i in range(30)]
    tell(w.store, CHESS, at=START - 40 * DAY)
    tell(w.store, *many, his=His.PROMISED, at=START - 30 * DAY)
    dreams(w)
    mine = page(w.store)
    assert CHESS in mine and [x for x in mine if x in many] == many[-night.PROMISES :]


def test_what_he_said_hed_do_is_there_until_its_done(
    make: Callable[..., World],
) -> None:
    """However old it is and whatever was said since, whoever sorts a new memory is
    sent it. The new one takes its place."""
    w = make()
    [old] = tell(w.store, ASK, his=His.PROMISED, at=START - 300 * DAY)
    tell(w.store, *(f"Joke {i}." for i in range(night.ABOUT + 5)))
    dreams(w)
    assert ASK in page(w.store)

    def done(kind: str, asked: dict[str, Any]) -> Any:
        this = plainly(kind, asked)
        if kind == "sort":
            [its] = [m for m in asked["older"] if m.get("it_said_it_would")]
            assert its["fact"] == ASK
            this["memories"][0]["instead_of"] = [its["number"]]
        return this

    w.claude.dreams = done
    w.wait(DAY.total_seconds())
    asked = "Everybody had enjoyed it."  # which has no word in common with that
    tell(w.store, asked, at=w.now() - timedelta(hours=20))
    dreams(w)
    today = TONIGHT + DAY
    assert asked in page(w.store, today) and ASK not in page(w.store, today)
    assert w.store.promised(today, 9) == []
    assert old in {n.number for n in w.store.notes()}  # he can still look it up


def test_an_adult_can_put_it_right(make: Callable[..., World]) -> None:
    w = make()
    tell(w.store, CHESS)
    dreams(w)
    s, wrong = w.store, w.store.page_about(TONIGHT, w.store.himself)[0].number
    right = "It was Robin who won."
    put_right.put_right(s, START, right, "Robin", [wrong])
    assert page(s) == [FIRST]
    assert right in "\n".join(put_right.pages(s, START, "Robin"))
    assert "Himself:" in put_right.pages(s, START, None)
    own_page = Pages(s, w.now).start()["what_you_did"]
    assert own_page["an_adult_put_right"] == [right]
    assert [p.name for p in s.people(TONIGHT)] == ["Otis"]
    w.wait(DAY.total_seconds())
    dreams(w)
    assert right in page(s, TONIGHT + DAY)


def test_the_adults_find_it_first_on_their_page_once_theres_anything_on_it(
    make: Callable[..., World], tmp_path: Path
) -> None:
    w = make()
    desk = RealDesk(tmp_path, STAND_IN, w.now)
    him = w.store.himself
    assert list(desk.known()) == [] and desk.his_page(him) is None
    tell(w.store, CHESS)
    dreams(w)
    assert [p.name for p in desk.known()] == ["Robin", "Otis"]
    his = desk.his_page(him)
    assert his and [x.words for x in his.lines] == [CHESS, FIRST]


def test_he_looks_them_up_like_any_other(store: Store) -> None:
    tell(store, CHESS)
    [n] = store.recall(memory.Wanted("Who won at chess?"), 5, None, None)
    assert n.words == CHESS and n.his is His.DID
    assert memory._given(n, TONIGHT)["said_by"] == "you"  # pyright: ignore[reportPrivateUsage]


# ---- what happened to him ----


def happened(s: Store) -> list[str]:
    return [n.words for n in s.notes() if n.his is His.HAPPENED]


def test_the_first_of_each_is_written_down_once_whatever_becomes_of_it(
    tmp_path: Path,
) -> None:
    now = [START]
    first = "Robin went to the kitchen for the first time on 4 May 2026."
    for again in range(2):
        s = Store(tmp_path)  # his program starts again
        life = Life(s, lambda: now[0])
        life.got_to("the kitchen")
        life.got_to("the kitchen")
        assert happened(s) == ([] if again else [first])
        for n in s.notes():
            s.delete_note(n.number)
        now[0] += DAY
        s.close()


def test_the_first_time_that_he_got_stuck(store: Store) -> None:
    life = Life(store, lambda: START)
    life.stuck("the plant")
    life.stuck("the kitchen")
    [only] = happened(store)
    assert "the plant" in only and "no way round it" in only


def test_his_first_day_is_that_of_his_first_conversation(store: Store) -> None:
    life = Life(store, lambda: START)
    life.talked()
    assert happened(store) == []  # nobody has yet
    c = store.conversation(START - 50 * DAY, False, "claude")
    store.ended(store.turn(c, START, "The news at six", OTIS), NOT_HIS, None, 0)
    life.talked()
    assert happened(store) == []  # that was only a television
    for ago in 40, 0:
        c = store.conversation(START - ago * DAY, False, "claude")
        store.ended(store.turn(c, START, "Hello", OTIS), "he answered", 1.0, 0)
    life.talked()
    assert happened(store) == [
        "Robin talked with people here for the first time on 25 March 2026."
    ]


def test_if_the_first_was_deleted_nobody_knows_which_day_it_was(store: Store) -> None:
    television = talk(store, ("The news at six", ""))
    c = store.read(television)
    assert c is not None
    store.ended(c.turns[0].number, NOT_HIS, None, 0)
    first = talk(store, ("Hello", "Hello!"))
    talk(store, ("Hello again", "Hello!"))
    store.delete_conversation(START, first)
    Life(store, lambda: START).talked()
    assert happened(store) == []


MINUTE = timedelta(minutes=1)
HEAR = "hear, or speak: it's on the same board"


def ears(since: datetime, cannot: str = HEAR, **how: Any) -> Fault:
    f = Fault("robin", "USB", "", "", "broken", since, 1, cannot)
    return replace(f, **how)


def goes_on(s: Store, *days: Sequence[Fault], every: timedelta = DAY / 2) -> list[str]:
    """What's wrong with him at each time, and then nothing for two days."""
    now = [START]
    well: Sequence[Fault] = []
    for wrong in [*days, *[well] * 4]:
        Life(s, lambda: now[0]).without(wrong)  # his program starts again each time
        now[0] += every
    return happened(s)


def test_what_he_couldnt_do_for_a_day_or_more(tmp_path: Path) -> None:
    talk = "Robin couldn't talk with anybody from 4 May 2026 until 6 May 2026. It began"
    usb = f"{talk} with a fault in the USB."
    f, late = ears(START), ears(START + DAY, part="microphones")
    cases: list[tuple[list[Sequence[Fault]], list[str]]] = [
        ([[f]] * 5, [usb]),
        ([[f]] * 2, []),  # not for a day
        ([[f], [f], [f], [], [f]], [usb]),  # a loose plug
        ([[f], [f], [f], [late], [late]], [usb]),  # by another name
        ([[ears(START, "work hard for long without getting too hot")]] * 5, []),
        ([[ears(START, sure="suspected")]] * 5, []),
        ([[ears(START + i * DAY / 2)] for i in range(5)], []),  # it comes and goes
    ]
    for i, (days, words) in enumerate(cases):
        folder = tmp_path / str(i)
        folder.mkdir()
        s = Store(folder)
        assert goes_on(s, *days) == words, i
        s.close()


def test_its_over_only_when_nothing_keeps_him_from_it(store: Store) -> None:
    """One motor is well long before the other, and then his whole USB goes."""
    left, right = ears(START, "drive", part="motor"), ears(START, "drive", part="motor")
    usb = ears(START + 5 * DAY, "hear, see, speak or drive")
    days = [[left, right]] * 4 + [[right]] * 6 + [[usb]] * 4
    assert sorted(goes_on(store, *days)) == [
        "Robin couldn't drive from 4 May 2026 until 11 May 2026. It began with a fault "
        "in the motor.",
        "Robin couldn't talk with anybody from 9 May 2026 until 11 May 2026. It began "
        "with a fault in the USB.",
    ]


def test_which_faults_count_as_that() -> None:
    whats = {name: w for name, w in faults.CANNOT.items() if w}
    whats |= {g.name: g.cannot for g in faults.GROUPS}
    talk, drive = (
        {p for p, w in whats.items() if by.search(w)} for by in CANNOT.values()
    )
    assert {"USB", faults.MICROPHONES, faults.RIBBON} <= talk
    assert {"USB", faults.MOTOR, faults.SAFETY, faults.PROGRAM} <= drive
    neither = {faults.WIFI, faults.LIDAR, faults.FAN, faults.EYE, faults.SPEED}
    assert not neither & (talk | drive)


def test_nobody_is_asked_to_sort_those(make: Callable[..., World]) -> None:
    w = make()
    assert w.store.noted(START, talk(w.store, ("Hello", "Hello!")), [])
    Life(w.store, w.now).got_to("the kitchen")
    w.wait(DAY.total_seconds())
    dreams(w)
    assert "sort" not in [kind for kind, _ in w.claude.dreamt]
    assert len(page(w.store, TONIGHT + DAY)) == 2
    assert w.store.page(TONIGHT + DAY).lines == []  # type: ignore[union-attr]
