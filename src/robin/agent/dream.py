"""What's asked of Claude at night, and what's made of the answers. night.py does it.

    asked = to_sort(day, new, older, people, home.about, prompts.sort)
    sorting = as_sorted(asked, text)            # whom and which day each is about
    asked = to_page(day, notes, home.about, prompts.page)
    asked = to_person(day, somebody, notes, home.about, prompts.person)
    asked = to_himself(day, notes, home.about, prompts.himself)
    draft = drafted(asked, text)                # lines, each with its notes
    checked = to_check(day, draft.all, prompts.check)
    lines = mended(draft.lines, checked, text)  # and nothing that isn't in those

Nobody waits for any of it. Whoever dreams is never given a real confidence, or anything
that was flagged for the adults: store.py sees to that. A page is written from the notes
each time, and never from an earlier page. Another Claude then reads each line against
its own notes and nothing else. Where one says more than they do, the notes' own words
are put there instead. Design: agent/README.md, "The dream".
"""

import json
import re
from calendar import month_name
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, cast

from robin.agent.claude import Request
from robin.agent.may_have import Matters
from robin.agent.models import DREAM, LINES, Model
from robin.agent.store import (
    ROBIN,
    His,
    Nickname,
    Note,
    Somebody,
    Sorted,
    Sorting,
    Sure,
    Written,
    has_name,
    is_theirs,
    named_in,
    untitled,
)

AT_ONCE = 40  # new notes, sorted in one go
OLDER = 30  # from before, that go with them
WORDS = 1000  # on the page of what's going on now
ABOUT = 300  # and on somebody's
WHO = 20  # and in who they are. It's asked for 12
LONGEST = 500  # letters in a line
FROM = 12  # notes behind one line
WRITING = 240.0  # s for each. Nobody waits
# Each limit below leaves room to think. In 30 nights nothing took half of it, but with
# 80 tokens a line for the check, one answer was cut short, and so were all its tries.

_TEXT = {"type": "string"}
_YES = {"type": "boolean"}
_WHOLE = {"type": "integer"}
_NUMBERS = {"type": "array", "items": _WHOLE}


def _one(**fields: Mapping[str, Any]) -> Mapping[str, Any]:
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def _each(**fields: Mapping[str, Any]) -> Mapping[str, Any]:
    return {"type": "array", "items": _one(**fields)}


SORT_SHAPE = _one(
    people=_each(
        person=_WHOLE,
        name=_TEXT,
        also_called=_each(name=_TEXT, only_by=_TEXT, memory=_WHOLE),
        memories=_NUMBERS,
    ),
    memories=_each(
        number=_WHOLE, day=_TEXT, month=_TEXT, every_year=_YES, instead_of=_NUMBERS
    ),
)
_LINES = {"lines": _each(line=_TEXT, **{"from": _NUMBERS})}
PAGE_SHAPE = _one(**_LINES)
PERSON_SHAPE = _one(who=_TEXT, who_from=_NUMBERS, **_LINES)
CHECK_SHAPE = _one(lines=_each(number=_WHOLE, missing=_TEXT, verdict=_YES))
SHAPES = SORT_SHAPE, PAGE_SHAPE, PERSON_SHAPE, CHECK_SHAPE


@dataclass(frozen=True)
class Asked:
    """What's sent, and which note each number in it stands for."""

    request: Request
    notes: Mapping[int, Note]
    new: Collection[int] = ()  # those of the numbers that are to be sorted
    today: date = date.min


@dataclass(frozen=True)
class Draft:
    lines: Sequence[Written]
    who: Written | None = None  # they are, on somebody's page

    @property
    def all(self) -> Sequence[Written]:
        return [*([self.who] if self.who else []), *self.lines]


def _date(d: date) -> str:
    return f"{d:%A} {d.day} {d:%B %Y}"


def _numbered(notes: Sequence[Note]) -> Mapping[int, Note]:
    return dict(enumerate(notes, 1))


