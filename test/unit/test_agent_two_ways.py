"""What a name unlocks (the owner, decisions.md 75). From a voice alone it's good for
the name and for bedtime. For anything serious, voice and face both have to say who it
is:

- to hear again what was told in confidence;
- to count as having been there when that was told;
- to take up what the adults were told to look at.
"""

import ast
import json
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from agent_sim import STAND_IN, World, fact, uses

from robin.agent import memory, who
from robin.agent.may_have import Matters
from robin.agent.private import load
from robin.agent.store import OVER, Conversation, Sure, Turn
from robin.agent.who import (
    FAIRLY,
    LET_THROUGH,
    SURE,
    Bedtime,
    all_one,
    as_told,
    for_the_check,
    known,
    surely_alone,
    were_there,
)
from robin.between import ADULT, CERTAIN, CHILD, PERSON, Line, Said, Speaker

HOME = load(STAND_IN)
LINES = HOME.lines
GROWN_UP = next(p.name for p in HOME.people if p.adult)
KID = next(p.name for p in HOME.people if not p.adult)
BY_VOICE = Speaker(GROWN_UP, SURE)
BOTH_WAYS = Speaker(GROWN_UP, SURE, both=True)
SOMEBODY = Speaker(PERSON, CERTAIN)
NIGHT = datetime(2026, 5, 4, 23, 0, tzinfo=timezone(timedelta(hours=3)))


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
def w(make: Callable[..., World]) -> World:
    return make()


def test_nothing_is_known_two_ways_unless_it_says_so() -> None:
    assert not Speaker(GROWN_UP, 0.99).both


# ---- quiet hours ----


@pytest.mark.parametrize(
    ("speaker", "let"),
    [
        (BY_VOICE, True),
        (BOTH_WAYS, True),
        (Speaker(ADULT, CERTAIN), True),
        (Speaker(GROWN_UP, SURE - 0.01, both=True), False),  # not sure enough
        (Speaker(ADULT, 0.99), False),  # nobody has said so
        (Speaker(KID, CERTAIN, both=True), False),
        (Speaker("Winifred", CERTAIN, both=True), False),  # a visitor
        (Speaker(CHILD, CERTAIN), False),
        (SOMEBODY, False),  # nobody is enrolled
    ],
)
def test_only_a_grown_up_whom_hes_sure_of_talks_after_bedtime(
    make: Callable[..., World], speaker: Speaker, let: bool
) -> None:
    w = make(start=NIGHT)
    w.who = speaker
    if let:
        w.claude.answers("Hello.")
    w.type("hello")
    assert w.said == ["Hello." if let else LINES[Line.QUIET]]


def test_goodnight_is_too_short_for_a_name_and_still_gets_an_answer(
    make: Callable[..., World],
) -> None:
    w = make(start=NIGHT)
    for speaker in (BY_VOICE, SOMEBODY):
        w.who = speaker
        w.claude.answers("Hello.")
        w.type("good night robin")
    assert w.said == ["Hello.", "Hello."]


THEN: dict[str, tuple[Speaker, tuple[Speaker, ...], float, bool]] = {
    "too short to tell": (SOMEBODY, (), LET_THROUGH, True),
    "the same, less sure": (Speaker(GROWN_UP, 0.5), (), 1, True),
    "too long ago": (SOMEBODY, (), LET_THROUGH + 1, False),
    "a child": (Speaker(CHILD, 0.6), (), 1, False),
    "the name of one": (Speaker(KID, 0.5), (), 1, False),
    "somebody else is there": (SOMEBODY, (SOMEBODY,), 1, False),
}


@pytest.mark.parametrize(("now", "there", "after", "let"), THEN.values(), ids=THEN)
def test_who_was_let_through_goes_on_being_so_for_a_while(
    now: Speaker, there: tuple[Speaker, ...], after: float, let: bool
) -> None:
    b = Bedtime([GROWN_UP])
    assert b.lets(BY_VOICE, (), 10)
    assert b.lets(now, there, 10 + after) is let
    assert b.lets(SOMEBODY, (), 10 + after) is let  # and whoever spoils it ends it


