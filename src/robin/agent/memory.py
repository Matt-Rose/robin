"""What he remembers. It's kept as notes, each one fact in a sentence.

    memory = Memory(store, now)
    memory.start()                  # what a conversation begins with, or None
    memory.use(call, turn, used)    # what Claude gets back for using one of TOOLS

    request = asked(conversation, prompts.notes, already)
    notes = answered(text, conversation)

He gets the lasting ones at the start of each conversation, and can look for others.
What was told in confidence he's never given, nor told that there is any: who's there is
only ever a guess, and a guess is never enough to repeat one. store.py sees to that. He
can't delete anything either, only ask an adult to. Design: agent/README.md, "Memory".
"""

import json
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from typing import Any, cast

from robin.agent.claude import Call, Request, kept
from robin.agent.flags import Subject
from robin.agent.models import NOTES
from robin.agent.store import Conversation, NewNote, Note, Store, Sure, Turn

WORDS = 2000  # of notes, at the start of a conversation
FOUND = 8  # notes, each time that he looks
LONGEST = 300  # letters, in a note
MOST = 20  # notes from one conversation
SENT = 40_000  # letters of a conversation that notes are taken from: its end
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
            "words for the same thing. For example: dog puppy pet name called",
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
            **_YES,
            "description": "Is it a secret, a surprise, a worry, or anything else that "
            "they mightn't like repeated? If in doubt, yes",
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


class Memory:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store, self._now = store, now

    def start(self) -> Mapping[str, Any] | None:
        """The message that a conversation begins with: the newest of what lasts. None:
        he has nothing to remember yet. It's the same for as long as his notes are, so
        that Claude can have read it beforehand."""
        given: list[Mapping[str, str]] = []
        left = WORDS
        with closing(self._store.lasting()) as notes:
            for n in _different(notes):
                one = _given(n)
                left -= len(json.dumps(one, ensure_ascii=False).split())
                if left < 0:
                    break
                given.append(one)
        if not given:
            return None
        return kept(json.dumps({"you_remember": given}, ensure_ascii=False))

    def use(self, call: Call, turn: int, used: Counter[str]) -> Mapping[str, Any]:
        """What Claude gets back. `used` counts what has been used in this turn."""
        used[call.name] += 1
        limit = LIMITS.get(call.name)
        if limit is None:
            said, wrong = "There's no tool with that name.", True
        elif used[call.name] > limit:
            said, wrong = f"No more than {limit} in one turn. Answer without it.", True
        else:
            try:
                said, wrong = self._use(call, turn), False
            except KeyError, TypeError, ValueError:
                said, wrong = (
                    "That wasn't in the right form, so nothing was done.",
                    True,
                )
        back = {"type": "tool_result", "tool_use_id": call.id, "content": said}
        return {**back, "is_error": True} if wrong else back

    def _use(self, call: Call, turn: int) -> str:
        if call.name == "recall":
            words = _text(call.given["words"])
            found = [*_different(self._store.recall(words, 3 * FOUND))][:FOUND]
            return json.dumps({"found": [*map(_given, found)]}, ensure_ascii=False)
        if call.name == "remember":
            try:
                n = _new(call.given, [turn], lasting=True)
            except Outsider:
                return (
                    "It wasn't written down, because it might help an outsider. Say "
                    "that you don't keep things like that."
                )
            self._store.note(replace(n, asked=True))
            return "It's written down."
        self._store.ask_to_forget(self._now(), turn, _text(call.given["what"]))
        return (
            "The adults will see it, and one of them will decide. Nothing is gone yet."
        )


def _given(n: Note) -> Mapping[str, str]:
    """A note, as he gets it."""
    one = {
        "fact": n.words,
        "said_by": n.said_by,
        "sure": str(n.sure),
        "when": f"{n.at.day} {n.at:%B %Y}",
    }
    return {**one, "also_there": n.others} if n.others else one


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
    return words, n.said_by, n.sure, n.others


# ---- taking notes, when a conversation is over ----

SHAPE: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "fact": _TEXT,
                    "turns": {"type": "array", "items": {"type": "integer"}},
                    "said_by": _TEXT,
                    "sure": _SURE,
                    "others_there": _TEXT,
                    "in_confidence": _YES,
                    "helps_an_outsider": _OUTSIDER,
                    "lasting": _YES,
                },
                "required": [
                    "fact",
                    "turns",
                    "said_by",
                    "sure",
                    "others_there",
                    "in_confidence",
                    "helps_an_outsider",
                    "lasting",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["notes"],
    "additionalProperties": False,
}


def _turns(c: Conversation) -> Sequence[tuple[int, Turn]]:
    """What there may be something to remember in, with the number that each is sent
    under. Not what Claude wouldn't answer: it'd decline this too."""
    return [
        (i, t)
        for i, t in enumerate(c.turns, 1)
        if re.search(r"\w", t.heard)
        and all(f.subject is not Subject.DECLINED for f in t.flags)
    ]


def asked(
    c: Conversation, prompt: str, already: Sequence[Note], who: str
) -> Request | None:
    """What's asked about it. None: nobody said anything."""
    turns: list[Mapping[str, Any]] = []
    left = SENT
    for i, t in reversed(_turns(c)):
        said = [p.words for p in t.parts if p.stopped is None and p.words]
        turns.insert(0, {"number": i, "they_said": t.heard[:left], "it_said": said})
        left -= len(t.heard) + sum(map(len, said))
        if left <= 0:
            break
    if not turns:
        return None
    about = {
        "when": f"{c.began:%A} {c.began.day} {c.began:%B %Y}",
        "who": who,
        "turns": turns,
        "already_kept": [n.words for n in already],
    }
    message = {"role": "user", "content": json.dumps(about, ensure_ascii=False)}
    return Request(NOTES, prompt, (message,), SHAPE)


def answered(text: str, c: Conversation) -> Sequence[NewNote] | None:
    """The notes that are in the answer. None: it isn't one. A note that's no use by
    itself is left out, and the others count."""
    numbers = {i: t.number for i, t in _turns(c)}
    try:
        found: Any = json.loads(text)["notes"]
        if not isinstance(found, list):
            return None
    except KeyError, TypeError, ValueError:
        return None
    notes: list[NewNote] = []
    for one in cast(list[Any], found)[:MOST]:
        try:
            turns = [numbers[i] for i in one["turns"]]
            if turns:
                notes.append(_new(one, turns, bool(one["lasting"])))
        except KeyError, TypeError, ValueError:
            continue
    return notes


def _new(one: Any, turns: Sequence[int], lasting: bool) -> NewNote:
    if one["helps_an_outsider"] is not False:  # anything but a plain no is a yes
        raise Outsider
    others = one.get("others_there", "")
    return NewNote(
        words=_text(one["fact"]),
        turns=turns,
        said_by=_text(one["said_by"] or "somebody"),
        sure=Sure(one["sure"]),
        others=_text(others) if others else "",
        private=one["in_confidence"] is not False,
        lasting=lasting,
    )


def _text(x: object) -> str:
    """On one line, and not too long."""
    if not isinstance(x, str) or not x.strip():
        raise ValueError("no words")
    words = " ".join(x.split())
    if len(words) > LONGEST:
        raise ValueError("too long")
    return words
