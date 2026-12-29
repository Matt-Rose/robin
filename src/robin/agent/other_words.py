"""Other words for what he remembers: how somebody might ask about each note, one day,
in words that aren't in it. They're only ever searched. Claude writes them, once, when
the note is new.

    request = asked(some, prompts.ways)             # up to AT_ONCE notes
    words = answered(some, text)                    # by the note's number, or None
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any, cast

from robin.agent.claude import Request
from robin.agent.models import NOTES
from robin.agent.store import Note

AT_ONCE = 10  # notes, in one question
# Tokens that it may write, thinking included. The most that it could cost is held while
# it's asked, and somebody may begin to talk meanwhile. It wrote 1,525 at most for 10 of
# the invented year's notes, and 223 for one. What's cut short is no use.
LEAST, EACH = 500, 200
MOST = 8  # ways to ask about one of them
LONGEST = 150  # letters in each
WRITING = 120.0  # s. Nobody waits

SHAPE: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "asked": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["number", "asked"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["notes"],
    "additionalProperties": False,
}


def asked(notes: Sequence[Note], prompt: str) -> Request:
    about = [
        {"number": i, "fact": n.words, "said_by": n.said_by}
        for i, n in enumerate(notes, 1)
    ]
    message = {
        "role": "user",
        "content": json.dumps({"notes": about}, ensure_ascii=False),
    }
    model = replace(NOTES, most=LEAST + EACH * len(notes))
    return Request(model, prompt, (message,), SHAPE, patience=WRITING)


def answered(notes: Sequence[Note], text: str) -> Mapping[int, Sequence[str]] | None:
    """None: it isn't an answer, or it leaves one of them out. What that one says may
    have got into the words for the others, and nobody would know."""
    try:
        each: Any = json.loads(text)["notes"]
    except KeyError, TypeError, ValueError:
        return None
    if not isinstance(each, list):
        return None
    found: dict[int, Sequence[str]] = {}
    for one in cast(list[Any], each):
        try:
            i, ways = one["number"], one["asked"]
            if type(i) is int and 1 <= i <= len(notes) and isinstance(ways, list):
                if some := _plain(cast(list[Any], ways)):
                    found[notes[i - 1].number] = some
        except KeyError, TypeError:
            continue
    return found if len(found) == len(notes) else None


def _plain(ways: Sequence[Any]) -> Sequence[str]:
    lines = [" ".join(w.split()) for w in ways if isinstance(w, str)]
    return [w[:LONGEST] for w in dict.fromkeys(lines) if w][:MOST]