def test_what_was_too_short_doesnt_make_it_longer() -> None:
    b = Bedtime([GROWN_UP])
    b.lets(BY_VOICE, (), 0)
    assert b.lets(SOMEBODY, (), LET_THROUGH)
    assert not b.lets(SOMEBODY, (), LET_THROUGH + 1)


def test_another_conversation_begins_with_nobody_let_through() -> None:
    b = Bedtime([GROWN_UP])
    b.lets(BY_VOICE, (), 0)
    b.begins()
    assert not b.lets(SOMEBODY, (), 1)


# ---- anything serious ----


@pytest.mark.parametrize(
    ("speaker", "enough"),
    [
        (Speaker("Nell", 0.99), False),  # a voice alone, or a face alone
        (Speaker("Nell", SURE, both=True), True),
        (Speaker("Nell", SURE - 0.01, both=True), False),
        (Speaker("Nell", CERTAIN), True),  # somebody has said so
        (Speaker(PERSON, 0.99, both=True), False),
    ],
)
def test_what_the_adults_were_told_to_look_at_takes_both(
    speaker: Speaker, enough: bool
) -> None:
    assert surely_alone(speaker, ()) == ("Nell" if enough else None)


def test_claude_is_told_what_a_voice_alone_isnt_enough_for() -> None:
    assert "enough_for_confidences" in as_told(Speaker("Nell", 0.99))
    assert as_told(Speaker("Nell", 0.99, both=True)) == {
        "who": "Nell",
        "how_sure": "sure",
    }


def test_to_the_check_a_voice_alone_is_only_a_guess() -> None:
    alone, both = Speaker("Nell", 0.99), Speaker("Otis", 0.99, both=True)
    assert for_the_check(alone, (both, alone, SOMEBODY)) == {
        "who": "Nell",
        "how_sure": "only a guess",
        "also_there": [
            {"who": "Otis", "how_sure": "sure"},
            {"who": "Nell", "how_sure": "only a guess"},
            {"who": who.NOT_KNOWN},
        ],
    }


def test_the_check_hears_it_from_a_whole_turn(w: World) -> None:
    for speaker in (Speaker("Nell", 0.99), Speaker("Otis", 0.99)):
        w.who = speaker
        w.claude.answers("I see.")
        w.type("I've got a plan.")
    asked = w.claude.checked[-1]
    assert asked["how_sure"] == "only a guess"
    assert [x["how_sure"] for x in asked["earlier"]] == ["only a guess"]


def test_its_not_surely_all_one_person_by_voice_alone() -> None:
    alone, both = Speaker("Nell", 0.99), Speaker("Nell", 0.99, both=True)
    assert all_one([(both, ())], both, ())
    assert not all_one([(alone, ())], alone, ())


SEEN = Speaker("Nell", 0.99)  # by face alone, while she says nothing


def test_who_was_only_seen_was_there_if_hes_sure_of_them_elsewhere() -> None:
    nell = Speaker("Nell", FAIRLY, both=True)
    assert were_there(SOMEBODY, [SEEN], known([SEEN, nell])) == {"Nell"}
    assert were_there(SOMEBODY, [SEEN], known([SEEN])) == set()
    assert were_there(SOMEBODY, [Speaker("Nell", FAIRLY - 0.01)], ["Nell"]) == set()
    assert were_there(SOMEBODY, [Speaker("Otis", 0.99)], ["Nell"]) == set()


def test_who_spoke_has_to_be_known_two_ways_by_those_very_words() -> None:
    """That a parent spoke too doesn't make a child's words theirs."""
    assert were_there(SEEN, (), ["Nell"]) == set()
    assert were_there(Speaker("Nell", FAIRLY, both=True), (), ()) == {"Nell"}


def test_answering_it_by_voice_alone_isnt_having_been_there(w: World) -> None:
    for speaker in (Speaker("Bertram", CERTAIN), SEEN, Speaker("Nell", 1)):
        w.who = speaker
        w.claude.answers("I see.")
        w.type("I've got a plan.")
    how = {"told_in_front_of": ["Nell"], "in_confidence": True}
    w.claude.notes = [[fact("Bertram has a plan.", 1, **how)]]
    w.talk("goodbye")
    assert [*w.store.notes()[0].there] == []