def _memory(number: int, n: Note) -> dict[str, Any]:
    one: dict[str, Any] = {
        "number": number,
        "fact": n.words,
        "said_by": n.said_by,
        "told": _date(n.at.date()),
    }
    if n.sure is Sure.GUESSED:
        one["not_sure_who_said_it"] = True
    if n.by_adult:
        one["by_an_adult"] = True
    if n.his is His.PROMISED:
        one["it_said_it_would"] = True
    return one


def _more(
    number: int, n: Note, today: date, new: Collection[int], last: Collection[int]
) -> dict[str, Any]:
    one = _memory(number, n)
    one |= {"new": True} if n.number in new else {}
    one |= {"on_last_page": True} if n.number in last else {}
    if n.day is not None:
        one["about_day"] = _date(n.day)
        one |= {"every_year": True} if n.yearly else {}
    if n.month is not None:
        one["about_month"] = f"{n.month:%B %Y}"
    if n.confided(today) is not Matters.NO:
        one["in_confidence"] = n.whose
    return one


def _ago(n: Note, today: date) -> dict[str, Any]:
    """How old it is, or how far off, which the program counts better than Claude does.
    Of what's still to come both count: how near it is, and whether it's news. Nothing
    if it comes each year: then what counts is its day."""
    if n.yearly:
        return {}
    told, begins, ends = n.at.date(), n.day or n.month, n.last_day
    if begins is not None and begins > today:
        ahead = {"days_ahead": (begins - today).days}
        return {**ahead, "told_days_ago": (today - told).days}
    if ends is not None and ends >= today:
        return {}
    return {"days_ago": (today - (max(told, ends) if ends else told)).days}


def _request(
    model: Model, prompt: str, about: Mapping[str, Any], shape: Mapping[str, Any]
) -> Request:
    message = {"role": "user", "content": json.dumps(about, ensure_ascii=False)}
    return Request(model, prompt, (message,), shape, patience=WRITING)


# ---- sorting what's new ----


def to_sort(
    today: date,
    new: Sequence[Note],
    older: Sequence[Note],
    people: Sequence[Somebody],
    adults_wrote: str,
    prompt: str,
    model: Model = DREAM,
) -> Asked:
    notes = _numbered([*older, *new])
    fresh = range(len(older) + 1, len(notes) + 1)
    about = {
        "today": _date(today),
        "adults_wrote": adults_wrote,
        "people": [as_known(p, number="person") for p in people],
        "older": [_memory(i, n) for i, n in notes.items() if i not in fresh],
        "memories": [_memory(i, notes[i]) for i in fresh],
    }
    # A line for each, and for whomever they're about.
    model = replace(model, most=min(model.most, 1500 + 200 * len(new)))
    return Asked(_request(model, prompt, about, SORT_SHAPE), notes, fresh, today)


def as_known(p: Somebody, number: str) -> dict[str, Any]:
    """One of those that he knows, in a line."""
    one: dict[str, Any] = {number: p.number, "name": p.name}
    if p.nicknames:
        one["also_called"] = [
            f"{x.name} (only by {x.only_by})" if x.only_by else x.name
            for x in p.nicknames
        ]
    return {**one, "who": p.who} if p.who else one


def _answer(text: str) -> dict[str, Any] | None:
    try:
        x: Any = json.loads(text)
    except ValueError:
        return None
    return cast(dict[str, Any], x) if isinstance(x, dict) else None


def _list(x: Any) -> list[Any]:
    return cast(list[Any], x) if isinstance(x, list) else []


def _numbers(x: Any, among: Collection[int]) -> list[int]:
    return [i for i in dict.fromkeys(_list(x)) if type(i) is int and i in among]


def _words(x: Any, most: int = LONGEST) -> str:
    """On one line. "" if it's no use."""
    words = " ".join(x.split()) if isinstance(x, str) else ""
    return words if len(words) <= most else ""


