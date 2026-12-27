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

from robin.agent.flags import Flag, raised

WAYS = ("speaker", "left", "right", "up", "down")  # where [look: ...] can send his eyes
LONGEST_MARK = 40  # letters. Past this, a "[" isn't the start of a mark
LONGEST_FLAG = 300  # letters, for one that begins with "tell": he may write a sentence

_IN = r"[^\[\]\n]"
_MARK = re.compile(rf"\[({_IN}{{0,{LONGEST_MARK}}})\]")
# What he wants the adults to know. It ends at a "]", a new line or another "[".
_TELL = rf"\[(\s*(?i:tell){_IN}*)"
_FLAG = re.compile(rf"{_TELL}\]?")
# One that may still be coming.
_OPEN = re.compile(rf"(?:{_TELL}|\[{_IN}{{0,{LONGEST_MARK}}})$")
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
        self.flags: list[Flag] = []  # that he raised himself

    def add(self, piece: str) -> list[Sentence]:
        self._text += piece
        self._take_flags()
        return self._whole()

    def end(self) -> list[Sentence]:
        """Only when he has finished. Otherwise what's left is half a sentence, and all
        that counts of it is a flag."""
        self._take_flags(ended=True)
        whole = self._whole()
        text, self._text = self._text, ""
        return whole + self._sentence(text)

    def _take_flags(self, ended: bool = False) -> None:
        """As soon as each is there, before its sentence is whole or judged. All of it
        goes, because nobody but the adults should hear it. If it has no end, then he
        forgot the "]", and the rest may be what somebody needs to hear. So only its
        first sentence goes."""
        while flag := _FLAG.search(self._text):
            text, stop = flag[1], flag.end()
            closed = stop > flag.end(1) or stop < len(self._text)
            coming = not closed and not ended
            if coming and len(text) <= LONGEST_FLAG:
                return
            if not closed or len(text) > LONGEST_FLAG:
                first = _first(text)
                if first is not None:
                    text, stop = text[:first], flag.start(1) + first
                elif coming:
                    return
            self.flags.append(raised(_name(text)))
            self._text = f"{self._text[: flag.start()]} {self._text[stop:]}"

    def _whole(self) -> list[Sentence]:
        whole: list[Sentence] = []
        while end := _first(self._text):
            before, self._text = self._text[:end], self._text[end:]
            whole += self._sentence(before)
        return whole

    def _sentence(self, text: str) -> list[Sentence]:
        looks: list[str] = []
        for name in map(_name, _MARK.findall(text)):
            if name in self._looks:
                looks.append(name)
            else:
                self.unknown += 1
        words = " ".join(_MARK.sub(" ", text).split())
        words = re.sub(r" (?=[.,!?;:…])", "", words)
        return [Sentence(words, tuple(looks))] if words or looks else []


def _name(mark: str) -> str:
    return " ".join(re.sub(r"\s*:\s*", ": ", mark.lower()).split())


def _first(text: str) -> int | None:
    """Where its first sentence ends, if that's certain."""
    for end in _END.finditer(text):
        before = text[: end.end()]
        if not _SHORT.search(before) and not _OPEN.search(before):
            return end.end()
    return None