@pytest.mark.parametrize("later", [False, True])
def test_hearing_it_told_counts_only_for_somebody_known_two_ways(
    w: World, later: bool
) -> None:
    w.who, w.there = Speaker("Bertram", CERTAIN), (SEEN,)
    w.claude.answers("I see.")
    w.type("I've got a plan.")
    w.there = ()
    if later:
        w.who = Speaker("Nell", SURE, both=True)
        w.claude.answers("Hello.")
        w.type("Hello there.")
    w.claude.notes = [[fact("Bertram has a plan.", 1, in_confidence=True)]]
    w.who = SOMEBODY
    w.talk("goodbye")
    assert [*w.store.notes()[0].there] == (["Nell"] if later else [])


NELL = Speaker("Nell", FAIRLY, both=True)
OTIS = Speaker("Otis", CERTAIN)
SECRET = "I've got a plan."


def told(
    *speakers: Speaker,
    its: str = "Nell",
    much: str = "real",
    turn: int = 1,
    asked: bool = False,
    words: str = SECRET,
) -> tuple[str, str]:
    """Whose it is, and who's said to have said it, if they spoke in this order."""
    turns = [
        Turn(NIGHT, words, "answered", None, None, None, (), number=i, who=x)
        for i, x in enumerate(speakers, 1)
    ]
    c = Conversation(1, NIGHT, False, "x", turns, [])
    given = fact("A plan.", in_confidence=much, said_by="Nell", whose=its)
    n = memory._new(given, [turn], True, c, asked=asked)  # pyright: ignore[reportPrivateUsage]
    assert n.matters is (Matters.REAL if much == "real" else Matters.PREFERENCE)
    return n.whose, n.said_by


NOBODYS = PERSON, PERSON
HERS = "Nell", "Nell"


@pytest.mark.parametrize(
    "speakers",
    [
        (SEEN,),
        (SEEN, NELL),  # and then the parent herself
        (SOMEBODY, SEEN),
        (SOMEBODY, NELL),
    ],
)
def test_a_childs_secret_isnt_a_parents_because_they_sound_alike(
    speakers: tuple[Speaker, ...],
) -> None:
    assert told(*speakers) == NOBODYS
    assert told(*speakers, its="Mum's") == NOBODYS
    assert told(*speakers, words="I broke it. Don't tell Nell.") == NOBODYS
    assert told(*speakers, much="preference") == HERS


def test_its_theirs_if_he_knew_them_two_ways_as_they_told_it() -> None:
    assert told(NELL) == told(NELL, SEEN) == HERS
    assert told(SEEN, NELL, turn=2) == HERS
    only = "Otis's. Nell mustn't know."
    assert told(OTIS, SEEN, its=only) == (only, "Nell")


def test_without_any_names_it_goes_by_what_was_said() -> None:
    assert told(SOMEBODY, Speaker(ADULT, CERTAIN), SOMEBODY) == HERS


@pytest.mark.parametrize(
    ("before", "whose"), [(SEEN, NOBODYS), (SOMEBODY, NOBODYS), (NELL, HERS)]
)
def test_remember_that_may_be_about_what_a_child_said_before(
    before: Speaker, whose: tuple[str, str]
) -> None:
    assert told(before, NELL, turn=2, asked=True) == whose
    assert told(before, SEEN, turn=2, asked=True) == NOBODYS


REMEMBER = {k: v for k, v in fact(SECRET).items() if k not in ("turns", "lasting")}


def remembers(
    w: World, *speakers: Speaker, in_confidence: str = "real", said_by: str = "Nell"
) -> str:
    """The last of them asks him to remember it. What he's told of that."""
    for speaker in speakers[:-1]:
        w.who = speaker
        w.claude.answers("I see.")
        w.type(SECRET)
    w.who = speakers[-1]
    given = {**REMEMBER, "in_confidence": in_confidence, "said_by": said_by}
    w.claude.answers(uses("remember", **given))
    w.claude.answers("I see.")
    w.type("Remember that.")
    [result] = w.claude.asked[-1].messages[-1]["content"]
    return str(result["content"])


