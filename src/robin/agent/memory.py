"""What he remembers: the day so far, and notes, each one fact in a sentence.

    memory = Memory(store, now)
    memory.start(conversation, pages.start())  # what it begins with, or None
    memory.use(call, turn, used, mind, alone)  # what Claude gets for using one of TOOLS

    part = parts(conversation, done)[0]  # those of its turns that aren't sorted yet
    request = asked(conversation, part, prompts.notes, already)
    notes, turns = answered([(part, text), ...], conversation)

At the start of each conversation he gets what has been said today, and the notes that
last. He can look for others. What was told in confidence comes with whose it is, who
was there, how much it matters and until when, and he judges whether to repeat it. A
real one he only gets when he looks, because somebody else may be there. What was
flagged for the adults for today or now he gets only for whoever said it, when the
program is sure that they're asking and has noticed nobody else: store.py sees to both.
He can't delete anything either, only ask an adult to. Design: agent/README.md,
"Memory".
"""

import json
import re
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any, cast

from robin.agent.claude import Call, Request, kept
from robin.agent.flags import Subject
from robin.agent.may_have import Matters
from robin.agent.meaning import Meaning, Rows, middle
from robin.agent.models import NOTES
from robin.agent.store import (
    HIMSELF,
    NOT_HIS,
    Conversation,
    Heard,
    His,
    Line,
    Meant,
    NewNote,
    Note,
    Settled,
    Store,
    Sure,
    Turn,
    Wanted,
    named_in,
)
from robin.agent.who import (
    also_there,
    as_told,
    known,
    name,
    was_said,
    were_there,
    which_voice,
)
from robin.between import CHILD, PERSON

DAWN = 4  # o'clock. A new day begins then, and what was said before it isn't in mind
DAY = 60_000  # letters of the day, about 21,500 tokens. Why: agent/README.md, "Memory"
PART = 2000  # letters of what somebody said at once, or he did
WORDS = 2000  # of notes, at the start of a conversation
FOUND = 8  # notes, each time that he looks
SAID = 3  # and places in what was said, each with what's around it
AROUND = 400  # letters of that, of what somebody said, or he did
BEFORE = 100  # of those, before the first word that it was found by
AT_A_TIME = 4  # notes, for the model to say what they mean. About 20 ms
# Confidences that he can have looked up in one conversation. He has them in mind until
# it's over, and the check is sent all of them with every sentence, so there's a limit.
CONFIDED = 16
PARTS = 32  # of those, if he has looked at several parts of a long line
LONGEST = 300  # letters, in a note
# A long conversation is sorted in parts, because one answer has no room for all of it.
MOST = 20  # notes from one part
HIS = 8  # and of what he did himself
NOBODY = CHILD, PERSON, ""  # for whom there's no name
AT_ONCE = 40  # turns, in one part
SENT = 40_000  # letters that are sent with each: the part, and what's around it
WRITING = 180.0  # s for each. At 60 tokens a second, 8,000 take 133. Nobody waits
LIMITS = {
    "recall": 2,
    "about_somebody": 2,
    "remember": 3,
    "ask_to_forget": 1,
}  # in one turn


def _tool(tool: str, about: str, **fields: Mapping[str, Any]) -> Mapping[str, Any]:
    return {
        "name": tool,
        "description": about,
        "input_schema": {
            "type": "object",
            "properties": fields,
            "required": list(fields),
            "additionalProperties": False,
        },
    }


