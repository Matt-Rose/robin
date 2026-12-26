"""The only way out for his words. In this version they're printed.

    say.say(signed)      # only what check.py has signed

A test reads every other file here, to be sure that none of them can print, or open
anything that could carry his words. When he has a voice, it goes in here too.
"""

from collections.abc import Callable, Collection
from typing import Protocol

from robin.agent.check import Signed
from robin.agent.claude import Trouble

LOOKING = {
    "look: speaker": "looks at you",
    "look: left": "looks to his left",
    "look: right": "looks to his right",
    "look: up": "looks up",
    "look: down": "looks down",
}


class Unsigned(Exception):
    """Something tried to make him say a sentence that hasn't passed the check."""


class Mouth(Protocol):
    def out(self, text: str) -> None: ...


class Terminal:
    def out(self, text: str) -> None:
        print(text, end="", flush=True)


class Say:
    def __init__(
        self,
        signed: Callable[[Signed], bool],
        looks: Collection[str],
        mouth: Mouth | None = None,
    ) -> None:
        self._signed = signed
        self._looks = {name: name for name in looks} | LOOKING
        self._mouth = mouth or Terminal()
        self._midline = False

    def say(self, sentence: Signed) -> None:
        if not isinstance(sentence, Signed) or not self._signed(sentence):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise Unsigned
        self._put(sentence.words)

    def look(self, name: str) -> None:
        self._put(f"[{self._looks[name]}]")

    def ask(self) -> None:
        """Somebody else's turn to type."""
        self._mouth.out(f"{'\n' * self._midline}you: ")
        self._midline = False

    def took(self, first: float) -> None:
        self._put(f" ({first:.1f} s)")

    def trouble(self, trouble: Trouble) -> None:
        self._put(f"({trouble.value})")

    def _put(self, text: str) -> None:
        self._mouth.out(f"{' ' * self._midline}{text}")
        self._midline = True
