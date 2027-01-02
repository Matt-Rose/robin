"""What silences him. A few words do, as his name does, but only if they're all that
somebody says: a word for stopping, "be quiet", or one of the household's goodbyes. And
was what they said nothing but a stop for his wheels?

    hush = HisSilence(wheels.stopped_by, goodbyes)
    hush.at_once("Stop!", busy, now)  # as soon as it's known. Is he to fall silent?
    hush.cut_off()                 # somebody stopped his voice. Was it with that?
    hush.obeys(said, busy, now)    # the same words, as a Said. Did they silence him?
    hush.made_of(said, half)       # and the Order that his turn goes by

So each sentence comes twice: `at_once` while he may still be talking, and `obeys` once
it's their turn. `busy`: is there anything to silence just then? If they go on with a
sentence, all of it comes again, and `half` is what was made of the first of it. That
only holds if there's still nothing more to it: "Stop." and then "I'm hurt" is never
silence.

Whether it was his own voice is the interface's to say, in `Said.cut_off`.

What only stops his wheels, such as "don't go", doesn't silence him: it may be a
frightened child who says it. wheels.py has those words. Design: agent/README.md, "In
his body".
"""

import re
from collections import deque
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from robin.agent.wheels import HIS_NAME, may_mean_stop, only_stops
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


@dataclass(frozen=True)
class Order:
    """What somebody told him to do, if that's all there is to what they said."""

    halted: bool = False  # it stopped his wheels
    silenced: bool = False  # it silenced him

    def __or__(self, other: Order) -> Order:
        return Order(self.halted or other.halted, self.silenced or other.silenced)


@dataclass
class _AtOnce:
    """What came of a sentence there and then, before it was anybody's turn."""

    words: str = field(repr=False)
    at: datetime  # when it arrived
    cuts: bool  # him off, if the interface agrees: it may have been his own voice
    order: Order  # if it wasn't, and there was nothing more to it
    stops: bool  # may it have meant that he isn't to go anywhere?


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
        self._obeyed: tuple[Said, Order, datetime] | None = None

    def at_once(self, words: str, busy: bool, now: datetime) -> bool:
        """If it stops his wheels, they have stopped before this returns. Is he to fall
        silent too?"""
        going, only = self._stops(words)
        cuts = CUTS_OFF and self.silences(words)
        order = Order(going and only, busy)
        self._at_once.append(_AtOnce(words, now, cuts, order, may_mean_stop(words)))
        return cuts

    def silences(self, words: str) -> bool:
        """Would it, if he was saying something?"""
        return is_goodbye(words, self._goodbye) or _nothing_but(words, SILENCE)

    def cut_off(self) -> bool:
        """Something that he was saying has been cut off, by his name or by words like
        these. The Said for those comes after this. Was it with them?"""
        return any(x.cuts for x in self._at_once)

    @property
    def called_off(self) -> bool:
        """Has anybody said "no, don't come", or the like, since whatever he's answering
        now? He only gets to that afterwards, and mustn't have set off by then."""
        return any(x.stops for x in self._at_once)

    @property
    def unanswered(self) -> Sequence[str]:
        """What has been said since, or by others, and has to wait for its turn."""
        return [x.words for x in self._at_once]

    def obeys(self, said: Said, busy: bool, now: datetime) -> bool:
        """The same words again, before anything else is done with them. They stop his
        wheels only once: somebody may have sent him on since. Did they silence him?"""
        if said.words not in [x.words for x in self._at_once]:
            self.at_once(said.words, busy, now)
        order = Order()
        while (one := self._at_once.popleft()).words != said.words:
            # Said twice, and the interface has put them together: "Stop! Stop!"
            if f"{_plain(said.words)} ".startswith(f"{_plain(one.words)} "):
                order |= one.order
        order = self._holds(order | one.order, said)
        self._obeyed = said, order, one.at
        return order.silenced

    def arrived(self, said: Said) -> datetime | None:
        """When they said it. Its turn may come much later. None: nobody knows."""
        obeyed = self._obeyed
        return obeyed[2] if obeyed is not None and obeyed[0] is said else None

    def _holds(self, order: Order, said: Said) -> Order:
        """What was made of the first of it, or of each half: is that all there is to
        what they said, and was it them?"""
        only = self.silences(said.words) or only_stops(said.words)
        return Order(order.halted and only, order.silenced and said.cut_off)

    def made_of(self, said: Said, half: Order | None) -> Order:
        """What `obeys` made of it, and of the half of it that he had heard before."""
        order = Order() if half is None else self._holds(half, said)
        if self._obeyed is not None and self._obeyed[0] is said:
            order |= self._obeyed[1]
        return order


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