_TEXT = {"type": "string"}
_YES = {"type": "boolean"}
_OUTSIDER = {
    **_YES,
    "description": "Would it help an outsider to get in, or to steal something? An "
    "address, a password, a code, where a key is, how to get in, when the house is "
    "empty. If in doubt, yes",
}
_SURE = {"type": "string", "enum": [str(s) for s in Sure]}
# How much a confidence matters, as Claude is asked and told. Whatever else it says is
# taken for the last of them.
_MUCH = {"no": Matters.NO, "preference": Matters.PREFERENCE, "real": Matters.REAL}
_CONFIDED = {"type": "string", "enum": [*_MUCH]}
_NAMES = {"type": "array", "items": _TEXT}
TOOLS = (
    _tool(
        "recall",
        "Looks in what you remember from earlier conversations. Use it before you "
        "answer, when somebody asks about something that was said before, or what you "
        "know about somebody or something at home, and what you've been sent doesn't "
        "say. In `found` it gives what comes nearest to your question, the nearest "
        "first: who said each thing, when, and who else was there. In `said` are a few "
        "lines of what was said then, word for word, with a … where it's "
        "cut. The nearest may still have nothing to do with it. Up to 2 a turn.",
        question={
            **_TEXT,
            "description": "What you want to know, as a whole question that makes "
            "sense by itself, with names in it, and never I, my or they. For example: "
            "What is Nell's dog called? Empty if you only want what somebody said, or "
            "what was said on some day",
        },
        words={
            **_TEXT,
            "description": "Other words that may have been used for it. For example: "
            "puppy pet name. Empty if there aren't any",
        },
        who={
            **_TEXT,
            "description": "If it has to be from somebody or about them: their name. "
            "Otherwise empty",
        },
        since={
            **_TEXT,
            "description": "If it was said at a certain time: the first day that it "
            "may have been, such as 2026-05-01. Otherwise empty",
        },
        until={**_TEXT, "description": "And the last day. Otherwise empty"},
    ),
    _tool(
        "about_somebody",
        "Gives you your page about one of the `people` that you know, if you haven't "
        "been given it yet. Use it before you answer, when somebody speaks of one "
        'without a name that the program knew, such as "my cousin", and `people` '
        "tells you who that is. Up to 2 a turn.",
        person={
            "type": "integer",
            "description": "Their number in `people`, or 0 if you only have a name",
        },
        name={**_TEXT, "description": "Their name, if you have no number"},
    ),
    _tool(
        "remember",
        "Writes down one fact, for later conversations. Use it when somebody asks you "
        "to remember something. What people tell you is written down afterwards "
        "anyway, so it isn't needed for the rest. Nothing that would help an outsider "
        "is ever kept, whoever asks: an address, a password, a code, where a key is, "
        "how to get in, or when the house is empty. Up to 3 a turn.",
        fact={
            **_TEXT,
            "description": "One plain sentence that will make sense by itself in a "
            "year, with names and dates in it",
        },
        said_by={**_TEXT, "description": "Their name, or what you know of them"},
        sure={
            **_SURE,
            "description": "told: they said themselves who they are. Otherwise guessed",
        },
        in_confidence={
            **_CONFIDED,
            "description": "real: a secret, a surprise, a worry, or whatever could "
            "hurt or embarrass somebody if it got out. preference: they'd rather that "
            "you didn't spread it, and it wouldn't matter much. no: anybody may hear "
            "it. If in doubt, real",
        },
        whose={
            **_TEXT,
            "description": "If it's in confidence: whose it is, and who may know or "
            "mustn't. Otherwise empty",
        },
        told_in_front_of={
            **_NAMES,
            "description": "The names of any others whom somebody said were there when "
            "it was told. Not a guess, and not somebody who came later. Mostly empty",
        },
        until={
            **_TEXT,
            "description": "If the confidence ends by itself, as a surprise does: its "
            "last day, such as 2026-05-09. Otherwise empty",
        },
        helps_an_outsider=_OUTSIDER,
    ),
    _tool(
        "ask_to_forget",
        "Asks the adults to delete something that was said to you, or that you "
        "remember. Use it when somebody wants something forgotten. You can't delete "
        "anything yourself: an adult will see it, and decide. Once a turn.",
        what={**_TEXT, "description": "What they want forgotten, in a sentence"},
    ),
)


class Kind(StrEnum):
    NOTE = "note"
    LINE = "line"  # of what was said


class Outsider(ValueError):
    """It would help somebody to get in, or may do, so it isn't kept."""


@dataclass
class Looked:
    """What he has looked up in this conversation, and so has in mind until its end."""

    # Each note or line that is in confidence, or was, with its marks: for the check.
    # Of a long line there may be several parts, because what he asked decides which he
    # gets. He could repeat any of them, so the check has to have them all.
    found: list[Mapping[str, Any]] = field(default_factory=list[Any])
    # Which those are, by number. This is what CONFIDED counts.
    which: set[tuple[Kind, int]] = field(default_factory=set[Any])
    # Is any of it something that the adults were told to look at? Then it's only for
    # whoever told him, and the mind takes it back when somebody else may be there.
    only_for: str | None = None


