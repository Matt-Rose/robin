"""What he remembers: the day so far, and notes, each one fact in a sentence.

    memory = Memory(store, now)
    memory.start(conversation)      # what a conversation begins with, or None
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
from typing import Any, cast

from robin.agent.claude import Call, Request, kept
from robin.agent.flags import Subject
from robin.agent.models import NOTES
from robin.agent.store import (
    Conversation,
    Heard,
    Matters,
    NewNote,
    Note,
    Settled,
    Store,
    Sure,
    Turn,
)
from robin.agent.who import also_there, as_told, was_said, were_there
from robin.between import PERSON

DAWN = 4  # o'clock. A new day begins then, and what was said before it isn't in mind
DAY = 15_000  # letters of the day. With 60,000 his answers begin 1 s later, not 0.2
PART = 2000  # letters of what somebody said at once, or he did
WORDS = 2000  # of notes, at the start of a conversation
FOUND = 8  # notes, each time that he looks
# Confidences that he can have looked up in one conversation. He has them in mind until
# it's over, and the check is sent all of them with every sentence, so there's a limit.
CONFIDED = 16
LONGEST = 300  # letters, in a note
# A long conversation is sorted in parts, because one answer has no room for all of it.
MOST = 20  # notes from one part
AT_ONCE = 40  # turns, in one part
SENT = 40_000  # letters that are sent with each: the part, and what's around it
WRITING = 180.0  # s for each. At 60 tokens a second, 8,000 take 133. Nobody waits
LIMITS = {"recall": 2, "remember": 3, "ask_to_forget": 1}  # in one turn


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
        "Looks in your notes from earlier conversations. Use it before you answer, "
        "when somebody asks about something that was said before, or what you know "
        "about somebody or something at home, and what you've been sent doesn't say. "
        "It finds notes with any of the words that you give it, the best first, and "
        "says who said each, when, and who else was there. Up to 2 a turn.",
        words={
            **_TEXT,
            "description": "Several words that may be in the note: names, and other "
            "words for the same thing. Whoever is asking by name too, if it's about "
            "them. For example: Nell dog puppy pet name called",
        },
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


class Outsider(ValueError):
    """It would help somebody to get in, or may do, so it isn't kept."""


@dataclass
class Looked:
    """What he has looked up in this conversation, and so has in mind until its end."""

    # Each note that is in confidence, or was, with its marks: for the check.
    found: list[Mapping[str, Any]] = field(default_factory=list[Any])
    # Is any of it something that the adults were told to look at? Then it's only for
    # whoever told him, and the mind takes it back when somebody else may be there.
    only_for: str | None = None


class Memory:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store, self._now = store, now

    def start(self, conversation: int | None) -> Mapping[str, Any] | None:
        """The message that this conversation begins with: the newest of what lasts, and
        the day so far. None: there's nothing yet. It's the same for as long as those
        are, so that Claude can have read it beforehand."""
        now = self._now()
        begins = {**self._lasting(now.date()), **self._today(now, conversation)}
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
                one = _line(t)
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
    ) -> Mapping[str, Any]:
        """What Claude gets back. `used` counts what has been used in this turn, and
        `looked` gets what he finds. `alone`: who's asking, if the program is sure of it
        and nobody else is there."""
        used[call.name] += 1
        limit = LIMITS.get(call.name)
        if limit is None:
            said, wrong = "There's no tool with that name.", True
        elif used[call.name] > limit:
            said, wrong = f"No more than {limit} in one turn. Answer without it.", True
        else:
            try:
                said, wrong = self._use(call, turn, looked, alone), False
            except KeyError, TypeError, ValueError:
                said, wrong = (
                    "That wasn't in the right form, so nothing was done.",
                    True,
                )
        back = {"type": "tool_result", "tool_use_id": call.id, "content": said}
        return {**back, "is_error": True} if wrong else back

    def _use(self, call: Call, turn: int, looked: Looked, alone: str | None) -> str:
        if call.name == "recall":
            words = _text(call.given["words"])
            return self._recall(words, turn, looked, alone)
        if call.name == "remember":
            try:
                n = _new(call.given, [turn], True, self._store.whole(turn), asked=True)
            except Outsider:
                return (
                    "It wasn't written down, because it might help an outsider. Say "
                    "that you don't keep things like that."
                )
            self._store.note(n)
            return "It's written down."
        self._store.ask_to_forget(self._now(), turn, _text(call.given["what"]))
        return (
            "The adults will see it, and one of them will decide. Nothing is gone yet."
        )

    def _recall(self, words: str, turn: int, looked: Looked, alone: str | None) -> str:
        notes = [*_different(self._store.recall(words, 3 * FOUND, alone))][:FOUND]
        given: list[Mapping[str, Any]] = []
        more: Mapping[str, Any] = {}
        for n in notes:
            one = _given(n, self._now().date())
            if n.held or n.matters is not Matters.NO:
                marked = {"in_confidence": "over", **one}
                if marked in looked.found:  # the newest last, as he has them
                    looked.found.remove(marked)
                elif len(looked.found) == CONFIDED:
                    more = {"and_more": FULL}
                    continue
                looked.found.append(marked)
            if n.held:
                # What's said of it now is only for them too, so that's written down
                # before he has it.
                self._store.only_for_them(turn)
                looked.only_for = alone
            given.append(one)
        return json.dumps({"found": given, **more}, ensure_ascii=False)


# There are confidences that he isn't given, because he has CONFIDED of them already.
FULL = "You've looked up as much as you can have in mind in one conversation"


