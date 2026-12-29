"""The tools that he has only with a body. Those that he always has are in memory.py."""

from collections.abc import Mapping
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