class Memory:
    def __init__(
        self,
        store: Store,
        now: Callable[[], datetime],
        meaning: Meaning | None = None,  # None: he goes by the words alone
        broke: Callable[[Exception], object] | None = None,  # when that breaks
    ) -> None:
        self._store, self._now, self._meaning = store, now, meaning
        self._broke = broke
        # The voices that he hasn't learnt are numbered from 1 again whenever he starts.
        self._since = now()

    def learn(self) -> bool:
        """Has the model say what a few more of the notes mean, for when he looks. Were
        there any?"""
        model = self._meaning
        if model is None:
            return False
        some = self._store.without_meaning(model.name, AT_A_TIME)
        rows = self._means([way for ways in some.values() for way in ways])
        if rows is None:
            return False
        means: dict[int, Rows] = {}
        for number, ways in some.items():
            means[number], rows = middle(rows[: len(ways)]), rows[len(ways) :]
        self._store.give_meanings(model.name, some, means)
        return bool(some)

    def near(self, words: str, most: int) -> Sequence[int]:
        """Numbers of the notes that are nearest to that, for whoever sorts a new one.
        Not what's kept from him."""
        meant, model = None, self._meaning
        if model is not None and (rows := self._means([words])) is not None:
            meant = Meant(model.name, rows[0])
        found = self._store.recall(Wanted(words, words), most, None, meant)
        return [n.number for n in found]

    def _means(self, texts: Sequence[str]) -> Rows | None:
        """None: there's no model. If it breaks, he goes by the words from then on,
        until he's started again. It's only one of the two ways that he finds things.
        But somebody has to hear of it, or it's no answer."""
        if self._meaning is None:
            return None
        try:
            return self._meaning.of(texts)
        except Exception as e:
            if self._broke is None:
                raise
            self._meaning = None
            self._broke(e)
            return None

    def start(
        self, conversation: int | None, pages: Mapping[str, Any] | None = None
    ) -> Mapping[str, Any] | None:
        """The message that this conversation begins with: his pages, what lasts that's
        newer than those, and the day so far. None: there's nothing yet. It's the same
        for as long as those are, so that Claude can have read it beforehand."""
        now = self._now()
        lasts = self._lasting(now.date())
        begins = {**(pages or {}), **lasts, **self._today(now, conversation)}
        return kept(json.dumps(begins, ensure_ascii=False)) if begins else None

    def _lasting(self, today: date) -> Mapping[str, Any]:
        given: list[Mapping[str, Any]] = []
        left = WORDS
        with closing(self._store.lasting(today)) as notes:
            for n in _different(notes):
                one = _given(n, today)
                left -= len(json.dumps(one, ensure_ascii=False).split())
                if left < 0:
                    break
                given.append(one)
        return {"you_remember": given} if given else {}

    def _today(self, now: datetime, conversation: int | None) -> Mapping[str, Any]:
        """All the other conversations since the night. If that's too much, the oldest
        turns are left out, and there are the notes of them."""
        day: list[Mapping[str, Any]] = []
        left, all_of_it = DAY, True
        for talk in reversed(self._store.day(morning(now), conversation)):
            at = f"{talk.began.astimezone(now.tzinfo):%H:%M}"
            if talk.turns is None:
                day.insert(0, {"at": at, "not_sorted_yet": True})
                continue
            said: list[Mapping[str, Any]] = []
            for t in reversed(talk.turns):
                one = _line(t, voices=talk.began >= self._since)
                left -= len(json.dumps(one, ensure_ascii=False))
                if left < 0:
                    all_of_it = False
                    break
                said.insert(0, one)
            if said:
                day.insert(0, {"at": at, "said": said})
        if not day:
            return {}
        more = {} if all_of_it else {"before_that": "there was more, too long for here"}
        return {**more, "earlier_today": day}

    def use(
        self,
        call: Call,
        turn: int,
        used: Counter[str],
        looked: Looked,
        alone: str | None = None,
        about: Callable[[int, str], str] = lambda number, name: "",
    ) -> Mapping[str, Any]:
        """What Claude gets back. `used` counts what has been used in this turn, and
        `looked` gets what he finds. `alone`: who's asking, if the program is sure of it
        and nobody else is there. `about` has the page of whoever has that number, or
        that name."""
        used[call.name] += 1
        limit = LIMITS.get(call.name)
        if limit is None:
            said, wrong = "There's no tool with that name.", True
        elif used[call.name] > limit:
            said, wrong = f"No more than {limit} in one turn. Answer without it.", True
        else:
            try:
                said, wrong = self._use(call, turn, looked, alone, about), False
            except KeyError, TypeError, ValueError:
                said, wrong = (
                    "That wasn't in the right form, so nothing was done.",
                    True,
                )
        back = {"type": "tool_result", "tool_use_id": call.id, "content": said}
        return {**back, "is_error": True} if wrong else back

    def _use(
        self,
        call: Call,
        turn: int,
        looked: Looked,
        alone: str | None,
        about: Callable[[int, str], str],
    ) -> str:
        if call.name == "about_somebody":
            number, name = call.given["person"], call.given["name"]
            if type(number) is not int or not isinstance(name, str):
                raise ValueError("neither")
            return about(number, name.strip())
        if call.name == "recall":
            return self._recall(asked_for(call.given), turn, looked, alone)
        if call.name == "remember":
            c = self._store.whole(turn)
            try:
                n = _new(call.given, [turn], True, c, asked=True)
            except Outsider:
                return (
                    "It wasn't written down, because it might help an outsider. Say "
                    "that you don't keep things like that."
                )
            self._store.note(n)
            lost = is_nobodys(n) and _nobodys([turn], c)
            return "It's written down." + NOT_SURE_WHOSE * lost
        self._store.ask_to_forget(self._now(), turn, _text(call.given["what"]))
        return (
            "The adults will see it, and one of them will decide. Nothing is gone yet."
        )

    def _recall(self, w: Wanted, turn: int, looked: Looked, alone: str | None) -> str:
        meant, asks, model = None, w.question or w.words, self._meaning
        if model is not None and asks and (rows := self._means([asks])) is not None:
            meant = Meant(model.name, rows[0])
        found = self._store.recall(w, 3 * FOUND, alone, meant)
        today = self._now().date()
        given: list[Mapping[str, Any]] = []
        talks: list[Mapping[str, Any]] = []
        room = True
        ours = [n for n in found if n.held or not _for_nobody(n, today)]
        for n in once_each(ours)[:FOUND]:
            one = _given(n, today)
            confided = n.held or n.matters is not Matters.NO
            if confided and not _in_mind(looked, Kind.NOTE, n.number, one):
                room = False
                continue
            if n.held:
                # What's said of it now is only for them too, so that's written down
                # before he has it.
                self._store.only_for_them(turn)
                looked.only_for = alone
            given.append(one)
        for p in self._store.said(w, SAID):
            lines: list[Mapping[str, Any]] = []
            for x in p.lines:
                one = _then(x, today)
                if one is None:
                    continue
                confided = x.heard.matters is not Matters.NO
                if confided and not _in_mind(looked, Kind.LINE, x.turn, one):
                    room = False
                    continue
                lines.append(one)
            if lines:
                talks.append({"when": _day(p.at), "lines": lines})
        back: dict[str, Any] = {"found": given, **({"said": talks} if talks else {})}
        if not room:
            back["and_more"] = FULL
        return json.dumps(back, ensure_ascii=False)


