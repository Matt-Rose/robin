"""Who is there, and which of them spoke? robin.interface.company. All are scenes."""

from pathlib import Path

import numpy as np
import pytest

from robin.interface.around import NEAR, Somebody
from robin.interface.company import LATELY, STRONG, Company
from robin.interface.faces import Look
from robin.interface.learnt import Learnt, Numbers
from robin.interface.together import NOBODY

NAMES = {"ana": "Ana", "ben": "Ben", "cat": "Cat", "dot": "Dot"}
WORDS = 100.0, 102.0


def one(at: int) -> Numbers:
    return np.eye(512, dtype=np.float32)[at]


def face(who: str, left: float, much: float = 0.7, strength: float = 22) -> Somebody:
    """Somebody who's that much like one of them. "": nobody whom he knows."""
    if not who:
        return Somebody(left, (Look(one(300), strength),))
    mine = one([*NAMES].index(who))
    look = (much * mine + np.sqrt(1 - much**2) * one(400)).astype(np.float32)
    return Somebody(left, (Look(look, strength),))


@pytest.fixture
def company(tmp_path: Path) -> Company:
    for n, who in enumerate(NAMES):
        np.save(tmp_path / f"{who}.npy", one(n)[None])
    return Company(Learnt(tmp_path, NAMES))


def test_of_two_people_its_the_one_where_the_voice_came_from(company: Company) -> None:
    talk = company.spoke(None, 30, WORDS, [face("ana", 32), face("ben", -30)])
    assert talk.who.person == "Ana" and not talk.who.both
    assert [x.person for x in talk.there] == ["Ben"]


def test_voice_and_face_together_are_both(company: Company) -> None:
    talk = company.spoke({"Ana": 0.7}, 30, WORDS, [face("ana", 32)])
    assert talk.who.person == "Ana" and talk.who.both and not talk.there


def test_two_side_by_side_say_who_may_be_there_and_not_who_spoke(
    company: Company,
) -> None:
    people = [face("ana", 32), face("ben", 20)]
    talk = company.spoke(None, 30, WORDS, people)
    assert talk.who == NOBODY and {x.person for x in talk.there} == {"Ana", "Ben"}
    talk = company.spoke({"Ana": 0.7}, 30, WORDS, people)
    assert talk.who.person == "Ana" and not talk.who.both
    assert [x.person for x in talk.there] == ["Ben"]


def test_without_a_direction_the_faces_dont_say_who_spoke(company: Company) -> None:
    talk = company.spoke({"Ana": 0.7}, None, WORDS, [face("ana", 0)])
    assert talk.who.person == "Ana" and not talk.who.both and not talk.there


def test_somebody_behind_him_isnt_whoever_hes_looking_at(company: Company) -> None:
    talk = company.spoke(None, 30 + NEAR + 1, WORDS, [face("ana", 30)])
    assert talk.who == NOBODY and [x.person for x in talk.there] == ["Ana"]


def test_a_voice_that_isnt_hers_from_where_she_is(company: Company) -> None:
    """A friend behind him, say, whose voice seems to come from in front."""
    talk = company.spoke({"Ana": 0.0}, 30, WORDS, [face("ana", 32)])
    assert talk.who == NOBODY


def test_four_at_a_game_of_whom_one_never_speaks_and_one_goes_out(
    company: Company,
) -> None:
    seats = {"ana": 60.0, "ben": 20.0, "cat": -20.0, "dot": -60.0}
    at = 100.0
    for who in ("ana", "ben", "cat"):  # he looks at each, and Dot never says a word
        people = [face(x, left) for x, left in seats.items()]
        company.saw(at, people)
        talk = company.spoke(None, seats[who], (at, at + 1), people)
        assert talk.who.person == NAMES[who] and len(talk.there) == 3
        at += 10
    gone = at
    for _ in range(6):  # Cat goes out
        people = [face(x, left) for x, left in seats.items() if x != "cat"]
        company.saw(at, people)
        talk = company.spoke(None, 60, (at, at + 1), people)
        assert {x.person for x in talk.there} == {"Ben", "Dot"}
        assert [x.person for x, _ in talk.lately] == ["Cat"]
        assert talk.lately[0][1] == pytest.approx(at - gone + 10)
        at += 10


def test_who_was_there_long_ago_isnt_lately(company: Company) -> None:
    company.saw(WORDS[1] - LATELY - 1, [face("ana", 0)])
    company.saw(WORDS[1] - LATELY + 1, [face("ben", 0)])
    assert [x.person for x, _ in company.spoke(None, 0, WORDS, []).lately] == ["Ben"]


def test_somebody_who_only_spoke_was_there_too(company: Company) -> None:
    company.spoke({"Ana": 0.7}, None, WORDS, [])
    [(who, ago)] = company.spoke(None, None, (110, 112), []).lately
    assert who.person == "Ana" and ago == 10 and not who.both


def test_somebody_who_was_both_is_lately_only_a_sighting(company: Company) -> None:
    """A confidence needs both at the time, and this is from before."""
    talk = company.spoke({"Ana": 0.7}, 0, WORDS, [face("ana", 0)])
    assert talk.who.both
    [(who, _)] = company.spoke(None, None, (110, 112), []).lately
    assert who.person == "Ana" and not who.both


def test_when_he_falls_asleep_its_all_forgotten(company: Company) -> None:
    company.saw(100, [face("ana", 0)])
    company.forget()
    assert not company.spoke(None, 0, WORDS, []).lately


def test_strangers_are_somebody_else_and_none_is_counted_twice(
    company: Company,
) -> None:
    people = [face("", 50), face("", -50), face("ana", 0), face("ana", 10, 0.5)]
    talk = company.spoke(None, None, WORDS, people)
    assert [x.person for x in talk.there] == ["Ana", None, None]
    assert talk.there[0].sure > 0.9


def test_if_nobody_looked_at_the_faces_theyre_only_somebody(company: Company) -> None:
    talk = company.spoke(None, 0, WORDS, [Somebody(0, ()), Somebody(40, ())])
    assert talk.who == NOBODY and talk.there == (NOBODY,)


def test_a_poor_look_doesnt_take_a_name_away(company: Company) -> None:
    for strength, known in ((STRONG - 1, True), (STRONG, False)):
        poor = face("ana", 0, 0.1, strength)
        talk = company.spoke({"Ana": 0.55}, 0, WORDS, [poor])
        assert (talk.who.person == "Ana") is known


def test_a_few_looks_are_better_than_one(company: Company) -> None:
    """Each has something of its own, and that averages out."""
    looks = tuple(
        Look((0.4 * one(0) + np.sqrt(0.84) * one(100 + n)).astype(np.float32), 20)
        for n in range(8)
    )
    alone = company.spoke(None, 0, WORDS, [Somebody(0, looks[:1])])
    assert alone.who == NOBODY
    assert company.spoke(None, 0, WORDS, [Somebody(0, looks)]).who.person == "Ana"


def test_numbers_that_arent_are_nobodys(company: Company) -> None:
    junk = Look(np.full(512, np.nan, np.float32), 22)
    people = [Somebody(0, (junk,))]
    assert company.spoke(None, 0, WORDS, people).who == NOBODY
    talk = company.spoke({"Ana": 0.7}, 0, WORDS, people)  # and take no name away
    assert talk.who.person == "Ana" and not talk.who.both
