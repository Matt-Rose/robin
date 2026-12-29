"""His mouth: the only way out for his words. In this version they're printed.

    say = Say(signed, looks)     # what tells it that a sentence may be said
    say.say(sentence)            # Unsigned, if it mayn't

A test reads every other file here, to be sure that none of them can print, or open
anything that could carry his words. When he has a voice, it goes in here too.
"""

from collections.abc import Collection
from typing import Protocol

from robin.between import Signed, Signs, Trouble, Unsigned

LOOKING = {
    "look: speaker": "looks at you",
    "look: left": "looks to his left",
    "look: right": "looks to his right",
    "look: up": "looks up",
    "look: down": "looks down",
}


class Screen(Protocol):
    def out(self, text: str) -> None: ...


class Terminal:
    def out(self, text: str) -> None:
        print(text, end="", flush=True)


class Say:
    def __init__(
        self,
        signed: Signs,
        looks: Collection[str],
        screen: Screen | None = None,
    ) -> None:
        self._signed = signed
        self._looks = {name: name for name in looks} | LOOKING
        self._screen = screen or Terminal()
        self._midline = False

    def say(self, sentence: Signed, answers: int | None = None) -> None:
        if not isinstance(sentence, Signed) or not self._signed(sentence):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise Unsigned
        self._put(sentence.words)

    def hush(self) -> None:
        """What's printed is printed."""

    def look(self, name: str) -> None:
        self._put(f"[{self._looks[name]}]")

    def ask(self) -> None:
        """Somebody else's turn to type."""
        self._screen.out(f"{'\n' * self._midline}you: ")
        self._midline = False

    def took(self, first: float) -> None:
        self._put(f" ({first:.1f} s)")

    def trouble(self, trouble: Trouble) -> None:
        self._put(f"({trouble.value})")

    def _put(self, text: str) -> None:
        self._screen.out(f"{' ' * self._midline}{text}")
        self._midline = True