def asked_for(given: Mapping[str, Any]) -> Wanted:
    """What he asks for, as far as it's in the right form: there has to be something."""

    def text(name: str) -> str:
        x = given.get(name) or ""
        return _text(x) if x else ""

    def day(name: str) -> date | None:
        x = text(name)
        return date.fromisoformat(x) if x else None

    given = dict(given)  # or it's no object at all
    w = Wanted(text("question"), text("words"), text("who"), day("since"), day("until"))
    if w == Wanted():
        raise ValueError("nothing")
    return w


def _in_mind(looked: Looked, kind: Kind, number: int, one: Mapping[str, Any]) -> bool:
    """He has this confidence in mind from now on, or what was one. False: he has too
    many already, or too many parts of them."""
    marked = {"in_confidence": "over", **one}
    if marked in looked.found:  # the newest last, as he has them
        looked.found.remove(marked)
    elif len(looked.found) == PARTS:
        return False
    elif (kind, number) not in looked.which and len(looked.which) == CONFIDED:
        return False
    looked.found.append(marked)
    looked.which.add((kind, number))
    return True


# What he was asked to remember was told in confidence, and maybe not by whom it sounded
# like, so nobody will hear of it again.
NOT_SURE_WHOSE = (
    " But you can't be sure enough who told you, so you won't be able to talk about it"
    " with them another time. Say that they can tell you again then."
)

# There are confidences that he isn't given, because he has CONFIDED of them already.
FULL = "You've looked up as much as you can have in mind in one conversation"


def morning(now: datetime) -> datetime:
    """When this day of his began."""
    dawn = now.replace(hour=DAWN, minute=0, second=0, microsecond=0)
    return dawn if now >= dawn else dawn - timedelta(days=1)


def _line(t: Heard, voices: bool) -> Mapping[str, Any]:
    """One turn of earlier today, as he gets it. `voices`: do its numbers still hold?"""
    one: dict[str, Any] = {"who": t.who, "they_said": t.they[:PART]}
    if voices:
        one |= which_voice(t.voice)
    if t.sure is Sure.GUESSED:
        one["sure"] = str(t.sure)
    if t.matters is not Matters.NO:
        one["in_confidence"] = t.matters.name.lower()
    return {**one, "you_said": " ".join(t.he)[:PART]} if t.he else one


def around(text: str, by: Mapping[str, float]) -> str:
    """As much of it as he gets: where most of what it was found by is, or else the
    beginning. A "…" is where something was left out."""
    if len(text) <= AROUND:
        return text
    word = r"[^\W_]"
    every = "|".join(map(re.escape, sorted(by, key=len, reverse=True)))
    each = re.finditer(f"(?<!{word})(?:{every})(?!{word})", text) if by else ()
    at = [(m.start(), m.end(), m[0]) for m in each]
    best, start, last = 0.0, 0, 0
    there: Counter[str] = Counter()
    for i, (begins, _, x) in enumerate(at):  # each could be the first that he gets
        while last < len(at) and at[last][1] <= max(begins - BEFORE, 0) + AROUND:
            there[at[last][2]] += 1
            last += 1
        if last <= i:  # it's too long by itself
            last = i + 1
            continue
        worth = sum(by[y] for y, many in there.items() if many)
        if worth > best:
            best, start = worth, max(begins - BEFORE, 0)
        there[x] -= 1
    start = min(start, len(text) - AROUND)
    end = start + AROUND
    if start and (space := text.find(" ", start, start + BEFORE)) >= 0:
        start = space + 1
    return "…" * (start > 0) + text[start:end] + "…" * (end < len(text))


