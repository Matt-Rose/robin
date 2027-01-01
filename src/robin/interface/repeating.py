"""How he learns somebody by talking: he says a short sentence, and they say it after
him, eight times. Then they look at him for a moment.

    lesson = Repeating(clock, faces=True)
    lesson.next()            # what he's to say now, or None: he waits
    lesson.spoke(whole)      # that's over, and was it heard to its end?
    lesson.heard(utterance)  # a Read: was it what they were to say?
    lesson.saw(looks)        # at the only face that's there
    lesson.over              # a How, once it is. Then `voice` and `face`

**All that he can say here is in FIXED, word for word,** and people have read it. It's
the only way round the check on what Claude writes, so nothing is ever put into it: no
name, and no words of anybody's.

**Only what matches the sentence is learnt from,** as in lessons.py, and all eight have
to sound like one person. So whoever answers in between is noticed. And it has to be the
right person: `theirs` says so, of all eight together. Otherwise a keen grandchild could
say them for whoever said yes, and he'd know the child by that name. Nothing is kept
before the end, and nothing at all if it's stopped. senses.py runs it.
"""

from collections.abc import Callable, Sequence

import numpy as np

from robin.between import How
from robin.interface.faces import Look
from robin.interface.hearing import Utterance
from robin.interface.learnt import Numbers, average
from robin.interface.lessons import Read, compared, odd_ones, reads

OPEN = "Say each of these after me, please."
AGAIN = "Once more, please."
EYES = "Now look into my eyes for a moment."
THANKS = "Thank you, that was all of them."
# For a young child to say after him, so about eight short words. Together they have
# most of the sounds of English.
LINES = (
    "My cat sleeps under the big blue chair.",
    "We saw three frogs beside the old pond.",
    "I like hot toast with butter and jam.",
    "The red kite flew high over the trees.",
    "Please put your muddy boots by the door.",
    "The moon is bright and the sky is dark.",
    "A small mouse ran across the kitchen floor.",
    "Can you hear the rain on the window?",
)
FIXED = frozenset({OPEN, AGAIN, EYES, THANKS, *LINES})

ENOUGH = 1.5  # s of voice in one, as in whose_voice.py
WAITS = 8.0  # s for them to begin, and for a face that looks at him
TRIES = 3  # at one sentence
LASTS = 300.0  # s, for all of it
ODD = 3  # sentences that don't sound like the rest, and it was more than one person
LOOKS = 12  # at their face: some 3 s of them
CLEAR = 16.0  # each at least as strong as this (faces.Look), or it's learnt badly
FACE = 0.5  # as much like the rest of them as this, or it's another face


class Repeating:
    def __init__(
        self,
        clock: Callable[[], float],
        faces: bool,  # is there anything to know a face with?
        lines: Sequence[str] = LINES,
        theirs: Callable[[Numbers], bool] = lambda _: True,
    ) -> None:
        self._clock, self._faces, self._lines = clock, faces, lines
        self._theirs = theirs
        self._until = clock() + LASTS
        self._got: dict[int, Numbers] = {}
        self._looks: list[Look] = []
        self._saying = False
        self._asked = 0.0  # when he had said all that he had to
        self._tries, self._heard_any, self._odd = 0, False, False
        self.over: How | None = None
        self.voice: Numbers | None = None  # one for each sentence
        self.face: Numbers | None = None  # one for each look
        self._ask(OPEN)

    def _line(self) -> str:
        """EYES, once they've said all of them."""
        left = (x for i, x in enumerate(self._lines) if i not in self._got)
        return next(left, EYES)

    @property
    def done(self) -> int:
        """How many of the sentences he has."""
        return len(self._got)

    @property
    def looking(self) -> bool:
        """Is it their face that he wants now?"""
        return self.over is None and self._line() == EYES

    # ---- what he says ----

    def _ask(self, *before: str) -> None:
        self._queue = [*before, self._line()]  # to be said, before he waits

    def next(self) -> str | None:
        """Ask only while he's quiet, and nobody is talking."""
        now = self._clock()
        if self.over is None and now >= self._until:
            self.over = How.COULDNT
        if self.over or self._saying:
            return None
        if not self._queue and now - self._asked >= WAITS:
            self._once_more()
        if self.over or not self._queue:
            return None
        self._saying = True
        return self._queue.pop(0)

    def spoke(self, whole: bool) -> None:
        """Whatever `next` gave is over. If it was broken off, he says it again."""
        self._saying, self._asked = False, self._clock()
        if not whole:
            self._ask()

    def _once_more(self) -> None:
        self._tries += 1
        if self._tries < TRIES:
            self._ask(AGAIN)
        elif self.looking:
            self._ends()  # he knows their voice, and that's something
        else:
            self.over = How.COULDNT if self._heard_any else How.STOPPED

    def _goes_on(self) -> None:
        self._tries, self._heard_any = 0, False
        if self.looking and not self._faces:
            self._ends()
        else:
            self._ask()

    # ---- what they say ----

    def read(self, words: str) -> Read | None:
        return None if self.over or self.looking else compared(words, self._line())

    def heard(self, u: Utterance) -> Read | None:
        if (read := self.read(u.words)) is None:
            return None
        self._heard_any = True
        seconds = sum(x.seconds for x in u.voices)
        if self._saying or self._queue:
            return read  # they said it along with him. Afterwards it's their turn
        whole = reads(u.words, self._line())
        if not whole or u.while_speaking or u.mixed or seconds < ENOUGH:
            self._once_more()
            return read
        which = self._lines.index(self._line())
        self._got[which] = average(np.stack([x.numbers for x in u.voices]))
        if len(self._got) == len(self._lines):
            self._one_person()
        if not self.over:
            self._goes_on()
        return read

    def _one_person(self) -> None:
        """Those that don't sound like the rest have to be said again, once."""
        got = np.stack([self._got[i] for i in range(len(self._lines))])
        odd = odd_ones(got)
        several = odd and (self._odd or len(odd) >= ODD)
        if several or (not odd and not self._theirs(got)):
            self.over = How.MIXED
        self._odd = True
        for i in odd:
            del self._got[i]

    # ---- and their face ----

    def saw(self, looks: Sequence[Look]) -> None:
        """The newest few at the only face that's there. They may come again."""
        if not self.looking:
            return
        have = {id(x) for x in self._looks}
        self._looks += [x for x in looks if x.strength >= CLEAR and id(x) not in have]
        if len(self._looks) < LOOKS:
            return
        each = np.stack([x.numbers for x in self._looks])
        if min(each @ average(each)) < FACE:
            self._looks = []  # somebody else came into it
            return
        self.face = each
        self._ends()

    def _ends(self) -> None:
        self.voice = np.stack([self._got[i] for i in range(len(self._lines))])
        self.over = How.DONE

    def stop(self) -> None:
        """Even if it's just been done: nobody has kept it yet."""
        self.over, self.voice, self.face = How.STOPPED, None, None
