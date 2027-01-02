"""Where the head should be, and what to do when someone moves it. No I/O.

Design: body/README.md, "The neck". The board eases every movement, limits it, and
lets go when someone takes hold (head-controller/README.md, "Starting, stopping and
trouble").
After that no joint follows the Pi until it acknowledges.

**He never pushes back towards where he was going before,** because by the time he
acknowledges there's no target left: with none, the speed is 0, and the head stays
wherever the board takes hold of it.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

from robin.body.wire import Three
from robin.head_link import Cause, Joint, Status

STILL = 2.0  # s without movement, after someone has moved his head
MOVED = 1.0  # degrees. Less than this isn't movement
TRIES = (5.0, 30.0, 120.0)  # s: how long to wait before each, after a fault
WELL = 60.0  # s without a fault, and the tries start again
HOLD = 600.0  # s to hold the head up after he falls asleep...
AWAY = 60.0  # ...unless the Mac has been gone for this long

BY_HAND = (
    Cause.HELD_NOD
    | Cause.HELD_ROLL
    | Cause.HELD_TURN
    | Cause.ASTRAY_NOD
    | Cause.ASTRAY_ROLL
    | Cause.ASTRAY_TURN
)
SILENT = Cause.SILENT_NOD | Cause.SILENT_ROLL | Cause.SILENT_TURN
NOWHERE: Three = (0, 0, 0)


def _limit(x: Three, most: float) -> Three:
    """The board has limits of its own. This is so that any number can be sent."""
    a, b, c = (max(-most, min(most, v)) for v in x)
    return a, b, c


@dataclass(frozen=True)
class Order:
    """The neck's part of a command."""

    hold: bool = False
    rest: bool = False
    ack: int = 0
    angle: Three = NOWHERE
    speed: Three = NOWHERE


class Neck:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._target: tuple[Three, Three] | None = None  # angles and speeds
        self._awake_at = self._mac_at = clock()
        self._hold = False
        self._off = False  # an adult has turned him off
        self._event = self._ack = 0
        self._uptime = 0
        self._still_at: tuple[float, ...] = NOWHERE  # where it last moved to, and when
        self._still_since = clock()
        self._tries = 0
        self._try_at: float | None = None  # when the next is due, while it's unwell
        self._once_more = False  # he has had his extra try
        self._ill_at = -WELL
        self.moved = False  # by hand, and he hasn't settled again yet

    def woken(self) -> None:
        """Someone wants him, so a fault gets its tries again. It isn't mended yet."""
        self._tries, self._once_more = 0, False
        self._try_at = None

    def turned_off(self) -> None:
        """Without power his head would drop. So it goes to rest before somebody uses
        the switch, and not only after HOLD."""
        self._off = True

    def called(self) -> None:
        """Somebody said his name. He isn't awake yet, but he doesn't lie down now."""
        self._off = False

    def move(self, angle: Three, speed: Three) -> None:
        """Ignored while someone has hold of the head, and while it's at rest. The Mac
        may not have known that yet when it asked."""
        if self._hold and not self._event:
            self._target = _limit(angle, 180), _limit(speed, 360)

    def tick(
        self,
        status: Status | None,
        awake: bool,
        mac: bool,
        leaving: bool = False,
        talking: bool = False,
    ) -> Order:
        """`status`: the head's latest, or None if there's been none for a while.
        `leaving`: he's about to switch himself off, so let go now."""
        now = self._clock()
        if awake:
            self._awake_at = now
        if mac:
            self._mac_at = now
        self._off = self._off and not awake
        rest = (
            now - self._awake_at >= HOLD
            or now - self._mac_at >= AWAY
            or leaving
            or self._off
            and not talking  # his goodbye comes first
        )
        if rest:
            self._target = None
        self._hold = awake or self._hold and not rest
        if status:
            self._look(status, now)
        else:
            self._target = None  # anything may happen to a head that nobody hears
        angle, speed = self._target or (NOWHERE, NOWHERE)
        return Order(self._hold, rest, self._ack, angle, speed)

    def _look(self, s: Status, now: float) -> None:
        if s.uptime_ms < self._uptime:
            # It restarted, and may have been moved while it was limp.
            self._target = None
        self._uptime = s.uptime_ms
        moves = (abs(a - b) for a, b in zip(s.angle, self._still_at, strict=True))
        if max(moves) > MOVED:
            self._still_at, self._still_since = s.angle, now
        if s.event != self._event:
            self._event = s.event
            self._still_since = now
            given_up = self._tries >= len(TRIES) and not self._once_more
            if s.causes & SILENT and given_up:
                # One that he had given up on may be answering again. So he tries once
                # more, after the longest wait. Only once: a weak servo may go silent
                # whenever it takes hold, and his head would go on dropping.
                self._tries, self._try_at = len(TRIES) - 1, None
                self._once_more = True
        fault = bool(s.causes & ~BY_HAND)
        self.moved = bool(s.event and s.causes & BY_HAND)
        if s.event:
            self._target = None
        settled = now - self._still_since >= STILL
        # A hand on one joint can be acknowledged whatever is wrong with another.
        may = not fault
        if not fault and Joint.FAULT not in s.joints:
            self._well(now)
        elif self._due(now) and (settled or not fault):
            self._tried(now)
            may = True
        if s.event and settled and may:
            self._ack = s.event

    def _well(self, now: float) -> None:
        self._try_at = None
        if now - self._ill_at >= WELL:
            self._tries, self._once_more = 0, False

    def _due(self, now: float) -> bool:
        """After a fault: is it time to try again? A joint that's silent has nothing to
        acknowledge until it answers, and its tries pass all the same."""
        self._ill_at = now
        if self._try_at is None:
            self._try_at = now + TRIES[min(self._tries, len(TRIES) - 1)]
        if now < self._try_at:
            return False
        return self._tries < len(TRIES)

    def _tried(self, now: float) -> None:
        self._tries += 1
        # After the last, only long enough to see whether it helped.
        self._try_at = now + (*TRIES, STILL)[self._tries]
