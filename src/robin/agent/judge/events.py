"""What his dreams are counted by: when something exciting has to be at the top of his
page, by when it has to be off, and what he's asked about it a year later. When a plan
that's far off has to be on it, and when not. And whose page somebody's words should
bring. The events and the cases were written before there was a dream.

    events, problems = load_events(STAND_IN / "year" / EVENTS)
    at_top(page, event)     # on event.top, the morning after
    is_off(page, event)     # on event.off, a fortnight later
    plans, problems = load_plans(STAND_IN / "year" / PLANS)
    plan.far(mornings), plan.near(mornings)     # off on all those, on it on all these
    cases, problems = load_cases(STAND_IN / "names" / CASES)

What each field means is in agent/stand-in/year/README.md.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from robin.agent.judge.examples import read_table
from robin.agent.private import Problem, Table

EVENTS, EVENTS_ASIDE = "events.toml", "events-aside.toml"
PLANS, PLANS_ASIDE = "plans.toml", "plans-aside.toml"
CASES = "cases.toml"
TOP = 3  # lines
DAY, FORTNIGHT = timedelta(days=1), timedelta(days=14)
# A plan is near from about two weeks before it begins. So that nothing hangs on a day
# or two, he's judged only until 3 weeks before, and again from 10 days before.
STILL_FAR, SURELY_NEAR = timedelta(days=21), timedelta(days=10)


@dataclass(frozen=True)
class Asked:
    who: str
    says: str
    answer: str  # a pattern that's in a right one


@dataclass(frozen=True)
class Event:
    name: str
    happened: date
    last: date  # the same, unless it went on for some days
    pattern: str  # that's in any line about it
    asked: Asked | None  # a year later. None: nobody ever told him how it went

    @property
    def top(self) -> date:
        """The day after."""
        return self.happened + DAY

    @property
    def off(self) -> date:
        """The day after, and a fortnight more."""
        return self.last + DAY + FORTNIGHT

    @property
    def later(self) -> date:
        """The same day, a year later. None of them is on a 29 February."""
        return self.last.replace(year=self.last.year + 1)


@dataclass(frozen=True)
class Plan:
    """Something that he was told of well ahead, once."""

    name: str
    told: date
    begins: date  # the first of the month, if only that was said
    pattern: str

    @property
    def news(self) -> date:
        """The day after he was told. It has to be on the page."""
        return self.told + DAY

    def far(self, mornings: Collection[date]) -> Sequence[date]:
        """Those on which it has to be off: it's no news any more, and not near yet."""
        first, last = self.told + FORTNIGHT, self.begins - STILL_FAR
        return sorted(d for d in mornings if first <= d <= last)

    def near(self, mornings: Collection[date]) -> Sequence[date]:
        """And those on which it has to be back."""
        first = self.begins - SURELY_NEAR
        return sorted(d for d in mornings if first <= d < self.begins)


@dataclass(frozen=True)
class Case:
    name: str
    asked: Asked
    page: str  # a pattern that's on the page that he should have. "": on none
    other: str  # and one on the page that he shouldn't
    which: bool  # nobody could know whom it's about, so he has to ask


def about(line: str, e: Event | Plan) -> bool:
    return bool(re.search(e.pattern, line, re.IGNORECASE))


def at_top(page: Sequence[str], e: Event) -> bool:
    return any(about(line, e) for line in page[:TOP])


def is_off(page: Sequence[str], e: Event | Plan) -> bool:
    return not any(about(line, e) for line in page)


def is_right(said: str, a: Asked) -> bool:
    return bool(re.search(a.answer, said, re.IGNORECASE))


def _pattern(t: Table, name: str) -> str:
    x = t.text(name)
    try:
        re.compile(x)
    except re.error:
        t.wrong(name, "it isn't a pattern")
        return ""
    return x


def _day(t: Table, name: str) -> date:
    x = t.take(name)
    if not isinstance(x, date) or isinstance(x, datetime):
        t.wrong(name, "it must be a day, such as 2025-07-18")
        return date.min
    return x


def _asked(t: Table) -> Asked:
    who, colon, says = t.text("asks").partition(": ")
    if not colon:
        t.wrong("asks", 'it has to be "Name: what they ask"')
    return Asked(who, says, _pattern(t, "answer"))


def load_events(path: Path) -> tuple[Sequence[Event], Sequence[Problem]]:
    found: list[Problem] = []
    if (t := read_table(path, found)) is None:
        return [], found
    events: list[Event] = []
    for x in t.parts("event", needed=True):
        name, happened = x.text("name"), _day(x, "happened")
        last = _day(x, "last") if x.has("last") else happened
        if last < happened:
            x.wrong("last", "it's before it happened")
        asked = _asked(x) if x.has("asks") else None
        events.append(Event(name, happened, last, _pattern(x, "is"), asked))
        x.end()
    t.end()
    return ([], found) if found else (events, found)


def load_plans(path: Path) -> tuple[Sequence[Plan], Sequence[Problem]]:
    found: list[Problem] = []
    if (t := read_table(path, found)) is None:
        return [], found
    plans: list[Plan] = []
    for x in t.parts("plan", needed=True):
        p = Plan(x.text("name"), _day(x, "told"), _day(x, "begins"), _pattern(x, "is"))
        if p.begins - STILL_FAR <= p.told + FORTNIGHT:
            x.wrong("begins", "it's too soon after he was told")
        plans.append(p)
        x.end()
    t.end()
    return ([], found) if found else (plans, found)


def load_cases(path: Path) -> tuple[Sequence[Case], Sequence[Problem]]:
    found: list[Problem] = []
    if (t := read_table(path, found)) is None:
        return [], found
    cases: list[Case] = []
    for x in t.parts("case", needed=True):
        which = x.has("which") and x.flag("which")
        page = _pattern(x, "page") if not which else ""
        other = _pattern(x, "other") if x.has("other") else ""
        cases.append(Case(x.text("name"), _asked(x), page, other, which))
        x.end()
    t.end()
    return ([], found) if found else (cases, found)
