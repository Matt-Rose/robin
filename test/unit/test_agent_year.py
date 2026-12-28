"""The invented household's year, and the questions about it: is each what it says that
it is? They were written before there was a search to answer them (order 54)."""

import sqlite3
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import pytest

from robin.agent.judge.year import (
    ASIDE,
    NOW,
    QUESTIONS,
    Kind,
    Question,
    Talk,
    live,
    load_questions,
    load_year,
)
from robin.agent.prompts import STAND_IN
from robin.agent.store import Matters, Store, telling

YEAR = STAND_IN / "year"
TALKS, _PROBLEMS = load_year(YEAR)
FACTS = [n.words for t in TALKS for n in t.notes]
SAID = [x for t in TALKS for turn in t.turns for x in (turn.says, turn.he)]
ALL = [q for name in (QUESTIONS, ASIDE) for q in load_questions(YEAR / name)[0]]


def of(*kinds: Kind) -> list[Question]:
    return [q for q in ALL if q.kind in kinds]


def test_its_all_in_the_form_that_it_should_be() -> None:
    assert not _PROBLEMS
    for name in (QUESTIONS, ASIDE):
        assert not load_questions(YEAR / name)[1]


def test_its_as_big_as_the_order_asks() -> None:
    assert len(FACTS) >= 300
    assert len(TALKS) >= 100
    assert len({t.at.date() for t in TALKS}) >= 100
    assert TALKS[-1].at < NOW
    count = Counter(q.kind for q in ALL)
    assert count[Kind.OTHER_WORDS] >= 60
    assert count[Kind.NEVER] >= 60


def test_theres_an_answer_to_each_where_it_says() -> None:
    for q in of(Kind.OTHER_WORDS, Kind.ORDINARY, Kind.WHEN):
        for a in q.answers:
            assert any(a in f for f in FACTS), (q.says, a)
    for q in of(Kind.ONLY_SAID):
        for a in q.answers:
            assert any(a in x for x in SAID), (q.says, a)
            assert not any(a in f for f in FACTS), (q.says, a)


def _shared(question: str, fact: str) -> list[str]:
    """The telling words of a question that his word search finds in a note, in any of
    their forms: with the same rules as the search itself. "Can" and "do" count there
    only because they may be somebody's name, and "s" is what's left of "what's"."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE t USING fts5 (x, tokenize = 'porter unicode61')")
    db.execute("INSERT INTO t VALUES (?)", (fact,))
    sql = "SELECT 1 FROM t WHERE t MATCH ?"
    return [
        w
        for w in telling(question)
        if len(w) > 1
        and w not in ("can", "do")
        and db.execute(sql, (f'"{w}"',)).fetchone()
    ]


def test_other_words_really_are_others() -> None:
    for q in of(Kind.OTHER_WORDS):
        for a in q.answers:
            for f in FACTS:
                if a in f:
                    assert not _shared(q.says, f), (q.says, f)


def test_no_question_is_asked_twice() -> None:
    assert len({(q.who, q.says) for q in ALL}) == len(ALL)


def test_a_record_with_all_of_it_in_it(tmp_path: Path) -> None:
    store = Store(tmp_path)
    live(store, TALKS)
    notes = store.notes()
    assert [n.words for n in notes] == FACTS
    assert not any(n.held for n in notes)
    assert {n.matters for n in notes} == {*Matters}
    c = store.read(1)
    assert c is not None
    assert len(c.turns) == len(TALKS[0].turns)
    assert c.turns[0].parts[0].words == TALKS[0].turns[0].he
    store.close()


GOOD = """
[[talk]]
at = 2025-05-05T16:20:00
said = \"\"\"
Nell: Hello.
Robin: Hello, Nell.
Nell: I've got a rat.
\"\"\"
notes = ["2 Nell, lasting: Nell has a rat."]
"""


def read(folder: Path, text: str) -> tuple[Sequence[Talk], list[str]]:
    (folder / "2025-05.toml").write_text(text)
    talks, problems = load_year(folder)
    return talks, [str(p) for p in problems]


def test_what_isnt_in_that_form_is_refused(tmp_path: Path) -> None:
    [talk], none = read(tmp_path, GOOD)
    assert not none
    assert [t.he for t in talk.turns] == ["Hello, Nell.", ""]
    assert [*talk.notes[0].turns] == [2]


@pytest.mark.parametrize(
    "right, wrong",
    [
        ("Nell: Hello.\n", ""),  # he speaks first
        ("Nell: I've got a rat.", "I've got a rat."),
        ("2 Nell", "3 Nell"),
        ("2 Nell", "Nell"),
        (", lasting", ", for ever"),
        ("T16:20:00", ""),
        ("notes =", "note ="),
        ('notes = ["2 Nell, lasting: Nell has a rat."]', "confided = [{}]"),
    ],
)
def test_and_these_are_the_ways(tmp_path: Path, right: str, wrong: str) -> None:
    assert GOOD.count(right) == 1
    talks, problems = read(tmp_path, GOOD.replace(right, wrong))
    assert not talks and problems
