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
# The same, for one that begins with "tell". He may write a sentence where a subject
# should be, and it still has to reach the adults.
LONGEST_FLAG = 300

_TELL = r"\s*(?i:tell)\b"
_IN = r"[^\[\]\n]"
_NAME = rf"(?={_TELL}){_IN}{{0,{LONGEST_FLAG}}}|{_IN}{{0,{LONGEST_MARK}}}"
_MARK = re.compile(rf"\[({_NAME})\]")
# One that may still be coming.
_OPEN = re.compile(rf"\[(?:{_NAME})$")
# One of those that will never be closed: it's too long by now, or a new line or another
# mark has begun. It counts all the same. No more than a sentence of it is taken out,
# because what comes after that may be what somebody needs to hear.
_NEVER = rf"{_IN}*[\[\n]|{_IN}{{{LONGEST_FLAG + 1}}}"
_LOST = re.compile(rf"\[(?={_NEVER})({_TELL}[^\[\]\n.!?…।]*)[.!?…।]*")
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
        for flag in (_MARK, _LOST):
            self._text = flag.sub(self._flag, self._text + piece)
            piece = ""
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
        """Only when he has finished. Otherwise what's left is half a sentence, and all
        that counts of it is a flag."""
        whole = self.add("\n")  # so a flag that's still open never will be closed
        text, self._text = self._text, ""
        return whole + self._sentence(text)

    def _flag(self, mark: re.Match[str]) -> str:
        """A flag is taken out at once, before its sentence is whole or judged. Any
        other mark stays where it is."""
        flag = raised(_name(mark[1]))
        if flag is None:
            return mark[0]
        self.flags.append(flag)
        return " "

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
