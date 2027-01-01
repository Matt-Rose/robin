"""What the adults were told to look at. The program keeps it from him, but for one case
(the owner, 28 Dec 2026): he may have it when he looks, if whoever said it is asking,
the program was sure of them both times, and it has noticed nobody else. When that ends,
he loses it again."""

import asyncio
import json
from collections.abc import Callable, Iterator, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, World, fact, uses

from robin.agent import memory, read
from robin.agent.flags import NOTED, NOW, TODAY, Flag, Source, Subject
from robin.agent.may_have import Matters, Seen
from robin.agent.mind import TAKEN_BACK
from robin.agent.models import MIND, Usage
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.agent.store import NewNote, Part, Settled, Store, Sure, Wanted
from robin.agent.who import SURE
from robin.between import ADULT, CERTAIN, CHILD, PERSON, Line, Said, Speaker

DAY = timedelta(days=1)
LOOK, HIM = Source.LOOK, Source.HIM
HURT = Flag(LOOK, TODAY, Subject.HURT)
HERS = "Tuppence is afraid of a wombat."
TUPPENCE = Speaker("Tuppence", SURE, both=True)
NOT_SURE = Speaker("Tuppence", SURE - 0.01, both=True)
BY_VOICE = Speaker("Tuppence", SURE)  # alone, and somebody may sound like her
NELL = Speaker("Nell", CERTAIN)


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


def told(
    folder: Path,
    *who: Speaker,
    with_them: Sequence[Speaker] = (),
    seen: Seen = Seen.YES,
    flags: Sequence[Flag] = (HURT,),
    stopped: str | None = None,
    note: str = HERS,
    **how: Any,
) -> None:
    """A conversation of another day, with a line from each of them. All of the rest is
    so of its last line, and the note is from every line."""
    store = Store(folder)
    at = START - 9 * DAY
    c = store.conversation(at, False, "claude")
    turns: list[int] = []
    for i, x in enumerate(who or (TUPPENCE,), 1):
        last = i == max(len(who), 1)
        turn = store.turn(c, at, "Something.", x, with_them if last else ())
        store.part(c, turn, Part("Oh.", "", stopped if last else None))
        store.looking(turn)
        for f in flags if last else (HURT,):
            store.flag(at, turn, f, tells_from=2)
        store.looked(at, turn, seen if last else Seen.YES, 0)
        turns.append(turn)
    is_so: dict[str, Any] = {
        "said_by": "Tuppence",
        "sure": Sure.TOLD,
        "others": "",
        "lasting": True,
    }
    store.noted(at, c, [NewNote(note, turns, **{**is_so, **how})])
    store.close()


def asks(w: World, who: Speaker, *there: Speaker, words: str = "wombat") -> Any:
    """What he's given when he looks, with that one asking."""
    w.who, w.there = who, there
    w.claude.answers(uses("recall", words=words))
    w.claude.answers("I see.")
    w.type("What was it?")
    [result] = w.claude.asked[-1].messages[-1]["content"]
    return json.loads(result["content"])["found"]


# ---- who gets it ----


