"""What silences him. A few words do, as his name does, but only if they're all that
somebody says: a word for stopping, "be quiet", or one of the household's goodbyes. And
was what they said nothing but a stop for his wheels?

    hush = HisSilence(wheels.stopped_by, goodbyes)
    hush.at_once("Stop!", answer)    # as soon as it's known. Is he to fall silent?
    hush.cut_off()                   # somebody stopped his voice. Was it with that?
    hush.obeys(said, answer, at_it)  # the same words, as a Said. Did they silence him?
    hush.made_of(said, half)         # and the Order that his turn goes by

So each sentence comes twice: `at_once` while he may still be talking, and `obeys` once
it's their turn. `answer` is the one that he's thinking of or giving just then, and
`at_it` says whether more of it may come. If they go on with a sentence, all of it comes
again, and `half` is what was made of the first of it. That only holds if there's still
nothing more to it: "Stop." and then "I'm hurt" is never silence.

What only stops his wheels, such as "don't go", doesn't silence him: it may be a
frightened child who says it. wheels.py has those words. Design: agent/README.md, "A few
words silence him".
"""

import re
from collections import deque
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from typing import Protocol

from robin.agent.wheels import HIS_NAME, only_stops
from robin.between import Said

# May a few words silence him in the middle of an answer, as his name does? Decided by
# the owner for a first version, and it may be refined. His wheels stop either way.
CUTS_OFF = True
# Nothing but these, or a goodbye of the household's. All that stops his wheels is more,
# such as "don't go", and then he goes on: it may be a frightened child who says it.
SILENCE = (
    *("stop", "halt", "wait", "hold on", "stop it", "stop talking"),
    *("quiet", "be quiet"),
)


class Answer(Protocol):
    """One of his, to something that somebody said."""

    @property
    def unheard(self) -> bool:
        """Has nobody heard any of it, as far as he knows by now?"""
        ...


@dataclass(frozen=True)
class Order:
    """What somebody told him to do, if that's all there is to what they said."""

    halted: bool = False  # it stopped his wheels
    silenced: bool = False  # it silenced him


@dataclass
class _AtOnce:
    """What came of a sentence there and then, before it was anybody's turn."""

    words: str = field(repr=False)
    halted: bool  # his wheels, and there's nothing else in it to answer
    cuts: bool  # him off, if the interface agrees: it may have been his own voice
    answer: Answer | None = field(repr=False)  # that he was thinking of, or giving
    cut: bool = False  # has it cut off anything that he was saying?
    # Or did it come between two sentences? He's still at that answer when they're given
    # to him. If they hadn't cut him off, they'd have waited until he had finished.
    gap: bool = False

    @property
    def silenced(self) -> bool:
        """Was there anything to silence, and was it? An answer that nobody had heard
        any of is dropped, whoever's voice it was."""
        unheard = self.answer is not None and self.answer.unheard
        return self.cuts and (self.cut or self.gap or unheard)


class HisSilence:
    def __init__(
        self,
        # The rule for his wheels. Did that stop them, and was it all that they said?
        stops: Callable[[str], tuple[bool, bool]],
        goodbye: Collection[str],
    ) -> None:
        self._stops, self._goodbye = stops, goodbye
        # What `at_once` made of each sentence, until it comes as a Said, and then of
        # that one.
        self._at_once: deque[_AtOnce] = deque(maxlen=20)
        self._obeyed: tuple[Said, Order] | None = None

    def at_once(self, words: str, answer: Answer | None) -> bool:
        """If it stops his wheels, they have stopped before this returns. Is he to fall
        silent too?"""
        going, only = self._stops(words)
        cuts = CUTS_OFF and self._silences(words)
        self._at_once.append(_AtOnce(words, going and only, cuts, answer))
        return cuts

    def _silences(self, words: str) -> bool:
        return is_goodbye(words, self._goodbye) or _nothing_but(words, SILENCE)

    def cut_off(self) -> bool:
        """Something that he was saying has been cut off, by his name or by words like
        these. The Said for those comes after this. Was it with them?"""
        by = [x for x in self._at_once if x.cuts]
        for x in by:
            x.cut = True
        return bool(by)

    def obeys(self, said: Said, answer: Answer | None, at_it: bool) -> bool:
        """The same words again, before anything else is done with them. They stop his
        wheels only once: somebody may have sent him on since. Did they silence him?"""
        if said.words not in [x.words for x in self._at_once]:
            self.at_once(said.words, answer)
        for x in self._at_once:
            x.gap = at_it and x.answer is not None and x.answer is answer
        halted = silenced = False
        while (one := self._at_once.popleft()).words != said.words:
            # Said twice, and the interface has put them together: "Stop! Stop!"
            if f"{_plain(said.words)} ".startswith(f"{_plain(one.words)} "):
                halted |= one.halted
                silenced |= one.silenced
        first = self._still(said.words, Order(halted, silenced))
        order = Order(one.halted or first.halted, one.silenced or first.silenced)
        self._obeyed = said, order
        return order.silenced

    def _still(self, words: str, first: Order) -> Order:
        """If the first half did that, does it still hold for all of it?"""
        only = self._silences(words)
        return Order(
            halted=first.halted and (only or only_stops(words)),
            silenced=first.silenced and only,
        )

    def made_of(self, said: Said, half: Order | None) -> Order:
        """What `obeys` made of it, and of the half of it that he had heard before."""
        order = Order()
        if self._obeyed is not None and self._obeyed[0] is said:
            order = self._obeyed[1]
        if half is None:
            return order
        first = self._still(said.words, half)
        return Order(order.halted or first.halted, order.silenced or first.silenced)


def is_goodbye(words: str, goodbye: Collection[str]) -> bool:
    return _nothing_but(words, goodbye)


def _nothing_but(words: str, those: Collection[str]) -> bool:
    """Is it one of those, or more than one, or one said twice? Each may come with his
    name and "please"."""
    said, each = _bare(words), [x for x in map(_bare, those) if x]
    at = {0}  # how far those may reach, one after the other
    for i in range(len(said)):
        if i in at:
            at |= {i + len(x) for x in each if said[i : i + len(x)] == x}
    return bool(said) and len(said) in at


def _bare(words: str) -> list[str]:
    """Each word, but for his name and "please"."""
    aside = re.compile(f"{HIS_NAME}|please")
    return [x for x in _plain(words).split() if not aside.fullmatch(x)]


def _plain(words: str) -> str:
    return " ".join(re.sub(r"[^\w\s']", " ", words.casefold()).split())
