"""Who may hear what, with two people, in every combination: who said each thing, how
sure the program was of it, who else was there, what was flagged, and what the note
came from. Every fault so far was in a combination that nobody had thought of, so these
say what has to be true of all of them:

- nobody but whoever surely said all of it gets back what was flagged;
- nobody counts as having heard what they neither said nor were there for;
- the check is told who said what, unless it was surely all one person.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import timedelta
from itertools import product
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, World, fact

from robin.agent import memory
from robin.agent.flags import TODAY, Flag, Source, Subject
from robin.agent.may_have import Seen
from robin.agent.store import Conversation, NewNote, Store, Sure, Turn, Wanted
from robin.agent.who import FAIRLY, SURE, all_one, surely_alone
from robin.between import ADULT, CERTAIN, CHILD, PERSON, Speaker

BOTH = "Nell", "Tuppence"
LEVELS = 0.5, 0.94, 0.97
HURT = Flag(Source.LOOK, TODAY, Subject.HURT)


@dataclass(frozen=True)
class Said:
    who: Speaker
    there: tuple[Speaker, ...] = ()  # and the other one, or nobody
    flagged: bool = False

    def heard_by(self, name: str) -> bool:
        """Were they there, as far as the program is fairly sure?"""
        return any(
            x.label == name and x.sure >= FAIRLY for x in (self.who, *self.there)
        )


def says(there: Sequence[float], flagged: Sequence[bool]) -> list[Said]:
    """Everything that one turn can be. `there`: how sure it is of the other one, and 0
    is that nobody else was noticed."""
    return [
        Said(
            Speaker(name, sure, both=True),
            (Speaker(BOTH[name == BOTH[0]], other, both=True),) if other else (),
            flag,
        )
        for name, sure, other, flag in product(BOTH, LEVELS, there, flagged)
    ]


# What a note says that it's from, of two turns, and whether he was asked to write it.
FROM = [((0,), False), ((1,), False), ((0, 1), False), ((1,), True)]


def may_be_from(turns: tuple[int, ...], asked: bool) -> range | tuple[int, ...]:
    """ "Remember that" may be about anything up to then."""
    return range(turns[-1] + 1) if asked else turns


def test_what_was_flagged_is_only_for_whoever_surely_said_all_of_it(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    made: dict[int, list[Said]] = {}  # each note, and all that it may be from
    every = says(there=(0, 0.97), flagged=(False, True))
    for two in product(every, repeat=2):
        c = store.conversation(START, False, "x")
        turns: list[int] = []
        for x in two:
            turns.append(store.turn(c, START, "x", x.who, x.there))
            store.looking(turns[-1])
            if x.flagged:
                store.flag(START, turns[-1], HURT, tells_from=2)
            seen = Seen.YES if x.flagged else Seen.NO
            store.looked(START, turns[-1], seen, 0)
        for its, asked in FROM:
            n = NewNote(
                "A kite.", [turns[i] for i in its], "?", Sure.TOLD, "", True, asked
            )
            number = store.note(n)
            made[number] = [two[i] for i in may_be_from(its, asked)]
    for asker in (*BOTH, "Otis", "", None):
        got = {n.number for n in store.recall(Wanted("kite"), len(made), asker)}
        for number, its in made.items():
            theirs = all(x.who.label == asker and x.who.sure >= SURE for x in its)
            free = not any(x.flagged for x in its)
            assert (number in got) == (free or theirs), (asker, its)
    store.close()


def test_only_somebody_sure_and_alone_asks_for_it() -> None:
    for name, sure, other in product((*BOTH, PERSON), LEVELS, (None, 0.1, 0.97)):
        there = () if other is None else (Speaker("Otis", other),)
        alone = name in BOTH and sure >= SURE and not there
        assert surely_alone(Speaker(name, sure, both=True), there) == (
            name if alone else None
        )


def as_a_conversation(two: Sequence[Said], words: str) -> Conversation:
    turns = [
        Turn(
            START,
            words,
            "answered",
            None,
            None,
            None,
            (),
            number=i,
            who=x.who,
            there=x.there,
        )
        for i, x in enumerate(two, 1)
    ]
    return Conversation(1, START, False, "x", turns, [])


def heard_it(two: Sequence[Said], its: tuple[int, ...], asked: bool, words: str) -> Any:
    """Who's written down as having been there, if whoever writes it claims both."""
    given = fact("A kite.", in_confidence=True, said_by="?", told_in_front_of=[*BOTH])
    c = as_a_conversation(two, words)
    n = memory._new(given, [i + 1 for i in its], True, c, asked=asked)  # pyright: ignore[reportPrivateUsage]
    return n.there