def test_he_says_so_if_hes_not_sure_enough_who_told_him(w: World) -> None:
    """Otherwise they'd count on his talking about it another time."""
    assert "another time" in remembers(w, SEEN)


@pytest.mark.parametrize("much", ["preference", "no"])
def test_he_doesnt_if_its_nothing_serious(w: World, much: str) -> None:
    assert remembers(w, SEEN, in_confidence=much) == "It's written down."


def test_nor_to_somebody_he_surely_knows_whose_note_is_still_to_come(
    w: World,
) -> None:
    """What was said before theirs takes it away from them, and only until the notes of
    the conversation are taken. Those know which turn it's from."""
    assert remembers(w, SOMEBODY, NELL) == "It's written down."
    [n] = w.store.notes()
    assert (n.whose, n.said_by) == NOBODYS
    mine = {"said_by": "Nell", "in_confidence": "real"}
    w.claude.notes = [[fact("Nell sees a doctor.", 2, **mine)]]
    w.talk("goodbye")
    [asked] = w.claude.noted
    assert json.loads(asked.messages[0]["content"])["already_kept"] == []
    assert [n.whose for n in w.store.notes()] == [PERSON, "Nell"]
    w.wait(OVER.total_seconds())
    w.claude.answers(uses("recall", words="plan doctor Nell"))
    w.claude.answers("I see.")
    w.type("What did I tell you?")
    [result] = w.claude.asked[-1].messages[-1]["content"]
    given = json.loads(result["content"])
    assert [n["fact"] for n in given["found"]] == ["Nell sees a doctor."]


def line(number: int, who: str, much: str = "real") -> dict[str, object]:
    """What whoever takes the notes says of one turn."""
    one = {"number": number, "who": who, "sure": "told", "in_confidence": much}
    return {**one, "helps_an_outsider": False}


def test_the_line_itself_isnt_theirs_either() -> None:
    said = [(SEEN, SECRET), (NELL, "I'm ill."), (SEEN, "What's for tea?")]
    turns = [
        Turn(NIGHT, words, "answered", None, None, None, (), number=i, who=x)
        for i, (x, words) in enumerate(said, 1)
    ]
    c = Conversation(1, NIGHT, False, "x", turns, [])
    lines = [line(1, "Nell"), line(2, "Nell"), line(3, "Nell", "no")]
    text = json.dumps({"turns": lines, "notes": [], "its_own": []})
    answer = memory.answered([((1, 2, 3), text)], c)
    assert answer is not None
    assert [(x.who, x.sure) for x in answer[1]] == [
        (PERSON, Sure.GUESSED),
        ("Nell", Sure.TOLD),
        ("Nell", Sure.TOLD),
    ]


@pytest.mark.parametrize("until", ["", "2026-05-04"])
def test_he_isnt_given_what_nobody_may_hear_of_until_its_over(
    w: World, until: str
) -> None:
    """Neither the note nor the words: he'd only know that there is something."""
    w.who = SEEN
    w.claude.answers("I see.")
    w.type(SECRET)
    w.claude.notes = [
        [fact("Nell has a plan.", 1, said_by="Nell", in_confidence=True, until=until)]
    ]
    w.talk("goodbye")
    w.wait(2 * 86400)
    w.who = NELL
    w.claude.answers(uses("recall", words="plan"))
    w.claude.answers("I see.")
    w.type("Did I tell you of a plan?")
    [result] = w.claude.asked[-1].messages[-1]["content"]
    found = json.loads(result["content"])
    assert len(found["found"]) == (1 if until else 0)
    assert (SECRET in str(found)) == bool(until)


def test_whoever_surely_heard_it_may_have_it_again(w: World) -> None:
    """A child without a name tells it in front of a parent: the everyday case."""
    for speaker, words in ((SOMEBODY, "I'm scared of the dog."), (NELL, "Oh, love.")):
        w.who = speaker
        w.claude.answers("I see.")
        w.type(words)
    how = {"said_by": "a child", "whose": "", "told_in_front_of": ["Nell"]}
    w.claude.notes = [
        [fact("A child is scared of a dog.", 1, **how, in_confidence=True)]
    ]
    w.talk("goodbye")
    w.wait(2 * 86400)
    w.claude.answers(uses("recall", words="dog"))
    w.claude.answers("I see.")
    w.type("What was it about a dog?")
    [result] = w.claude.asked[-1].messages[-1]["content"]
    [one] = json.loads(result["content"])["found"]
    mark = {"how_much": "real", "whose": PERSON, "told_in_front_of": ["Nell"]}
    assert one["in_confidence"] == mark


