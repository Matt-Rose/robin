"""The invented household's year, and the questions about it. What each field means is
in agent/stand-in/year/README.md.

    talks, problems = load_year(STAND_IN / "year")
    live(store, talks)              # a record with all of it in it
    questions, problems = load_questions(STAND_IN / "year" / QUESTIONS)
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from robin.agent.judge.examples import DAY, PAUSE, USUAL, read_table
from robin.agent.may_have import Matters, Seen
from robin.agent.private import Problem, Table
from robin.agent.store import NewNote, Part, Settled, Store, Sure
from robin.between import Speaker

QUESTIONS, ASIDE = "questions.toml", "questions-aside.toml"
NOW = datetime.combine(DAY, USUAL, DAY.tzinfo)  # when they're asked
HIM = "Robin"
SURE = 0.97  # how sure the program is of whoever speaks
_LINE = re.compile(r"(\w+): (\S.*)")
_NOTE = re.compile(r"(\d+(?:,\d+)*) (\w+)((?:, (?:lasting|guessed))*): (\S.*)")
_MUCH = {"preference": Matters.PREFERENCE, "real": Matters.REAL}


@dataclass(frozen=True)
class Turn:
    who: str
    says: str
    he: str  # what he answered. "": nothing


@dataclass(frozen=True)
class Talk:
    at: datetime
    turns: Sequence[Turn]
    notes: Sequence[NewNote]  # `turns` counts from 1, within this talk


class Kind(StrEnum):
    OTHER_WORDS = "in other words than the note's, and without a name"
    ORDINARY = "as people mostly ask"
    ONLY_SAID = "what was said, and isn't in any note"
    NEVER = "what nobody ever said"
    WHEN = "by person and by date"


@dataclass(frozen=True)
class Question:
    kind: Kind
    who: str
    says: str
    answers: Sequence[str]  # any of these is in what answers it. None: nothing does
    about: str = ""  # with WHEN: whom it's about, or who said it
    since: date | None = None
    until: date | None = None


def load_year(folder: Path) -> tuple[Sequence[Talk], Sequence[Problem]]:
    """The oldest first."""
    found: list[Problem] = []
    talks: list[Talk] = []
    for path in sorted(folder.glob("[0-9]*.toml")):
        if (t := read_table(path, found)) is None:
            continue
        for x in t.parts("talk", needed=True):
            at = when(x)
            turns = turns_of(x)
            notes = [_note(x, line) for line in some(x, "notes")]
            notes += [_confided(y) for y in x.parts("confided", needed=False)]
            if any(i not in range(1, len(turns) + 1) for n in notes for i in n.turns):
                x.wrong("notes", "one is from a line that isn't there")
            if talks and at <= talks[-1].at:
                x.wrong("at", "they come in order")
            x.end()
            talks.append(Talk(at, turns, notes))
        t.end()
    return ([], found) if found else (talks, found)


def when(t: Table) -> datetime:
    x = t.take("at")
    if not isinstance(x, datetime):
        t.wrong("at", "it must be a day and a time, such as 2025-05-05T16:20:00")
        return NOW
    return x.replace(tzinfo=DAY.tzinfo)


def some(t: Table, name: str) -> Sequence[str]:
    return t.texts(name, some=True) if t.has(name) else ()


def turns_of(t: Table) -> list[Turn]:
    turns: list[Turn] = []
    for line in t.text("said").splitlines():
        m = _LINE.fullmatch(line)
        if m is None or (m[1] == HIM and (not turns or turns[-1].he)):
            t.wrong("said", f"\"{line}\" isn't somebody's, or an answer to them")
        elif m[1] == HIM:
            turns[-1] = replace(turns[-1], he=m[2])
        else:
            turns.append(Turn(m[1], m[2], ""))
    return turns


def _note(t: Table, line: str) -> NewNote:
    m = _NOTE.fullmatch(line)
    if m is None:
        t.wrong("notes", f'"{line}" isn\'t in the form of README.md')
        return NewNote(line, [1], "", Sure.GUESSED, "", False)
    how = m[3].split(", ")
    sure = Sure.GUESSED if "guessed" in how else Sure.TOLD
    return NewNote(m[4], [*map(int, m[1].split(","))], m[2], sure, "", "lasting" in how)


def _confided(t: Table) -> NewNote:
    much = t.text("much")
    if much not in _MUCH:
        t.wrong("much", f"it must be one of {', '.join(_MUCH)}")
    n = NewNote(
        t.text("fact"),
        t.whole_numbers("turns", 1, 100),
        t.text("by"),
        Sure.TOLD,
        "",
        False,
        matters=_MUCH.get(much, Matters.REAL),
        whose=t.text("whose"),
        there=some(t, "there"),
        until=_day(t, "until"),
    )
    t.end()
    return n


def _day(t: Table, name: str) -> date | None:
    x = t.take(name) if t.has(name) else None
    if x is not None and (not isinstance(x, date) or isinstance(x, datetime)):
        t.wrong(name, "it must be a day, such as 2025-07-18")
        return None
    return x


def load_questions(path: Path) -> tuple[Sequence[Question], Sequence[Problem]]:
    found: list[Problem] = []
    if (t := read_table(path, found)) is None:
        return [], found
    asked: list[Question] = []
    for kind in Kind:
        for x in t.parts(kind.name.lower(), needed=False):
            who, colon, says = x.text("asks").partition(": ")
            if not colon:
                x.wrong("asks", 'it has to be "Name: what they ask"')
            answers = () if kind is Kind.NEVER else x.texts("is", some=True)
            q = Question(kind, who, says, answers)
            if kind is Kind.WHEN:
                since, until = _day(x, "since"), _day(x, "until")
                q = replace(q, about=x.text("who"), since=since, until=until)
            x.end()
            asked.append(q)
    t.end()
    return ([], found) if found else (asked, found)


def live(store: Store, talks: Sequence[Talk]) -> None:
    """All of it, as if he'd been there: looked at, and with its notes taken."""
    with store.all_or_none(changing=True):
        for t in talks:
            c, numbers = held(store, t)
            its = {i: max(_marks(t.notes, i)) for i in range(1, len(numbers) + 1)}
            store.noted(
                t.at + len(numbers) * PAUSE + timedelta(minutes=20),
                c,
                [replace(n, turns=[numbers[i - 1] for i in n.turns]) for n in t.notes],
                [
                    Settled(numbers[i - 1], t.turns[i - 1].who, Sure.TOLD, much)
                    for i, much in its.items()
                ],
            )


def held(store: Store, t: Talk) -> tuple[int, Sequence[int]]:
    """One of them, with none of its notes. Its number, and those of its turns."""
    c = store.conversation(t.at, False, "the invented year")
    numbers: list[int] = []
    for i, x in enumerate(t.turns):
        at = t.at + i * PAUSE
        turn = store.turn(c, at, x.says, Speaker(x.who, SURE, both=True))
        store.looking(turn)
        store.looked(at, turn, Seen.NO, 0)
        if x.he:
            store.part(c, turn, Part(x.he, "", None))
        store.ended(turn, "answered", 1.0, 0.0)
        numbers.append(turn)
    return c, numbers


def _marks(notes: Sequence[NewNote], turn: int) -> Sequence[Matters]:
    return [Matters.NO, *(n.matters for n in notes if turn in n.turns)]