def _is_older(old: Note, n: Note) -> bool:
    """By when each was first spoken of. But what he promised in the course of one
    conversation may be done, or let off, by something that began before that: all of an
    afternoon can be in one note. So there his promises count as the older ones."""
    its, by = old.his is His.PROMISED, n.his is His.PROMISED
    if old.conversation == n.conversation is not None and its != by:
        return its
    return (old.at, old.number) < (n.at, n.number)


def _may_close(n: Note, old: Note) -> bool:
    """What he said he'd do is over once he has done it, once an adult has written so on
    his page, or once somebody says so whom it's about. Others only say it."""
    if old.his is not His.PROMISED or n.his or n.by_adult:
        return True
    return named_in(n.said_by, old.words, old.others)


def as_sorted(a: Asked, text: str, people: Sequence[Somebody]) -> Sorting | None:
    """`people` are those that he knows already. None: it isn't an answer. A name counts
    only if a memory has it, so that he never knows anybody by one that nobody has said.
    The same goes for whose word a nickname is. If that isn't in its memory there's no
    nickname, or "Gran" would be anybody's."""
    whole = _answer(text)
    if whole is None or not {"people", "memories"} <= whole.keys():
        return None
    each: dict[int, Sorted] = {a.notes[i].number: Sorted() for i in a.new}
    for one in _list(whole["memories"]):
        try:
            i = one["number"]
            if i not in a.new:
                continue
            n, day = a.notes[i], _day(one["day"])
            instead = tuple(
                a.notes[x].number
                for x in _numbers(one["instead_of"], a.notes.keys())
                if _is_older(a.notes[x], n)
                and (n.by_adult or not a.notes[x].by_adult)
                and _may_close(n, a.notes[x])
            )
            yearly = day is not None and one["every_year"] is True
            month = _day(f"{one['month']}-01") if day is None else None
            if month is not None and month < n.at.date().replace(day=1):
                month = None  # it's only for what was still to come
            each[n.number] = Sorted(day, yearly, instead, month)
        except KeyError, TypeError:
            continue
    found: list[Somebody] = []
    about: list[Sequence[int]] = []
    for one in _list(whole["people"]):
        try:
            its = [a.notes[i] for i in _numbers(one["memories"], a.new)]
            known = one["person"]
            known = next((p for p in people if p.number == known), None)
            if known is not None and is_theirs(known.name, ROBIN):
                its = [n for n in its if not n.his]  # it's himself in those
            known = known.number if known is not None else 0
            name = _words(one["name"], 60)
            # His own name is in what he did himself, and nobody else is meant by it.
            if not any(
                has_name(name, n.words, n.said_by)
                and not (n.his and is_theirs(name, ROBIN))
                for n in its
            ):
                name = ""
            if not its or not (known or name):
                continue
            nicknames = [
                Nickname(nick, by, n.number)
                for x in _list(one["also_called"])
                if (nick := _words(x["name"], 60))
                and x["memory"] in a.new
                and nick != name
                and named_in(nick, (n := a.notes[x["memory"]]).words)
                and (by := _whose(" ".join(str(x["only_by"]).split()), n, people))
                is not None
            ]
            found.append(Somebody(known, name, "", nicknames))
            about.append([n.number for n in its])
        except KeyError, TypeError:
            continue
    return Sorting(each, list(zip(found, about, strict=True)))


def _whose(by: str, n: Note, people: Sequence[Somebody]) -> str | None:
    """Whose word it is, as that memory has it, so that it's found when they're deleted.
    Claude may give more of their name, or another of those that they have. "": it's
    everybody's. None: they aren't in it, or it could be somebody else. Losing a
    nickname is better than a wrong one."""
    if not by or named_in(by, n.words, n.said_by):
        return by
    known = [[p.name, *(x.name for x in p.nicknames)] for p in people]
    who = [its for its in known if any(is_theirs(by, x) for x in its)]
    if not who and n.said_by and is_theirs(by, n.said_by):
        who = [[n.said_by]]
    if len(who) != 1:
        return None
    [its] = who
    others = [other for each in known if each is not its for other in each]
    for x in (*its, *(w for name in its for w in _given(name))):
        if any(is_theirs(other, x) for other in others):
            continue
        if _alone(x, n.words) or _alone(x, n.said_by):
            return x
    return None


