"""The tools that he has only with a body. Those that he always has are in memory.py."""

from collections.abc import Mapping, Sequence
from typing import Any

BODY_TOOLS: tuple[Mapping[str, Any], ...] = (
    {
        "name": "let_it_pass",
        "description": "Says nothing at all, because what you heard wasn't meant for "
        "you: people talking to each other, somebody on the phone, or a television. "
        "Use it by itself, and write nothing with it. If they may well have meant you, "
        "answer instead.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
)


# How many of each he may use in one turn. More of them get an answer that says so.
LIMITS = {"go": 1}


def go_to(places: Sequence[str]) -> Mapping[str, Any]:
    """Only while there are any."""
    return {
        "name": "go",
        "description": "Drives to one of the places that the adults have named on the "
        "map of this floor. Use it when somebody asks you to go to one or to come to "
        "one, a child too. If what they call it isn't in the list, use the one that "
        "they must mean, or ask. You find the way by yourself and stop for people. "
        "Anybody can stop you by saying so.",
        "input_schema": {
            "type": "object",
            "properties": {"place": {"type": "string", "enum": [*places]}},
            "required": ["place"],
            "additionalProperties": False,
        },
    }
