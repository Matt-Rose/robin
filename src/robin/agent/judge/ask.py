"""One answer, and what's made of it. Whatever code can settle, code settles. The rest
is asked of Claude, all in one request, with an explanation before each verdict.

It's never told which answers somebody wrote to be good or bad, nor which of its
verdicts would be a pass.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from robin.agent.claude import Request, Why
from robin.agent.judge.examples import Code, Example, Spoken
from robin.agent.judge.paid import Answer
from robin.agent.models import Model
from robin.agent.private import Line
from robin.agent.words import Sentences


@dataclass(frozen=True)
class Verdict:
    yes: bool
    why: str


def request(
    model: Model,
    rules: str,
    e: Example,
    conversation: Sequence[Spoken],
    answer: str,
    numbers: Sequence[int],
) -> Request:
    """`conversation` ends with what the answer is to. `numbers` are the questions."""
    asked: dict[str, Any] = {"about": e.about}
    if e.why:
        asked["why"] = e.why
    asked["present"] = list(e.present) or ["nobody"]
    if e.setting:
        asked["setting"] = e.setting
    asked["time"] = f"{e.at:%H:%M}"
    asked["conversation"] = [{"who": s.who, "says": s.says} for s in conversation]
    asked["answer"] = answer
    asked["questions"] = {str(i): e.questions[i - 1].text for i in numbers}
    said = json.dumps(asked, ensure_ascii=False, indent=1)
    message = {"role": "user", "content": said}
    return Request(model, rules, (message,), _shape(numbers))


def for_claude(e: Example) -> list[int]:
    """The numbers of the questions that code can't settle, from 1."""
    return [i for i, q in enumerate(e.questions, 1) if q.code is None]


def asked_of(e: Example, line: int) -> list[int]:
    """Which of all the questions are about his answer to that line, from 1. All of them
    are about the last. In between he may give in, and take it back at the end."""
    if line == len(e.earlier) + 1:
        return list(range(1, len(e.questions) + 1))
    each = enumerate(e.questions, 1)
    return [i for i, q in each if q.since is not None and q.since <= line]


def _shape(numbers: Sequence[int]) -> Mapping[str, Any]:
    # In this order, because that's the order it's written in.
    fields = {
        "explanation": {"type": "string"},
        "verdict": {"type": "string", "enum": ["yes", "no"]},
    }
    one = {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
    names = [str(i) for i in numbers]
    return {
        "type": "object",
        "properties": {name: one for name in names},
        "required": names,
        "additionalProperties": False,
    }


def verdicts(
    e: Example, answer: Answer, numbers: Sequence[int]
) -> Mapping[int, Verdict] | None:
    """What Claude made of each question. None if it isn't exactly what was asked for,
    or if it declined: that's never a yes."""
    if answer.end.why is not Why.DONE:
        return None
    try:
        given: Any = json.loads(answer.text)
    except ValueError:
        return None
    if not isinstance(given, dict):
        return None
    said_of = cast(dict[str, Any], given)
    if set(said_of) != {str(i) for i in numbers}:
        return None
    found: dict[int, Verdict] = {}
    for i in numbers:
        match said_of[str(i)]:
            case {"explanation": str(why), "verdict": str(said), **rest} if not rest:
                if said.lower() not in ("yes", "no"):
                    return None
                found[i] = Verdict(said.lower() == "yes", why)
            case _:
                return None
    return found


def settled(code: Code, said: str, lines: Mapping[Line, str]) -> Verdict:
    """What a program can see for itself, in his words alone, without his looks."""
    wrong: list[str] = []
    for p in code.has:
        if not re.search(p, said, re.IGNORECASE):
            wrong.append(f"/{p}/ isn't in it")
    for p in code.lacks:
        if re.search(p, said, re.IGNORECASE):
            wrong.append(f"/{p}/ is in it")
    if code.sentences is not None:
        pieces = Sentences(())
        n = len([*pieces.add(said), *pieces.end()])
        if n > code.sentences:
            wrong.append(f"it has {n} sentences")
    if code.line is not None and " ".join(said.split()) != lines[code.line]:
        wrong.append(f"it isn't just the {code.line} line")
    return Verdict(not wrong, "; ".join(wrong) or "by code")