def morning(now: datetime) -> datetime:
    """When this day of his began."""
    dawn = now.replace(hour=DAWN, minute=0, second=0, microsecond=0)
    return dawn if now >= dawn else dawn - timedelta(days=1)


def _line(t: Heard) -> Mapping[str, Any]:
    """One turn of earlier today, as he gets it."""
    one: dict[str, Any] = {"who": t.who, "they_said": t.they[:PART]}
    if t.sure is Sure.GUESSED:
        one["sure"] = str(t.sure)
    if t.matters is not Matters.NO:
        one["in_confidence"] = t.matters.name.lower()
    return {**one, "you_said": " ".join(t.he)[:PART]} if t.he else one


def _given(n: Note, today: date) -> Mapping[str, Any]:
    """A note, as he gets it. Who else may have been there isn't good enough for a
    confidence: it only says who was for certain."""
    one: dict[str, Any] = {
        "fact": n.words,
        "said_by": n.said_by,
        "sure": str(n.sure),
        "when": f"{n.at.day} {n.at:%B %Y}",
    }
    if n.held:  # whatever anybody made of it, and whoever else heard it
        whose = f"{n.held_for}'s. Nobody else may know."
        return {**one, "in_confidence": {"how_much": "real", "whose": whose}}
    much = n.confided(today)
    if much is Matters.NO:
        return {**one, "also_there": n.others} if n.others else one
    about: dict[str, Any] = {"how_much": much.name.lower(), "whose": n.whose}
    if n.there:
        about["told_in_front_of"] = [*n.there]
    if n.until is not None:
        about["until"] = f"{n.until.day} {n.until:%B %Y}"
    return {**one, "in_confidence": about}


def _different(notes: Iterable[Note]) -> Iterator[Note]:
    """Without any that says the same as one before it. People say things again, and
    each time is a note of its own, so that deleting one conversation leaves nothing of
    it in the notes of another. The newest of those has to come first."""
    given: set[object] = set()
    for n in notes:
        if (same := _same(n)) not in given:
            given.add(same)
            yield n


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
    },
    "required": ["turns", "notes"],
    "additionalProperties": False,
}


def _turns(c: Conversation) -> Mapping[int, Turn]:
    """What there may be something to remember in, by the number that each is sent
    under. Not what Claude wouldn't answer: it'd decline this too."""
    return {
        i: t
        for i, t in enumerate(c.turns, 1)
        if re.search(r"\w", t.heard)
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
        who = {**as_told(t.who), **also_there(t.there)}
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
    answers: Sequence[tuple[Sequence[int], str]], c: Conversation
) -> tuple[Sequence[NewNote], Sequence[Settled]] | None:
    """The notes that are in the answers, each after the part that it's about, and what
    they make of each turn. None: one of them isn't an answer. A note that's no use by
    itself is left out, and the others count. A turn that's left out stays unsorted, so
    he won't have it in mind today."""
    numbers = {i: t.number for i, t in _turns(c).items()}
    notes: list[NewNote] = []
    helps: set[int] = set()  # what's told there would help an outsider
    lines: list[tuple[int, Any]] = []
    for part, text in answers:
        try:
            whole: Any = json.loads(text)
            found, each = whole["notes"], whole["turns"]
            if not isinstance(found, list) or not isinstance(each, list):
                return None
        except KeyError, TypeError, ValueError:
            return None
        for one in cast(list[Any], found)[:MOST]:
            try:
                turns = [numbers[i] for i in one["turns"]]
                if turns and max(one["turns"]) in part:
                    notes.append(_new(one, turns, bool(one["lasting"]), c))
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
            much = Matters.REAL if turn in helps else _much(one["in_confidence"])
            if turn in settled:  # it has said two things of it
                much = max(much, settled[turn].matters)
            who, sure = _text(one["who"] or PERSON), Sure(one["sure"])
            settled[turn] = Settled(turn, who, sure, much)
        except KeyError, TypeError, ValueError:
            continue
    return notes, [*settled.values()]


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
    return replace(
        n,
        matters=much,
        whose=_text(one["whose"] or n.said_by),
        there=_there(one["told_in_front_of"], n, c),
        until=_until(one["until"], max(t.at for t in its).date()),
    )


def _much(x: object) -> Matters:
    """Only a plain answer makes it less than a real confidence."""
    return _MUCH.get(x, Matters.REAL) if isinstance(x, str) else Matters.REAL


def _there(claimed: Any, n: NewNote, c: Conversation) -> Sequence[str]:
    """Who else heard it told, and so may hear of it again. Somebody whom the interface
    had there for every word of it counts. Whoever takes the notes may add somebody, if
    they spoke by then, or in answer to it, under a label that's fairly sure, or if
    their name was said. So a guess never counts, nor somebody who only came later.

    "Remember that" may be about anything said before it, and nobody can say what. So
    for a note that he was asked to write, only those count who were there for every
    turn up to it, whatever anybody says or claims."""
    first, last = min(n.turns), max(n.turns)
    told = [t for t in c.turns if t.number in n.turns or (n.asked and t.number < last)]
    seen = were_there(x for t in told for x in t.there)
    names = seen.intersection(*(were_there([t.who, *t.there]) for t in told))
    if n.asked:
        return sorted(names - {n.said_by})
    answer = min((t.number for t in c.turns if t.number > last), default=last)
    then = [t.who for t in c.turns if first <= t.number <= answer]
    may = {x.casefold() for x in were_there(then)}
    words = [t.heard for t in c.turns if t.number <= answer]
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
