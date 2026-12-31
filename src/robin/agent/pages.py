"""What he's given of the pages that he writes at night: what's going on now, whom he
knows, and what he knows of somebody, once in a conversation, when they join in or are
first spoken of.

    pages = Pages(store, now)
    pages.start()                               # for the beginning of a conversation
    told = pages.told(words, who, there, met)   # for a turn, and whose pages they are
    pages.about(met, number, name)              # what he gets when he asks for one

The program sees to a name, a nickname, and a voice or a face. "My cousin" is for him to
work out from `people`, and then he asks. Nothing on a page is anything that somebody
mayn't hear: store.py leaves such a line out, whenever it's asked. Design:
agent/README.md, "A page for each person".
"""

import json
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from robin.agent.memory import confidence
from robin.agent.store import Note, Somebody, Store, Written, has_name, named_in
from robin.agent.who import name as name_of
from robin.between import Speaker

LIST = 500  # words, of whom he knows
AT_ONCE = 3  # pages, with one turn. Others come when they're next spoken of


@dataclass
class Met:
    """Whose pages he has had in this conversation, and which names he has been told
    that two people have."""

    people: set[int] = field(default_factory=set[int])
    names: set[str] = field(default_factory=set[str])

    def add(self, other: Met) -> None:
        self.people |= other.people
        self.names |= other.names


class Pages:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store, self._now = store, now

    def _today(self) -> date:
        return self._now().date()

    def start(self) -> Mapping[str, Any]:
        """The page of what's going on, his own, and everybody that he knows, in a line
        each."""
        today = self._today()
        page = self._store.page(today)
        begins: dict[str, Any] = {}
        if page is not None and page.lines:
            lines = [_line(x, today) for x in page.lines]
            begins["your_page"] = {"written_for": _date(page.night), "lines": lines}
        for him in self._store.people(today, [self._store.himself]):
            if own := self._page(him, today):
                own = {k: x for k, x in own.items() if k not in ("person", "name")}
                begins["what_you_did"] = own
        people = self._store.people(today)
        given: list[Mapping[str, Any]] = []
        left = LIST
        for p in people:
            left -= len(json.dumps(one := _known(p), ensure_ascii=False).split())
            if left < 0:
                begins["and_others"] = len(people) - len(given)
                break
            given.append(one)
        return {**begins, **({"people": given} if given else {})}

    def told(
        self, words: str, who: Speaker, there: Collection[Speaker], met: Met
    ) -> tuple[Mapping[str, Any], Met]:
        """The pages of those who are there or are spoken of, and that he hasn't had.
        Of a name that two people have he gets neither page, only who they are. `met`
        isn't changed: he mayn't have had this turn at all, in the end."""
        today = self._today()
        people = self._store.people(today)
        new, given = Met(), list[Mapping[str, Any]]()
        which: list[Mapping[str, Any]] = []
        for its in _meant(
            words, name_of(who), [*filter(None, map(name_of, there))], people
        ):
            if len(its) > 1:
                same = " ".join(str(p.number) for p in its)
                if same not in met.names:
                    which.append({"which_one": [_known(p) for p in its]})
                    new.names.add(same)
                continue
            [p] = its
            if p.number in met.people | new.people or len(given) == AT_ONCE:
                continue
            page = self._page(p, today)
            if page is not None:
                given.append(page)
                new.people.add(p.number)
        about = [*given, *which]
        return ({"about_people": about} if about else {}), new

    def about(self, met: Met, number: int, name: str) -> str:
        """What he gets when he asks, by the number or the name in `people`."""
        today = self._today()
        people = self._store.people(today)
        those = [p for p in people if p.number == number] if number else []
        if not those and name:
            those = [p for p in people if _called(p, name)]
        if not those:
            return "You know nobody like that. Try recall."
        if len(those) > 1:
            return json.dumps({"which_one": [*map(_known, those)]}, ensure_ascii=False)
        page = self._page(those[0], today)
        if page is None:
            return "There's no page about them yet. Try recall."
        met.people.add(those[0].number)
        return json.dumps(page, ensure_ascii=False)

    def _page(self, p: Somebody, today: date) -> Mapping[str, Any] | None:
        lines = [_line(x, today) for x in self._store.page_about(today, p.number)]
        right = self._store.put_right_since(today, p.number)
        if not lines and not right:
            return None
        one = {**_known(p), "lines": lines}
        return {**one, "an_adult_put_right": [n.words for n in right]} if right else one


def _date(d: date) -> str:
    return f"{d:%A} {d.day} {d:%B %Y}"


def _line(x: Written, today: date) -> str | Mapping[str, Any]:
    marks = _marks(x.notes, today)
    return {"line": x.words, "in_confidence": marks} if marks else x.words


def _marks(notes: Sequence[Note], today: date) -> Sequence[Mapping[str, Any]]:
    found: list[Mapping[str, Any]] = []
    for n in notes:
        its = confidence(n, today)
        if its is not None and its not in found:
            found.append(its)
    return found


def _known(p: Somebody) -> Mapping[str, Any]:
    one: dict[str, Any] = {"person": p.number, "name": p.name}
    if p.who:
        one["who"] = p.who
    if p.nicknames:
        one["also_called"] = [
            f"{x.name} (only by {x.only_by})" if x.only_by else x.name
            for x in p.nicknames
        ]
    return one


def _called(p: Somebody, name: str, by: str | None = None) -> bool:
    """Is that what somebody would call them? `by`: a word like "Gran" counts only from
    whoever it's theirs. None: from anybody."""
    if name.casefold() == p.name.casefold():
        return True
    return any(
        x.name.casefold() == name.casefold()
        and (by is None or not x.only_by or x.only_by.casefold() == by.casefold())
        for x in p.nicknames
    )


def _meant(
    words: str, speaker: str | None, there: Sequence[str], people: Sequence[Somebody]
) -> Sequence[Sequence[Somebody]]:
    """Whom it may be about, one name at a time: whoever speaks, those who are there,
    and then those who are spoken of. Of each name, everybody who has it."""
    found: list[list[Somebody]] = []

    def add(those: list[Somebody]) -> None:
        if those and those not in found:
            found.append(those)

    for label in (speaker, *there):
        if label is not None:
            add([p for p in people if _called(p, label)])
    by = speaker or ""
    names = [p.name for p in people]
    names += [x.name for p in people for x in p.nicknames]
    for name in dict.fromkeys(names):
        if _spoken_of(name, words, by):
            add([p for p in people if _called(p, name, by)])
    return found


def _spoken_of(name: str, words: str, by: str) -> bool:
    """Is it in what they said? "Tuppence's gran" is in "my gran", if she says it. But
    the name that she has herself is no part of that."""
    if named_in(name, words):
        return True
    rest = name.casefold().replace(f"{by.casefold()}'s ", "") if by else ""
    return bool(rest) and rest != name.casefold() and has_name(rest, words)
