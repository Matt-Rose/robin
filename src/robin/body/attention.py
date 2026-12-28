"""When sound and pictures may leave at all. No I/O.

**Asleep, waking or awake** is about listening. Only his name wakes him. Everything the
Mac can say either keeps him awake a little longer or sends him to sleep.

**Out** is about driving, awake or not. The Mac may send him off by itself. While he's
out he may use his cameras, but it never opens his ears.

Design: body/README.md, "When he listens" and "When he's out".
"""

import time
from collections.abc import Callable
from enum import Enum

LIGHT = 1.0  # s to wait for the ears' light, when waking or if it's lost
FIRST = 10.0  # s awake after his name, before the Mac must have said `stay`
STAY = 30.0  # s that one `stay` can buy, at most
QUIET = 60.0  # s without speech, whatever the Mac says
STANDS = 20.0  # s without moving, and he isn't out any more, whatever the Mac says
HELD = 2.0  # s of sound kept while the light comes on, and the oldest ever sent


class State(Enum):
    ASLEEP = 0
    WAKING = 1  # the light has been asked for. Nothing leaves yet
    AWAKE = 2


class Attention:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self.state = State.ASLEEP
        self.why = "start"  # he last went to sleep
        self.slept = 0  # how often. He may sleep and wake again within one tick
        self.since = 0.0  # the end of his name. Nothing from before it may ever leave
        self._lit = 0.0  # when the ears' light was last seen
        self._until = 0.0  # what the Mac's last `stay` bought
        self._speech = 0.0
        self.out = False
        self._out_since = self._moved = 0.0
        self.shut = 0  # how often his eyes had to close, for the same reason as `slept`

    @property
    def looking(self) -> bool:
        """May he use his cameras?"""
        return self.state is State.AWAKE or self.out

    def may_hear(self, taken: float) -> bool:
        """May a sound from then leave, once people can see that he listens?"""
        return self.state is State.AWAKE and taken >= self.since

    def may_see(self, taken: float) -> bool:
        """The same for a picture, or for what else he found around him."""
        return self.may_hear(taken) or self.out and taken >= self._out_since

    def name(self, ended: float) -> None:
        """Someone said his name. Only call this if he could hear and be heard: the
        head, the microphones and the Mac all there."""
        now = self._clock()
        self._speech = now
        self.stay(FIRST)
        if self.state is State.ASLEEP:
            self.state = State.WAKING
            self.since = max(min(ended, now), now - HELD)
            self._lit, self._until = now, now + FIRST  # nothing left from last time

    def stay(self, seconds: float) -> None:
        self._until = max(self._until, self._clock() + min(seconds, STAY))

    def speech(self) -> None:
        self._speech = self._clock()

    def sleep(self, why: str) -> None:
        if self.state is not State.ASLEEP:
            self.state, self.why = State.ASLEEP, why
            self.slept += 1
            self.shut += not self.out

    def wheels(self, may: bool, asked: bool, moving: bool) -> None:
        """`may`: does nothing but his eyes speak against driving? `asked`: has the Mac
        just asked him to move? `moving`: do his wheels turn?"""
        now = self._clock()
        if may and asked and not self.out:
            self.out, self._out_since, self._moved = True, now, now
        if moving:
            self._moved = now
        if not may or now - self._moved >= STANDS:
            self._come_in()

    def _come_in(self) -> None:
        if self.out:
            self.out = False
            self.shut += self.state is not State.AWAKE

    def rest(self, why: str) -> None:
        """Asleep, and not out either."""
        self._come_in()
        self.sleep(why)

    def tick(self, lit: bool) -> None:
        """`lit`: is the ears' light confirmed at this moment?"""
        now = self._clock()
        if lit:
            self._lit = now
            if self.state is State.WAKING:
                self.state = State.AWAKE
        if now - self._lit > LIGHT:
            self.sleep("light")
        elif self.state is State.AWAKE and now >= self._until:
            self.sleep("mac quiet")
        elif self.state is State.AWAKE and now - self._speech >= QUIET:
            self.sleep("nobody speaking")