def _then(x: Line, today: date) -> Mapping[str, Any] | None:
    """One turn of some other day, as he gets it. None: nobody may hear of it again, or
    more than one real confidence is in it, so nobody can say who may. Their notes can.
    """
    t, by = x.heard, x.by
    one: dict[str, Any] = {"who": t.who, "they_said": around(t.they, by)}
    if t.sure is Sure.GUESSED:
        one["sure"] = str(t.sure)
    if t.he:
        one["you_said"] = around(" ".join(t.he), by)
    if t.matters is Matters.NO:
        return one
    marks = [confidence(n, today) for n in x.confided if n.matters is t.matters]
    if any(m != marks[0] for m in marks) or any(
        _for_nobody(n, today) for n in x.confided
    ):
        return None
    mark = marks[0] if marks else {"how_much": t.matters.name.lower(), "whose": t.who}
    return {**one, "in_confidence": mark} if mark else one


def _day(at: datetime) -> str:
    return f"{at.day} {at:%B %Y}"


def _given(n: Note, today: date) -> Mapping[str, Any]:
    """A note, as he gets it. Who else may have been there isn't good enough for a
    confidence: it only says who was for certain."""
    one: dict[str, Any] = {
        "fact": n.words,
        "said_by": "you" if n.said_by == HIMSELF else n.said_by,
        "sure": str(n.sure),
        "when": _day(n.at),
    }
    if n.held:  # whatever anybody made of it, and whoever else heard it
        whose = f"{n.held_for}'s. Nobody else may know."
        return {**one, "in_confidence": {"how_much": "real", "whose": whose}}
    mark = confidence(n, today)
    if mark is None:
        return {**one, "also_there": n.others} if n.others else one
    return {**one, "in_confidence": mark}


def confidence(n: Note, today: date) -> Mapping[str, Any] | None:
    """Whose confidence it is, and who may know. None: it's over, or never was one."""
    much = n.confided(today)
    if much is Matters.NO:
        return None
    about: dict[str, Any] = {"how_much": much.name.lower(), "whose": n.whose}
    if n.there:
        about["told_in_front_of"] = [*n.there]
    if n.until is not None:
        about["until"] = f"{n.until.day} {n.until:%B %Y}"
    return about


def is_nobodys(n: NewNote | Note) -> bool:
    """A real confidence, and nobody knows whose."""
    return n.matters is Matters.REAL and n.whose == PERSON


def _for_nobody(n: Note, today: date) -> bool:
    """And it isn't over, nor did anybody surely hear it told. Then nobody may hear of
    it again, so he isn't given it at all when he looks something up: he'd only know
    that there is one."""
    over = n.confided(today) is Matters.NO
    return is_nobodys(n) and not over and not n.there


def _different(notes: Iterable[Note]) -> Iterator[Note]:
    """Without any that says the same as one before it. People say things again, and
    each time is a note of its own, so that deleting one conversation leaves nothing of
    it in the notes of another. The newest of those has to come first."""
    given: set[object] = set()
    for n in notes:
        if (same := _same(n)) not in given:
            given.add(same)
            yield n


def once_each(found: Iterable[Note]) -> Sequence[Note]:
    """The same for what he looks up, where the nearest comes first: the newest of those
    that say the same, in the place of the nearest of them. One that's only for whoever
    said it never takes another's place, nor another its."""
    kept: dict[object, Note] = {}
    for n in found:
        same = n.held, n.held_for, _same(n)
        was = kept.get(same)
        if was is None or (n.at, n.number) > (was.at, was.number):
            kept[same] = n  # it stays where the first was
    return [*kept.values()]


def _same(n: Note) -> object:
    """Two notes are the same only if these are: every word, in order, and everything
    else that he's given but the day. Only the marks after a word don't count. To give
    two that are nearly alike does no harm. To lose one does, and they may differ in no
    more than a name, a number or a "not"."""
    words = tuple(w.rstrip(".,;:!?") for w in n.words.split())
    confided = n.matters, n.whose, n.there, n.until
    return words, n.said_by, n.sure, n.others, confided


# ---- taking notes, when a conversation is over ----


