"""His answer, as it arrives, turned into whole sentences and the looks to go with them.

    pieces = Sentences(looks)
    pieces.add("[curious] Hello there. What's th")    # [Sentence("Hello there.", ...)]
    pieces.end()                                      # what's left, once he's finished

A sentence is given out as soon as it's certainly whole. Design: agent/README.md, "Looks
and movement are marks in his text, not tools".
"""

import re
from collections.abc import Collection
from dataclasses import dataclass

WAYS = ("speaker", "left", "right", "up", "down")  # where [look: ...] can send his eyes
LONGEST_MARK = 40  # letters. Past this, a "[" isn't the start of a mark

_MARK = re.compile(rf"\[([^\[\]\n]{{0,{LONGEST_MARK}}})\]")
# One that may still be coming.
_OPEN = re.compile(rf"\[[^\[\]\n]{{0,{LONGEST_MARK}}}$")
# The end of a sentence, but only once something follows it: "3." may become "3.5".
_END = re.compile(r"[.!?…।]+[\"'”’)\]]*(?=\s)|\n")
_SHORT = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|St|vs|e\.g|i\.e)|(?:^|\s)[A-Z])\.$")


@dataclass(frozen=True)
class Sentence:
    words: str  # "": only looks
    looks: tuple[str, ...] = ()  # the names of looks, or "look: left"


class Sentences:
    def __init__(self, looks: Collection[str]) -> None:
        self._looks = set(looks) | {f"look: {way}" for way in WAYS}
        self._text = ""
        self.unknown = 0  # marks that aren't in the list. They're dropped

    def add(self, piece: str) -> list[Sentence]:
        self._text += piece
        whole: list[Sentence] = []
        start = 0
        while end := _END.search(self._text, start):
            before = self._text[: end.end()]
            if _SHORT.search(before) or _OPEN.search(before):
                start = end.end()
                continue
            self._text = self._text[end.end() :]
            whole += self._sentence(before)
            start = 0
        return whole

    def end(self) -> list[Sentence]:
        """Only when he has finished. Otherwise what's left is half a sentence."""
        text, self._text = self._text, ""
        return self._sentence(text)

    def _sentence(self, text: str) -> list[Sentence]:
        looks: list[str] = []
        for name in _MARK.findall(text):
            name = re.sub(r"\s*:\s*", ": ", name.strip().lower())
            if name in self._looks:
                looks.append(name)
            else:
                self.unknown += 1
        words = " ".join(_MARK.sub(" ", text).split())
        words = re.sub(r" (?=[.,!?;:…])", "", words)
        return [Sentence(words, tuple(looks))] if words or looks else []