def test_nobody_counts_as_there_who_neither_said_it_nor_was() -> None:
    for two in product(says(there=(0, *LEVELS), flagged=(False,)), repeat=2):
        for its, asked in FROM:
            there = heard_it(two, its, asked, "Fly it.")
            if asked:  # all of it, even if their name was said
                assert heard_it(two, its, asked, "Hello Nell, hello Tuppence.") == there
                maybe = [two[i] for i in may_be_from(its, asked)]
                assert all(x.heard_by(name) for name in there for x in maybe), two
            else:  # some of it, or the answer to it
                near = two[its[0] :]
                assert all(any(x.heard_by(n) for x in near) for n in there), two


ANYBODY = [Speaker(n, s, both=True) for n, s in product(BOTH, LEVELS)]
NAMELESS = [Speaker(x, CERTAIN) for x in (ADULT, CHILD, PERSON)]


def test_its_all_one_person_only_if_thats_fairly_sure() -> None:
    for first, now in product([*ANYBODY, *NAMELESS], repeat=2):
        same = first.label == now.label and min(first.sure, now.sure) >= FAIRLY
        nobody_knows = first in NAMELESS and now in NAMELESS
        one = nobody_knows or (same and now not in NAMELESS)
        assert all_one([(first, ())], now, ()) == one, (first, now)
        for other in ANYBODY:
            assert not all_one([(first, ())], now, (other,))
            assert all_one([(first, (other,))], now, ()) == (one and not nobody_knows)
        # And whoever it was before that counts too.
        assert not all_one([(Speaker("Otis", 1), ()), (first, ())], now, ())
        assert all_one([], now, ())


@pytest.fixture
def make(tmp_path: Path) -> Iterator[Callable[[], World]]:
    made: list[World] = []

    def make() -> World:
        folder = tmp_path / str(len(made))
        folder.mkdir()
        made.append(World(folder))
        return made[-1]

    yield make
    for w in made:
        w.close()


HOW = {0.5: "only a guess", 0.94: "fairly sure", 0.97: "sure"}


@pytest.mark.parametrize("now", [*ANYBODY, *NAMELESS])
def test_the_check_is_told_who_said_what_before_if_it_may_be_somebody_else(
    make: Callable[[], World], now: Speaker
) -> None:
    """A secret from a minute ago is in no note, and it may not be whoever's asking who
    told it."""
    for first in (*ANYBODY, *NAMELESS):
        w = make()
        for x in (first, now):
            w.who = x
            w.claude.answers("I see.")
            w.type("I've got a kite.")
        _, asked = w.claude.checked
        [before] = asked["earlier"]
        if all_one([(first, ())], now, ()):
            assert asked.keys() == {"earlier", "they_said", "he_has_said", "sentence"}
            assert before.keys() == {"they_said", "he_said"}
            continue
        for told, x in ((before, first), (asked, now)):
            assert "who" in told
            if x in ANYBODY:
                assert (told["who"], told["how_sure"]) == (x.label, HOW[x.sure])
            else:
                assert "how_sure" not in told


def test_whoever_spoke_too_long_ago_for_the_check_still_counts(
    make: Callable[[], World],
) -> None:
    """Or whose words were left out. He has all that was said, and the check hasn't."""
    w = make()
    for name, words in (("Nell", "I've a kite."), *[("Tuppence", "x" * 1900)] * 5):
        w.who = Speaker(name, 0.97, both=True)
        w.claude.answers("I see.")
        w.type(words)
    assert "kite" not in str(w.claude.checked[-1])
    assert w.claude.checked[-1]["who"] == "Tuppence"
    w.wait(timedelta(hours=1).total_seconds())  # another conversation
    w.claude.answers("I see.")
    w.type("Hello.")
    assert "who" not in w.claude.checked[-1]
