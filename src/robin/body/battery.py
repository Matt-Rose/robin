"""How flat is he, and what must he stop doing? No I/O, and no order to anybody.

The safety controller reads the battery, and only says so (decisions.md 6). Here that
becomes steps: he asks for a charge, then won't drive, then says goodbye and switches
himself off. Each is judged by the voltage, once he has stood still, and by counting
what flows out and in. Nothing on the Pi remembers the count, so the Mac keeps it.
Design: body/README.md, "His battery".
"""

import math
from collections.abc import Callable
from dataclasses import replace

from robin.body.wire import Charge, Counted, Kept, Step
from robin.safety_link import Battery as Level, Hazard, Status

HOLDS = 7.5  # Ah in a full battery
ASK, STOP = 0.25, 0.10  # of that, by counting. Guesses
OWED = 1.5  # Ah that have to go back in before he drives again
REST = 10.0  # s of standing still before a low voltage is believed
CREEP = 20  # mm/s at a wheel. Slower is standing still
FULL_MV, FULL_MA = 14_200, 400  # full: at least this, and no more than that going in
RESTED_MV = 13_200  # after hours unseen: at least this means that he was charged. Guess
SURE = 60.0  # s that either has to last
BLIND = 600.0  # s without a reading, after which the count means nothing
STEADY = 2.0  # s between readings. Longer, and what went in meanwhile isn't counted
AGAIN = 60.0  # s until the Mac hears the same again, so that what it keeps is recent
STEPS = list(Step)


class Battery:
    def __init__(self, clock: Callable[[], float], out: int = 1) -> None:
        """`out`: 1 if a positive current means out of the battery, or -1. It depends
        on how the sensor was soldered in."""
        self._clock, self._out = clock, out
        self.step = Step.FINE
        self.charging = False
        self._status: Status | None = None
        self._asking = True  # what does the Mac remember?
        self._answer: Kept | None = None  # it, until there's a status to check it by
        self._left: float | None = None  # Ah
        self._used = 0.0  # Ah since the start, to bring an answer up to date
        self._owed = 0.0  # Ah to go in before he may drive
        self._unseen = False  # may he have been charged while nobody was counting?
        self._read_at: float | None = None
        self._moved_at = clock()
        self._pause = False  # low while he was driving. It may only be the driving
        self._full_since = self._high_since = math.inf
        self._told: Charge | None = None
        self._told_at = -math.inf

    @property
    def may_drive(self) -> bool:
        """As far as the battery goes. Ask before arming, and all the while. Not until
        the Mac has said what it remembers: he may owe a charge from before."""
        known = self._status is not None and not self._asking
        return known and not self.charging and not self._pause and not self.low

    @property
    def low(self) -> bool:
        """He has done with driving, until he's charged."""
        return self.step in (Step.PARKED, Step.SLEEP)

    @property
    def leaving(self) -> bool:
        return self.step is Step.SLEEP

    def hear(self, m: Counted) -> None:
        if self._asking:
            self._asking = False
            self._answer = m.kept

    def tick(self, status: Status | None) -> None:
        """`status`: the last that the safety controller said, or None if it never has.
        Until it says something new, nothing here changes."""
        if status is None or status is self._status:
            return
        now = self._clock()
        self._status = status
        if self._answer:
            self._remember(self._answer, status)
            self._answer = None
        plugged = Hazard.CHARGER in status.hazards
        if plugged or self.charging or _moving(status):
            self._moved_at = now
        self.charging = plugged
        level = status.battery
        if level is not Level.UNKNOWN:
            if self._read_at is not None:
                self._count(status, now - self._read_at)
            self._read_at = now
        self._look_for_a_charge(status, now)
        if plugged:
            self._pause = False
            self.step = Step.PARKED if self._owed > 0 else Step.FINE
            return
        self._judge(level, now)

    # ---- counting ----

    def _count(self, s: Status, passed: float) -> None:
        if passed > BLIND:
            self._left, self._unseen = None, True
            return
        out = self._out * s.battery_ma / 1000 * passed / 3600
        if out < 0 and passed > STEADY:
            return
        self._used += out
        if self._left is not None:
            self._left = min(max(self._left - out, 0), HOLDS)
        if self.charging and out < 0:
            self._owed = max(self._owed + out, 0)

    def _look_for_a_charge(self, s: Status, now: float) -> None:
        known = s.battery is not Level.UNKNOWN
        going_in = -self._out * s.battery_ma
        full = known and self.charging and s.battery_mv >= FULL_MV
        if not full or going_in > FULL_MA:
            self._full_since = math.inf
        else:
            self._full_since = min(self._full_since, now)
        if now - self._full_since >= SURE:
            self._left, self._owed, self._unseen = HOLDS, 0, False
        rested = now - self._moved_at >= REST
        if not (known and self._unseen and rested and s.battery_mv >= RESTED_MV):
            self._high_since = math.inf
        else:
            self._high_since = min(self._high_since, now)
        if now - self._high_since >= SURE:
            self._owed, self._unseen = 0, False
            if self.step is Step.PARKED:
                self.step = Step.FINE

    def _remember(self, kept: Kept, s: Status) -> None:
        """The safety controller only stops when he's switched off or his battery is cut
        off. If it has been on all along, nobody has charged him unseen."""
        since = s.uptime_ms / 1000 - kept.uptime
        if s.boot == kept.boot and 0 <= since <= BLIND:
            if self._left is None and kept.left is not None:
                self._left = min(max(kept.left - self._used, 0), HOLDS)
        else:
            self._unseen = True
        self._owed = max(self._owed, kept.owed)

    # ---- judging ----

    def _judge(self, level: Level, now: float) -> None:
        rested = now - self._moved_at >= REST
        share = 1 if self._left is None else self._left / HOLDS
        new = Step.FINE
        if share < ASK:
            new = Step.ASK
        if share < STOP or self._owed > 0:
            new = Step.PARKED
        if level in (Level.LOW, Level.EMPTY):
            if not rested:
                self._pause = True
            elif level is Level.EMPTY:
                new = Step.SLEEP
            else:
                new = Step.PARKED
        if rested and self._pause:
            self._pause = False
            new = _later(new, Step.ASK)  # it was only the driving, but it's a sign
        self.step = _later(self.step, new)
        if self.low and self._owed <= 0:
            self._owed = OWED

    # ---- what the Mac hears ----

    def news(self) -> Charge | None:
        """Something that the Mac hasn't heard. Call it only while connected."""
        s, now = self._status, self._clock()
        if s is None:
            return None
        left = None if self._left is None else round(self._left / HOLDS, 2)
        kept = Kept(s.boot, s.uptime_ms / 1000, self._left, self._owed)
        m = Charge(self.step, left, self.charging, self._asking, kept)
        same = self._told and replace(self._told, kept=kept) == m
        if same and now < self._told_at + AGAIN:
            return None
        self._told, self._told_at = m, now
        return m

    def called(self) -> None:
        """Another connection. The Mac at its other end may have heard nothing."""
        self._told = None


def _moving(s: Status) -> bool:
    return any(s.applied) or any(abs(v) > CREEP for v in s.measured)


def _later(a: Step, b: Step) -> Step:
    return max(a, b, key=STEPS.index)