@pytest.mark.parametrize(
    ("note", "name"),
    [
        ({"said_by": "somebody"}, "Nell"),  # by the line's own label
        ({"said_by": "a child", "whose": "Zuri's. Otis may know."}, "Zuri"),
    ],
)
def test_forgetting_somebody_forgets_what_may_have_been_theirs(
    w: World, note: dict[str, str], name: str
) -> None:
    """Also once the conversation has got too old, and gone."""
    for speaker in (SEEN, OTIS):
        w.who = speaker
        w.claude.answers("I see.")
        w.type(SECRET)
    words = "Somebody has found a lump."
    w.claude.notes = [[fact(words, 1, **note, in_confidence=True)]]
    w.talk("goodbye")
    assert w.store.delete_old(w.now() + timedelta(days=1)) == (1, 0)
    [n] = w.store.notes()
    assert (n.words, n.conversation) == (words, None)
    assert w.store.delete_person("Bertram") == 0
    assert w.store.delete_person(name) == 1


def test_and_whoever_spoke_before_somebody_said_remember_that(w: World) -> None:
    remembers(w, SEEN, OTIS, said_by="Otis")
    assert w.store.delete_person("Nell") == 1


def test_the_check_doesnt_take_a_childs_words_for_a_parents(w: World) -> None:
    """Once he surely knows who's asking, whoever only sounded like them before has no
    name to it."""
    for speaker in (SEEN, Speaker("Nell", SURE, both=True)):
        w.who = speaker
        w.claude.answers("I see.")
        w.type(SECRET)
    asked = w.claude.checked[-1]
    assert (asked["who"], asked["how_sure"]) == ("Nell", "sure")
    assert [x["who"] for x in asked["earlier"]] == [who.NOT_KNOWN]


def test_whoever_comes_after_a_goodbye_isnt_let_through_by_it(
    make: Callable[..., World],
) -> None:
    w = make(start=NIGHT)
    w.who = BY_VOICE
    w.claude.answers("Hello.")
    w.type("hello")
    w.talk("goodbye")
    w.who = SOMEBODY
    w.type("hello robin")
    assert w.said[-1] == LINES[Line.QUIET]


def test_half_a_sentence_lets_nobody_through_after_bedtime(
    make: Callable[..., World],
) -> None:
    """Whom it sounded like counts for nothing, once the whole is somebody else's."""
    w = make(start=NIGHT)
    w.who = BY_VOICE
    w.claude.answers("Hello.")
    w.type("hello")
    w.runner.run(w.mind.hear(Said("hello robin what's that", SOMEBODY, again=True)))
    assert w.said[-1] == LINES[Line.QUIET]


def test_the_record_says_if_it_was_both(w: World) -> None:
    there = (Speaker("Otis", 0.9, both=True), Speaker("Nell", 0.9))
    for speaker in (BY_VOICE, BOTH_WAYS):
        w.who, w.there = speaker, there
        w.claude.answers("I see.")
        w.type("Hello.")
    assert [(t.who, tuple(t.there)) for t in w.record.turns] == [
        (BY_VOICE, there),
        (BOTH_WAYS, there),
    ]


# ---- who may read it ----


def test_only_these_read_what_the_interface_makes_of_a_voice() -> None:
    """agent/README.md, "Who is there". Another one here is another way for a wrong name
    to do harm, so somebody has to have thought about it."""
    src = Path(memory.__file__).parent
    found: set[str] = set()
    for f in src.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module == "robin.agent.who":
                found.add(f.stem)
    # what Claude and the check are told, what was there when it was told, whose page he
    # gets, what he may have of the record, and quiet hours. And guests.py: whoever he
    # knows is offered no lesson, so there a wrong name only keeps somebody from one
    assert found == {"check", "guests", "may_have", "memory", "mind", "pages"}
