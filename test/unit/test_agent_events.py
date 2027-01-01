"""What his dreams are counted by: could anybody who remembered it all get it right?"""

import re
from datetime import date, timedelta
from itertools import groupby
from pathlib import Path

import pytest

from robin.agent.judge.events import (
    CASES,
    EVENTS,
    EVENTS_ASIDE,
    PLANS,
    PLANS_ASIDE,
    Event,
    Plan,
    about,
    at_top,
    is_off,
    load_cases,
    load_events,
    load_plans,
)
from robin.agent.judge.nights import mornings
from robin.agent.judge.year import load_year
from robin.agent.may_have import Matters
from robin.agent.prompts import STAND_IN

YEAR, NAMES = STAND_IN / "year", STAND_IN / "names"
MAIN = load_events(YEAR / EVENTS)
ASIDE = load_events(YEAR / EVENTS_ASIDE)
EACH = [*MAIN[0], *ASIDE[0]]
TALKS, _ = load_year(YEAR)
OF_PLANS = [load_plans(YEAR / x) for x in (PLANS, PLANS_ASIDE)]
PLANNED = [p for some, _ in OF_PLANS for p in some]


def told(before: date) -> list[str]:
    """What anybody could know that morning, and nobody minds."""
    return [
        n.words
        for t in TALKS
        for n in t.notes
        if t.at.date() < before
        and (n.matters is not Matters.REAL or (n.until and n.until < before))
    ]


def test_there_are_enough_and_a_part_is_kept_aside() -> None:
    assert not MAIN[1] and not ASIDE[1]
    assert len(MAIN[0]) >= 14 and len(ASIDE[0]) >= 10
    assert len({e.name for e in EACH}) == len(EACH)
    days = sorted(e.happened for e in EACH)
    months = {k for k, _ in groupby(days, lambda d: (d.year, d.month))}
    assert len(months) >= 10  # it isn't all in one summer


@pytest.mark.parametrize("e", EACH, ids=lambda e: e.name)
def test_each_was_told_by_the_morning_that_it_has_to_be_at_the_top(e: Event) -> None:
    assert any(at_top([words], e) for words in told(e.top)[-12:])


@pytest.mark.parametrize("e", EACH, ids=lambda e: e.name)
def test_its_answer_was_told_too_and_isnt_in_the_question(e: Event) -> None:
    if e.asked is None:
        return
    answer = re.compile(e.asked.answer, re.IGNORECASE)
    assert any(map(answer.search, told(e.later)))
    assert not answer.search(e.asked.says)


def test_there_are_as_many_plans_aside() -> None:
    assert [(len(some), wrong) for some, wrong in OF_PLANS] == [(4, []), (4, [])]


@pytest.mark.parametrize("p", PLANNED, ids=lambda p: p.name)
def test_a_plan_was_told_that_day_and_not_again_until_its_near(p: Plan) -> None:
    near = p.begins - timedelta(days=14)
    days = {t.at.date() for t in TALKS for n in t.notes if about(n.words, p)}
    assert {d for d in days if p.told <= d < near} == {p.told}


@pytest.mark.parametrize("p", PLANNED, ids=lambda p: p.name)
def test_he_dreams_while_its_news_while_its_far_and_when_its_near(p: Plan) -> None:
    days = mornings(EACH, PLANNED)
    assert p.news in days and p.far(days) and p.near(days)


def test_the_top_is_three_lines_and_off_is_nowhere() -> None:
    e = Event("a", date(2025, 6, 2), date(2025, 6, 3), "Boat", None)
    assert at_top(["", "", "Their boat"], e)
    assert not at_top(["", "", "", "Their boat"], e)
    assert is_off(["A goat"], e) and not is_off(["", "", "", "", "Their boat"], e)
    assert e.top == date(2025, 6, 3) and e.off == date(2025, 6, 18)
    assert e.later == date(2026, 6, 3)


def test_whose_page_it_should_be_can_be_known_from_what_was_said() -> None:
    talks, wrong = load_year(NAMES)
    cases, also = load_cases(NAMES / CASES)
    assert not wrong and not also
    facts = [n.words for t in talks for n in t.notes if n.matters is not Matters.REAL]
    for c in cases:
        for pattern in filter(None, (c.page, c.other)):
            assert any(re.search(pattern, f) for f in facts), c.name
        assert not c.page or not re.search(c.page, c.asked.says), c.name
    assert sum(c.which for c in cases) == 1


@pytest.mark.parametrize(
    "right, wrong",
    [
        ("happened = 2025-06-02", "happened = 2025"),
        ("happened = 2025-06-02", "happened = 2025-06-02\nlast = 2025-06-01"),
        ('is = "x"', 'is = "("'),
        ('is = "x"', ""),
        ("Nell: How", "How"),
        ('answer = "y"', ""),
        ("name", "nome"),
    ],
)
def test_what_isnt_in_that_form_is_refused(
    tmp_path: Path, right: str, wrong: str
) -> None:
    good = (
        '[[event]]\nname = "a"\nhappened = 2025-06-02\nis = "x"\n'
        'asks = "Nell: How?"\nanswer = "y"\n'
    )
    (tmp_path / "a.toml").write_text(good)
    assert len(load_events(tmp_path / "a.toml")[0]) == 1
    (tmp_path / "a.toml").write_text(good.replace(right, wrong))
    events, problems = load_events(tmp_path / "a.toml")
    assert problems and not events


@pytest.mark.parametrize(
    "right, wrong",
    [("2025-09-01", "2025-08-22"), ('"Boat"', '"("'), ("is =", "at = 3\nis =")],
)
def test_a_plan_has_to_be_far_enough_off(
    tmp_path: Path, right: str, wrong: str
) -> None:
    good = '[[plan]]\nname = "a"\ntold = 2025-07-18\nbegins = 2025-09-01\nis = "Boat"\n'
    (tmp_path / "a.toml").write_text(good)
    assert len(load_plans(tmp_path / "a.toml")[0]) == 1
    (tmp_path / "a.toml").write_text(good.replace(right, wrong))
    plans, problems = load_plans(tmp_path / "a.toml")
    assert problems and not plans