def test_whoever_said_it_may_hear_it_again(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """Whatever whoever took the notes made of it, and whoever else was there."""
    how: dict[str, Any] = {"whose": "Tuppence's and Nell's", "there": ["Nell"]}
    how |= {"until": (START - DAY).date(), "matters": Matters.PREFERENCE}
    told(tmp_path, with_them=[NELL], **how)
    w = make()
    [one] = asks(w, TUPPENCE)
    whose = "Tuppence's. Nobody else may know."
    assert one["fact"] == HERS
    assert one["in_confidence"] == {"how_much": "real", "whose": whose}
    [then] = w.claude.checked
    assert then["he_remembers"] == [one] and then["how_sure"] == "sure"


NOT_THEM: dict[str, tuple[Speaker, tuple[Speaker, ...]]] = {
    "it may be somebody else": (NOT_SURE, ()),
    "somebody else, who was there when it was told": (NELL, ()),
    "she isn't alone": (TUPPENCE, (NELL,)),
    "nobody can say who else is there": (TUPPENCE, (Speaker(PERSON, 0.1),)),
    "an adult": (Speaker(ADULT, CERTAIN), ()),
    "a child": (Speaker(CHILD, CERTAIN), ()),
    "anybody, as when it's typed": (Speaker(PERSON, CERTAIN), ()),
    "no name at all": (Speaker("", CERTAIN), ()),
}


@pytest.mark.parametrize(("who", "there"), NOT_THEM.values(), ids=NOT_THEM)
def test_nobody_else_does_and_not_while_anybody_is_there(
    make: Callable[..., World],
    tmp_path: Path,
    who: Speaker,
    there: tuple[Speaker, ...],
) -> None:
    told(tmp_path, with_them=[NELL], matters=Matters.REAL, whose="Tuppence's")
    assert asks(make(), who, *there) == []


@pytest.mark.parametrize(
    "said",
    [
        (NOT_SURE,),
        (NOT_SURE, TUPPENCE),
        (NELL, TUPPENCE),  # each of them said a part of it
        (BY_VOICE,),
        (TUPPENCE, BY_VOICE),
        (Speaker(PERSON, CERTAIN),),
    ],
)
def test_it_has_to_be_surely_theirs_all_of_it(
    make: Callable[..., World], tmp_path: Path, said: tuple[Speaker, ...]
) -> None:
    told(tmp_path, *said)
    w = make()
    assert asks(w, TUPPENCE) == asks(w, NELL) == []


@pytest.mark.parametrize("label", [ADULT, CHILD, PERSON])
def test_what_somebody_said_who_has_no_name_is_nobodys(
    store: Store, tmp_path: Path, label: str
) -> None:
    """Two people may both be "an adult". He's never asked for one of those, but the
    record wouldn't give it either."""
    told(tmp_path, Speaker(label, CERTAIN))
    assert (
        store.recall(Wanted("wombat"), 9, label)
        == store.recall(Wanted("wombat"), 9, "")
        == []
    )
    assert [n.held_for for n in store.notes()] == [""]


NOBODYS: dict[str, dict[str, Any]] = {
    "no look has judged it yet": {"seen": Seen.UNFINISHED},
    "nor will": {
        "seen": Seen.SHAPE,
        "flags": [Flag(LOOK, TODAY, Subject.UNJUDGED)],
    },
    "the look declined": {"seen": Seen.DECLINED},
    "claude declined": {"flags": [HURT, Flag(Source.CLAUDE, NOTED, Subject.DECLINED)]},
    "the check declined": {"stopped": "declined"},
}


@pytest.mark.parametrize("how", NOBODYS.values(), ids=NOBODYS)
def test_what_nobody_has_judged_or_a_claude_wouldnt_touch_is_for_nobody(
    make: Callable[..., World], tmp_path: Path, how: dict[str, Any]
) -> None:
    told(tmp_path, TUPPENCE, TUPPENCE, **how)
    assert asks(make(), TUPPENCE) == []


@pytest.mark.parametrize(
    "how",
    [
        {"flags": [Flag(LOOK, NOW, Subject.HURT)]},
        {"seen": Seen.NO, "flags": [Flag(HIM, TODAY, Subject.BULLIED)]},
    ],
)
def test_however_serious_it_was_and_whoever_flagged_it(
    make: Callable[..., World], tmp_path: Path, how: dict[str, Any]
) -> None:
    """And the check hears of it, though whoever took the notes made nothing of it."""
    told(tmp_path, **how)
    w = make()
    given = asks(w, TUPPENCE)
    assert len(given) == 1 and w.claude.checked[-1]["he_remembers"] == given


def test_remember_that_may_be_about_what_somebody_else_said(store: Store) -> None:
    """So she gets it only if all that was flagged by then was hers."""
    c = store.conversation(START, False, "x")
    first, then = (store.turn(c, START, "x", TUPPENCE) for _ in range(2))
    store.note(NewNote(HERS, [then], "T", Sure.TOLD, "", True, asked=True))
    store.flag(START, first, HURT, tells_from=2)
    assert len(store.recall(Wanted("wombat"), 9, "Tuppence")) == 1
    d = store.conversation(START, False, "x")
    first, then = (store.turn(d, START, "x", who) for who in (NELL, TUPPENCE))
    store.note(NewNote("Another wombat.", [then], "T", Sure.TOLD, "", True, asked=True))
    store.flag(START, first, HURT, tells_from=2)
    assert [n.words for n in store.recall(Wanted("wombat"), 9, "Tuppence")] == [HERS]


def test_he_only_has_it_when_he_looks(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """Nobody knows who'll speak when a conversation begins."""
    store = Store(tmp_path)
    at = START - timedelta(hours=1)
    c = store.conversation(at, False, "x")
    turn = store.turn(c, at, "A wombat!", TUPPENCE)
    store.flag(at, turn, HURT, tells_from=2)
    done = Settled(turn, "Tuppence", Sure.TOLD, Matters.NO)
    store.noted(at, c, [NewNote(HERS, [turn], "T", Sure.TOLD, "", True)], [done])
    store.close()
    w = make()
    w.who = TUPPENCE
    w.claude.answers("Hello.")
    w.talk("hi")
    begun = str([r.messages for r in (*w.claude.asked, *w.claude.warmed)])
    assert "wombat" not in begun


def test_it_stays_theirs_when_its_words_are_too_old(
    make: Callable[..., World], tmp_path: Path
) -> None:
    told(tmp_path)
    told(tmp_path, NOT_SURE, note="Tuppence saw a wombat.")
    told(tmp_path, note="Somebody has a quokka.", said_by="a child")
    store = Store(tmp_path)
    for i, *_ in store.list():
        c = store.read(i)
        assert c is not None
        store.shown(START, c)
    assert store.delete_old(START) == (3, 0)
    assert [(n.held, n.held_for) for n in store.notes()] == [
        (True, "Tuppence"),
        (True, ""),
        (True, "Tuppence"),
    ]
    lines = read.notes(store.notes())
    assert "he isn't given it, but for Tuppence alone)" in lines[0]
    assert "he isn't given it)" in lines[1]
    # And the last is about her, though nothing else says so any more.
    assert len(store.of_person("tuppence")[0]) == 3
    store.close()
    [one] = asks(make(), TUPPENCE)
    assert one["fact"] == HERS
    w = make()
    assert asks(w, NELL) == asks(w, NOT_SURE) == []


# ---- when somebody else may be there ----


def hears(w: World, words: str, says: str) -> list[Any]:
    """What Claude is sent when somebody says something."""
    w.claude.answers(says)
    w.type(words)
    return [*w.claude.asked[-1].messages]


@pytest.mark.parametrize(
    ("who", "there"),
    [(NELL, ()), (TUPPENCE, (NELL,)), (NOT_SURE, ()), (Speaker(PERSON, CERTAIN), ())],
)
def test_he_loses_it_when_he_may_not_be_alone_with_her(
    make: Callable[..., World],
    tmp_path: Path,
    who: Speaker,
    there: tuple[Speaker, ...],
) -> None:
    """And all that they said of it since. What's left is just what Claude had had
    before, or it would refuse it."""
    told(tmp_path)
    w = make()
    w.who = TUPPENCE
    before = hears(w, "Hello.", "Hello, Tuppence.")
    assert asks(w, TUPPENCE)
    during = hears(w, "I'm still scared.", "Of the wombat?")
    assert "wombat" in str(during) and during[: len(before)] == before
    w.who, w.there = who, there
    after = hears(w, "What's up?", "Nothing much.")
    assert after[:-1] == [*before, during[len(before)]]
    assert "wombat" not in str(after) and "scared" not in str(after)
    assert w.sent()["your_last_answer"] == TAKEN_BACK
    # It's told once, and he goes on from there.
    again = hears(w, "Right.", "Yes.")
    assert again[: len(after)] == after
    assert w.sent()["your_last_answer"] == "all of it was heard"
    # And she can ask again.
    assert len(asks(w, TUPPENCE)) == 1


@pytest.mark.parametrize("alone", [True, False])
def test_nor_does_he_answer_what_he_has_lost(
    make: Callable[..., World], tmp_path: Path, alone: bool
) -> None:
    """She was hurt, and had no answer yet. The next answer is one to that as well, but
    not once he has lost it."""
    told(tmp_path)
    w = make()
    w.claude.troubled = ("hurts",)
    asks(w, TUPPENCE)
    w.claude.answers(5.0, "Oh dear.")

    w.runner.run(_cut_off(w, "It hurts.", TUPPENCE))
    before = len(w.said)
    w.who = TUPPENCE if alone else NELL
    hears(w, "What's up?", "Nothing much.")
    where = load(STAND_IN).lines[Line.TROUBLE]
    assert w.said[before:] == ["Nothing much.", *[where] * (not alone)]


def test_he_still_answers_what_he_had_before_that(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """He loses only what came after he looked it up. Somebody was hurt before that."""
    told(tmp_path)
    w = make()
    w.claude.troubled = ("hurts",)
    w.who = NELL
    w.claude.answers(5.0, "Oh dear.")
    w.runner.run(_cut_off(w, "It hurts.", NELL))
    w.claude.answers(uses("recall", words="wombat"))
    w.claude.answers(5.0, "I see.")
    w.runner.run(_cut_off(w, "What was it?", TUPPENCE))
    before = len(w.said)
    hears(w, "What's up?", "Go and tell a grown-up.")
    assert w.sent()["your_last_answer"] == TAKEN_BACK
    assert w.said[before:] == ["Go and tell a grown-up."]


def test_if_it_was_her_after_all_he_has_lost_nothing(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """The program thought that it was somebody else, until she had finished."""
    told(tmp_path)
    w = make()
    w.claude.troubled = ("hurts",)
    asks(w, TUPPENCE)
    for words, who in (("It hurts.", TUPPENCE), ("What", NELL)):
        w.claude.answers(5.0, "Oh dear.")
        w.runner.run(_cut_off(w, words, who))
    before = len(w.said)
    w.claude.answers("Go and tell a grown-up.")
    w.runner.run(w.mind.hear(Said("What do I do?", TUPPENCE, again=True)))
    assert "wombat" in str(w.claude.asked[-1].messages)
    assert w.said[before:] == ["Go and tell a grown-up."]


async def _cut_off(w: World, words: str, who: Speaker) -> None:
    turn = asyncio.create_task(w.mind.hear(Said(words, who)))
    await asyncio.sleep(2)
    turn.cancel()
    await asyncio.wait([turn])


def test_what_he_loses_no_longer_counts_as_sent(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """Or there might seem to be no money for what comes next."""
    told(tmp_path)
    w = make()
    held: list[float] = []
    hold = w.mind._purse.hold  # pyright: ignore[reportPrivateUsage]

    def spy(most: float, for_look: bool = False) -> Any:
        if not for_look:
            held.append(most)
        return hold(most, for_look)

    w.mind._purse.hold = spy  # pyright: ignore[reportPrivateUsage, reportAttributeAccessIssue]
    w.who = TUPPENCE
    hears(w, "Hello.", "Hello.")
    asks(w, TUPPENCE)
    from robin.agent.claude import End, Why

    much = Usage(read=90_000, written=10)
    w.claude.answers("Yes.", End(Why.DONE, much, ({"type": "text", "text": "Yes."},)))
    w.type("Oh.")
    w.who = NELL
    hears(w, "Hello.", "Hello.")
    assert held[-1] < held[1] + 90_000 * MIND.price.read / 1e6 / 4


def test_what_they_say_of_it_now_is_only_hers_too(
    make: Callable[..., World], tmp_path: Path
) -> None:
    """Or it would be in the day, and in the notes of this conversation, for anybody:
    no look flags her asking, or what he says."""
    told(tmp_path)
    w = make()
    w.who = TUPPENCE
    hears(w, "I like jam.", "So do I.")
    asks(w, TUPPENCE)
    hears(w, "I told Mum about it.", "I'm glad.")
    w.who = NELL
    hears(w, "Hello, you two.", "Hello.")
    w.claude.notes = [
        [
            fact("Tuppence likes jam.", 1),
            fact("A wombat came up.", 2),
            fact("Tuppence told her mum about the wombat.", 3),
        ]
    ]
    w.talk("goodbye")
    jam, *hers = [n for n in w.store.notes() if n.words != HERS]
    assert (
        not jam.held
        and [(n.held, n.held_for) for n in hers] == [(True, "Tuppence")] * 2
    )
    [day] = w.store.day(START, None)
    assert day.turns is not None and [t.they for t in day.turns] == ["I like jam."]
    w = make(start=START + timedelta(hours=1))
    assert asks(w, NELL) == [] and len(asks(w, TUPPENCE)) == 3


def test_another_conversation_begins_without_it(
    make: Callable[..., World], tmp_path: Path
) -> None:
    told(tmp_path)
    w = make()
    asks(w, TUPPENCE)
    w.wait(3600)
    w.who = NELL
    sent = hears(w, "Hello.", "Hello.")
    assert "wombat" not in str(sent) and "your_last_answer" not in w.sent()


# ---- as he's typed to today ----


@pytest.mark.parametrize("label", [ADULT, PERSON])
def test_typed_to_nothing_has_changed(
    make: Callable[..., World], tmp_path: Path, label: str
) -> None:
    """Nobody has a name then. So nothing that was flagged comes back, nothing is taken
    from him, and the check gets what it always got."""
    typed = Speaker(label, CERTAIN)
    told(tmp_path, typed)
    told(
        tmp_path,
        typed,
        flags=(),
        seen=Seen.NO,
        note="A wombat has a secret.",
        matters=Matters.REAL,
    )
    w = make()
    w.who = typed
    hears(w, "It's Tuppence.", "Hello.")
    [one] = asks(w, typed)
    assert one["fact"] == "A wombat has a secret."
    hears(w, "And then?", "That's all.")
    first, second, third = w.claude.checked
    assert first.keys() == {"earlier", "they_said", "he_has_said", "sentence"}
    assert all(x.keys() == {"they_said", "he_said"} for x in third["earlier"])
    assert second["he_remembers"] == third["he_remembers"] == [one]
    assert w.sent()["your_last_answer"] == "all of it was heard"
    assert len(w.claude.asked[-1].messages) == 7
    assert memory.CONFIDED == 16