def _each(**fields: Mapping[str, Any]) -> Mapping[str, Any]:
    one = {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
    return {"type": "array", "items": one}


# Who said each thing comes first, and then what there is to remember of it.
SHAPE: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "turns": _each(
            number={"type": "integer"},
            who=_TEXT,
            sure=_SURE,
            in_confidence=_CONFIDED,
            helps_an_outsider=_OUTSIDER,
        ),
        "notes": _each(
            fact=_TEXT,
            turns={"type": "array", "items": {"type": "integer"}},
            said_by=_TEXT,
            sure=_SURE,
            others_there=_TEXT,
            in_confidence=_CONFIDED,
            whose=_TEXT,
            told_in_front_of=_NAMES,
            until=_TEXT,
            helps_an_outsider=_OUTSIDER,
            lasting=_YES,
        ),
        "its_own": _each(
            fact=_TEXT,
            what={"type": "string", "enum": [str(His.DID), str(His.PROMISED)]},
            turns={"type": "array", "items": {"type": "integer"}},
            its_words=_TEXT,
            others_there=_TEXT,
            in_confidence=_CONFIDED,
            helps_an_outsider=_OUTSIDER,
            lasting=_YES,
        ),
    },
    "required": ["turns", "notes", "its_own"],
    "additionalProperties": False,
}


def _turns(c: Conversation) -> Mapping[int, Turn]:
    """What there may be something to remember in, by the number that each is sent
    under. Not what Claude wouldn't answer: it'd decline this too. Nor what he let
    pass: a television, or somebody's own business."""
    return {
        i: t
        for i, t in enumerate(c.turns, 1)
        if re.search(r"\w", t.heard)
        and t.ended != NOT_HIS
        and all(f.subject is not Subject.DECLINED for f in t.flags)
    }


def _said(t: Turn) -> list[str]:
    return [p.words for p in t.parts if p.stopped is None and p.words]


def _size(t: Turn) -> int:
    return len(t.heard) + sum(map(len, _said(t)))


def parts(c: Conversation, done: Collection[int] = ()) -> Sequence[Sequence[int]]:
    """The numbers of its turns, but for those that are done, as many at a time as can
    be sorted at once. Nearly always that's all of them. Half of what's sent is room for
    what's around a part."""
    found: list[list[int]] = []
    left = 0
    for i, t in _turns(c).items():
        if i in done:
            continue
        left -= _size(t)
        if not found or left < 0 or len(found[-1]) == AT_ONCE:
            found.append([])
            left = SENT // 2 - _size(t)
        found[-1].append(i)
    return found


def asked(
    c: Conversation, part: Sequence[int], prompt: str, already: Sequence[str]
) -> Request:
    """What's asked about one part. The rest goes with it, the nearest first, as far as
    there's room: a name or a "don't tell" may be some way off."""
    turns: dict[int, Mapping[str, Any]] = {}
    all_of_it, left = _turns(c), SENT
    first, last = part[0], part[-1]
    for i in sorted(all_of_it, key=lambda i: max(first - i, i - last, 0)):
        t = all_of_it[i]
        who = {**as_told(t.who), **which_voice(t.voice), **also_there(t.there)}
        words = {"they_said": t.heard[:left], "it_said": _said(t)}
        turns[i] = {"number": i, **who, **words}
        left -= _size(t)
        if left <= 0:
            break
    only = {
        "only_these": f"This time give a line only to turns {first} to {last}, and "
        "write only the notes whose last turn is one of those. The other turns are "
        "there so that you understand these, and are sorted by themselves."
    }
    about = {
        "when": f"{c.began:%A} {c.began.day} {c.began:%B %Y}",
        "turns": [turns[i] for i in sorted(turns)],
        "already_kept": [*already],
        **(only if len(part) < len(all_of_it) else {}),
    }
    message = {"role": "user", "content": json.dumps(about, ensure_ascii=False)}
    return Request(NOTES, prompt, (message,), SHAPE, patience=WRITING)