def _given(name: str) -> list[str]:
    """Their own given name, as "Tuppence" is of Tuppence Smith. In "Mr Pym", "our
    postman" and "Tuppence's gran" there's none."""
    words = untitled(name)
    whole = len(words) > 1 and all(w[0].isupper() for w in words)
    return words[:1] if whole and not re.search(r"['\u2019]s?(?!\w)", name) else []


def _alone(name: str, text: str) -> bool:
    """Is that all that it says of their name there? "Zuri Jones" says more than
    "Zuri"."""
    its = [*re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", text)]
    after = [text[m.end() :][:2] for m in its]
    return bool(its) and not any(x[:1] in " -" and x[1:].isupper() for x in after)


def _day(x: Any) -> date | None:
    try:
        return date.fromisoformat(x) if isinstance(x, str) and x else None
    except ValueError:
        return None


# ---- writing the pages ----


def to_page(
    today: date,
    notes: Sequence[Note],
    new: Collection[int],
    last: Collection[int],
    adults_wrote: str,
    prompt: str,
    model: Model = DREAM,
) -> Asked:
    """`new` and `last` are the numbers of notes: told since the last page, and behind
    a line on it."""
    each = _numbered(notes)
    about = {
        "today": _date(today),
        "adults_wrote": adults_wrote,
        "memories": [
            _more(i, n, today, new, last) | _ago(n, today) for i, n in each.items()
        ],
    }
    return Asked(_request(model, prompt, about, PAGE_SHAPE), each, today=today)


def to_person(
    today: date,
    who: Somebody,
    notes: Sequence[Note],
    last: Collection[int],
    adults_wrote: str,
    prompt: str,
    model: Model = DREAM,
) -> Asked:
    each = _numbered(notes)
    about = {
        "today": _date(today),
        "about": {k: x for k, x in as_known(who, "person").items() if k != "person"},
        "adults_wrote": adults_wrote,
        "memories": [_more(i, n, today, (), last) for i, n in each.items()],
    }
    model = replace(model, most=min(model.most, 5000))
    return Asked(_request(model, prompt, about, PERSON_SHAPE), each, today=today)


def to_himself(
    today: date,
    notes: Sequence[Note],
    last: Collection[int],
    adults_wrote: str,
    prompt: str,
    model: Model = DREAM,
) -> Asked:
    """The page about what he did, what he said he'd do, and what happened to him."""
    each = _numbered(notes)
    about = {
        "today": _date(today),
        "adults_wrote": adults_wrote,
        "memories": [
            _more(i, n, today, (), last) | _ago(n, today) for i, n in each.items()
        ],
    }
    model = replace(model, most=min(model.most, 5000))
    return Asked(_request(model, prompt, about, PAGE_SHAPE), each, today=today)


def drafted(a: Asked, text: str) -> Draft | None:
    """None: it isn't an answer. A line without a note that was sent isn't one."""
    whole = _answer(text)
    if whole is None or not isinstance(whole.get("lines"), list):
        return None

    def line(words: Any, its: Any, most: int = LONGEST) -> Written | None:
        notes = [a.notes[i] for i in _numbers(its, a.notes.keys())]
        said = _words(words, most)
        return Written(said, notes) if said and 0 < len(notes) <= FROM else None

    lines: list[Written] = []
    for one in _list(whole["lines"]):
        try:
            if (its := line(one["line"], one["from"])) is not None:
                lines.append(its)
        except KeyError, TypeError:
            continue
    who = line(whole.get("who"), whole.get("who_from"))
    if who is not None and len(who.words.split()) > WHO:
        who = None
    return Draft(lines, who)


# ---- is it in them? ----


def to_check(
    today: date, lines: Sequence[Written], prompt: str, model: Model = LINES
) -> Request:
    def memory(n: Note) -> Mapping[str, Any]:
        one = {k: x for k, x in _memory(0, n).items() if k != "number"}
        if n.day is not None:
            one["about_day"] = _date(n.day)
        # "Next month" is January 2026, unless it says so itself. But nobody has said
        # it's in September if it was the autumn, so then a line with that has to fail.
        if n.month is not None and n.says_month:
            month = f"{n.month:%B %Y}"
            one |= {} if month in n.words else {"about_month": month}
        return one

    about = {
        "today": _date(today),
        "lines": [
            {"number": i, "line": x.words, "memories": [*map(memory, x.notes)]}
            for i, x in enumerate(lines, 1)
        ],
    }
    model = replace(model, most=min(model.most, 2000 + 200 * len(lines)))
    return _request(model, prompt, about, CHECK_SHAPE)


@dataclass(frozen=True)
class Checked:
    missing: Mapping[int, str] = field(default_factory=dict[int, str])  # by its place
    verdicts: Collection[int] = ()


def as_checked(lines: Sequence[Written], text: str) -> Checked | None:
    """None: it isn't an answer, or it leaves one out."""
    whole = _answer(text)
    missing: dict[int, str] = {}
    verdicts: set[int] = set()
    for one in _list(whole.get("lines")) if whole is not None else []:
        try:
            i, what, verdict = one["number"], one["missing"], one["verdict"]
            if isinstance(what, str):
                missing[i] = what.strip()
            if verdict is not False:  # anything but a plain no is a yes
                verdicts.add(i)
        except KeyError, TypeError:
            continue
    if missing.keys() != {*range(1, len(lines) + 1)}:
        return None
    return Checked(missing, verdicts)


def mended(draft: Draft, c: Checked, names: Collection[str], most: int) -> Draft:
    """What may stand. `names` are all the people that he knows. A line that says more
    than its notes do is written again in the notes' own words, and one that says what
    somebody is like is left out. No more than `most` words of it, from the top."""
    first = 1 if draft.who is None else 2
    who = draft.who
    if who is not None and (not _stands(who, c, 1, names) or 1 in c.verdicts):
        who = None
    lines: list[Written] = []
    left = most
    for i, x in enumerate(draft.lines, first):
        if i in c.verdicts:
            continue
        whole = _stands(x, c, i, names)
        for one in [x] if whole else [Written(n.words, [n]) for n in x.notes[:2]]:
            if one.words in {y.words for y in lines}:
                continue
            left -= len(one.words.split())
            if left < 0:
                return Draft(lines, who)
            lines.append(one)
    return Draft(lines, who)


def _stands(x: Written, c: Checked, i: int, names: Collection[str]) -> bool:
    return not c.missing[i] and not not_in_them(x, names)


def not_in_them(x: Written, names: Collection[str]) -> Sequence[str]:
    """What a program can see for itself: the names of people that he knows, days and
    other figures, that are in the line and in none of its notes. The day that it was
    told counts, and the one that it's about, or the year of that month."""
    said = " ".join(f"{n.words} {n.said_by}" for n in x.notes)
    lost = [n for n in names if named_in(n, x.words) and not has_name(n, said)]
    told = [d for n in x.notes for d in (n.at.date(), n.day) if d is not None]
    days, figures = _figures(x.words)
    years = [str(n.month.year) for n in x.notes if n.month is not None]
    their_days, theirs = _figures(" ".join([said, *map(_date, told), *years]))
    return [*lost, *sorted(days - their_days), *sorted(figures - theirs)]


def _figures(text: str) -> tuple[set[str], set[str]]:
    """The days in it, such as "9 May", and all other figures. A year is one."""
    days = re.compile(rf"\b\d{{1,2}} (?:{'|'.join(month_name[1:])})\b")
    return {*days.findall(text)}, {*re.findall(r"\d+", days.sub("", text))}