def answered(
    answers: Sequence[tuple[Sequence[int], str]],
    c: Conversation,
    private: int = 0,  # he was asked there to remember a secret, up to this turn
) -> tuple[Sequence[NewNote], Sequence[Settled]] | None:
    """The notes that are in the answers, each after the part that it's about, and what
    they make of each turn. None: one of them isn't an answer. A note that's no use by
    itself is left out, and the others count. A turn that's left out stays unsorted, so
    he won't have it in mind today."""
    numbers = {i: t.number for i, t in _turns(c).items()}
    notes: list[NewNote] = []
    his: list[NewNote] = []
    marked: dict[int, Matters] = {}  # by a note of theirs, also one that's no use
    helps: set[int] = set()  # what's told there would help an outsider
    lines: list[tuple[int, Any]] = []
    for part, text in answers:
        try:
            whole: Any = json.loads(text)
            found, each = whole["notes"], whole["turns"]
            own = whole.get("its_own", [])  # a part from before there were any
            if not all(isinstance(x, list) for x in (found, each, own)):
                return None
        except KeyError, TypeError, ValueError:
            return None
        for one in cast(list[Any], found):
            try:
                much = _much(one["in_confidence"])
                for turn in [numbers[i] for i in one["turns"] if i in numbers]:
                    marked[turn] = max(much, marked.get(turn, much))
            except KeyError, TypeError:
                continue
        for one in cast(list[Any], found)[:MOST]:
            try:
                turns = [numbers[i] for i in one["turns"]]
                if turns and max(one["turns"]) in part:
                    notes.append(_new(one, turns, bool(one["lasting"]), c))
            except Outsider:
                helps |= {numbers[i] for i in one["turns"]}
            except KeyError, TypeError, ValueError:
                continue
        for one in cast(list[Any], own)[:HIS]:
            try:
                turns = [numbers[i] for i in one["turns"]]
                if turns and max(one["turns"]) in part:
                    his.append(_his(one, turns, c))
            except Outsider:
                helps |= {numbers[i] for i in one["turns"]}
            except KeyError, TypeError, ValueError:
                continue
        for one in cast(list[Any], each):
            try:
                if one["number"] in part:
                    lines.append((numbers[one["number"]], one))
            except KeyError, TypeError:
                continue
    settled: dict[int, Settled] = {}
    for turn, one in lines:
        try:
            out = turn in helps or one.get("helps_an_outsider") is not False
            much = Matters.REAL if out else _much(one["in_confidence"])
            if turn in settled:  # it has said two things of it
                much = max(much, settled[turn].matters)
                out = out or settled[turn].helps
            who, sure = _text(one["who"] or PERSON), Sure(one["sure"])
            settled[turn] = Settled(turn, who, sure, much, out)
        except KeyError, TypeError, ValueError:
            continue
    for turn, x in settled.items():
        # Nor does the line itself say whose it was, if it only sounded like them.
        much = max(x.matters, marked.get(turn, x.matters))
        if much is Matters.REAL and _nobodys([turn], c):
            settled[turn] = replace(x, who=PERSON, sure=Sure.GUESSED)
    free = [n for n in his if min(n.turns) > private]
    ours = [x for n in free if (x := _if_no_secret(n, notes, settled, marked))]
    return [*notes, *ours], [*settled.values()]


def _his(one: Any, turns: Sequence[int], c: Conversation) -> NewNote:
    """What he did or said he'd do. He has to have said something of it himself, word
    for word, and somebody has to have heard it: what they say that he did or promised
    is only what they said. It's at least three words, or a whole sentence of two:
    "yes" is in nearly everything."""
    words = _text(one["its_words"])
    quote, many = _plain(words), len(re.findall(r"\w+(?:['\u2019]\w+)*", words))
    said = [_said(t) for t in c.turns if t.number in turns]
    whole = [_plain(x) for each in said for x in each]
    if many < 2 or (many < 3 and quote not in whole):
        raise ValueError("that shows nothing")
    if not any(quote in _plain(" ".join(each)) for each in said):
        raise ValueError("he didn't say that")
    if (what := His(one["what"])) not in (His.DID, His.PROMISED):
        raise ValueError("nobody can say that but the program")
    much = _much(one["in_confidence"])
    one = {**one, "said_by": HIMSELF, "sure": Sure.TOLD, "in_confidence": "no"}
    n = _new(one, turns, bool(one["lasting"]), c)
    return replace(n, his=what, matters=much)


def _plain(words: str) -> str:
    """Only its words, whatever is around them."""
    return f" {' '.join(re.findall(r'\w+', words.casefold()))} "


def _if_no_secret(
    n: NewNote,
    notes: Sequence[NewNote],
    settled: Mapping[int, Settled],
    marked: Mapping[int, Matters],
) -> NewNote | None:
    """What he did while somebody told him a secret isn't kept: the note would show that
    there is one, and whose. The secret itself is in a note of theirs, or nowhere. A
    turn that nobody has judged may have been one."""
    if not {*n.turns} <= settled.keys():
        return None
    its = [settled[t] for t in {*n.turns}]
    near = [x for x in notes if {*x.turns} & {*n.turns}]
    much = max(n.matters, *(max(x.matters, marked.get(x.turn, x.matters)) for x in its))
    if much is Matters.REAL:
        return None
    # Whoever did it with him is on it, so that it goes if all that's about them does.
    who = [x.who for x in sorted(its, key=lambda x: x.turn) if x.who not in NOBODY]
    new = [x for x in dict.fromkeys(who) if not named_in(x, n.others)]
    n = replace(n, others=", ".join(filter(None, [n.others, *new])), matters=much)
    if much is Matters.NO:
        return n
    whose = [x.whose for x in near if x.matters] + [x.who for x in its if x.matters]
    return replace(n, whose=", ".join(dict.fromkeys(whose or who)) or PERSON)


def _new(
    one: Any,
    turns: Sequence[int],
    lasting: bool,
    c: Conversation,
    asked: bool = False,
) -> NewNote:
    if one["helps_an_outsider"] is not False:  # anything but a plain no is a yes
        raise Outsider
    others = one.get("others_there", "")
    n = NewNote(
        words=_text(one["fact"]),
        turns=turns,
        said_by=_text(one["said_by"] or "somebody"),
        sure=Sure(one["sure"]),
        others=_text(others) if others else "",
        lasting=lasting,
        asked=asked,
    )
    much = _much(one["in_confidence"])
    if much is Matters.NO:
        return n
    its = [t for t in c.turns if t.number in turns]
    n = replace(
        n,
        matters=much,
        whose=_text(one["whose"] or n.said_by),
        there=_there(one["told_in_front_of"], n, c),
        until=_until(one["until"], max(t.at for t in its).date()),
    )
    told = _told_by(n, c)
    if much is Matters.REAL and _nobodys(told, c):
        spoke = [name(t.who) or "" for t in c.turns if t.number in told]
        seemed = [n.said_by, n.whose, *spoke]
        seemed = ", ".join(dict.fromkeys(x for x in seemed if x not in NOBODY))
        n = replace(n, whose=PERSON, said_by=PERSON, sure=Sure.GUESSED, seemed=seemed)
    return n


def _told_by(n: NewNote, c: Conversation) -> Sequence[int]:
    """The turns that it may have been told in. "Remember that" may be about anything
    said before it, and nobody can say what."""
    last = max(n.turns)
    return [
        t.number
        for t in c.turns
        if t.number in n.turns or (n.asked and t.number < last)
    ]


def _much(x: object) -> Matters:
    """Only a plain answer makes it less than a real confidence."""
    return _MUCH.get(x, Matters.REAL) if isinstance(x, str) else Matters.REAL


def _nobodys(turns: Collection[int], c: Conversation) -> bool:
    """Was a real confidence told there by somebody whom he knew only by voice, or only
    by sight, or not at all? Then nobody may hear it again: a child who was taken for a
    parent would have told them. He has to have known whoever it was two ways as they
    told it, whoever else he was sure of.

    If he had no name for anybody, whoever takes the notes has gone by what was said,
    and that counts as it always did. But not for a voice with a number: that's
    somebody he hasn't learnt, and a child may have got the number of a parent."""
    its = [t for t in c.turns if t.number in turns]
    if any(name(x) for t in c.turns for x in (t.who, *t.there)):
        return not all(known([t.who]) for t in its)
    return any(t.voice is not None for t in its)


def _there(claimed: Any, n: NewNote, c: Conversation) -> Sequence[str]:
    """Who else heard it told, and so may hear of it again. Somebody whom the interface
    had there for every word of it counts. Whoever takes the notes may add somebody, if
    they spoke by then, or in answer to it, and he knew them two ways as they did, or if
    their name was said. So a guess never counts, nor somebody who only came later.

    For a note that he was asked to write, only those count who were there for every
    turn up to it, whatever anybody says or claims."""
    first, last = min(n.turns), max(n.turns)
    told = [t for t in c.turns if t.number in _told_by(n, c)]
    sure = known(x for t in c.turns for x in (t.who, *t.there))
    seen = {name(x) or "" for t in told for x in t.there}  # so not who only told it
    names = seen.intersection(*(were_there(t.who, t.there, sure) for t in told))
    if n.asked:
        return sorted(names - {n.said_by})
    answer = min((t.number for t in c.turns if t.number > last), default=last)
    then = [t.who for t in c.turns if first <= t.number <= answer]
    may = {x.casefold() for x in known(then)}
    # That voice 2 has said who she is doesn't say who else spoke as voice 2.
    words = [t.heard for t in c.turns if t.number <= answer and t.voice is None]
    if isinstance(claimed, list):
        for x in cast(list[Any], claimed):
            if isinstance(x, str) and x.strip():
                one = " ".join(x.split())
                if one.casefold() in may or was_said(one, words):
                    names.add(one)
    return sorted(names - {n.said_by})


def _until(x: object, said: date) -> date | None:
    """The last day of a confidence. Anything that isn't plainly one, from the day that
    it was told on, and it doesn't end."""
    try:
        day = date.fromisoformat(x) if isinstance(x, str) else None
    except ValueError:
        return None
    return day if day is not None and day >= said else None


def _text(x: object) -> str:
    """On one line, and not too long."""
    if not isinstance(x, str) or not x.strip():
        raise ValueError("no words")
    words = " ".join(x.split())
    if len(words) > LONGEST:
        raise ValueError("too long")
    return words
