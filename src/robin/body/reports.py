"""What the Mac is told of his wheels and his head, and how often. A change that matters
is told at once, and the rest only now and then. No I/O."""

import math
from collections.abc import Callable
from dataclasses import replace
from enum import IntFlag

from robin.body.board import Board
from robin.body.shape import MM
from robin.body.symptoms import Safety
from robin.body.wire import Pose, Wheels
from robin.safety_link import Hazard, State, Status

ROLLING, STANDING = 0.05, 0.5  # s between two messages about his wheels
POSE = 0.2  # s between two about where his head is, at least
TURNED = 0.5  # degrees. Less isn't worth a message


class WheelReports:
    """Call these only while the Mac is connected, and `afresh` when it isn't."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._told: Wheels | None = None
        self._told_at = -math.inf

    def afresh(self) -> None:
        self._told = None

    def news(self, safety: Safety, waits: str) -> Wheels | None:
        """`waits`: why he may not drive now."""
        s, now = safety.status, self._clock()
        if s is None:
            self._told = None
            return None
        new, old = _wheels(s, safety.at, waits), self._told
        if old and _standing(old) == _standing(new):
            rolling = s.state in (State.ARMING, State.RUN)
            pause = ROLLING if rolling else STANDING
            # Without news from the safety controller there's nothing to tell.
            if new.at == old.at or now < self._told_at + pause:
                return None
        self._told, self._told_at = new, now
        return new


def _wheels(s: Status, at: float, waits: str) -> Wheels:
    stopped = s.state is State.STOPPED
    needs = ""
    if stopped and Hazard.RELAY_LOCKED in s.hazards | s.causes:
        needs = "only switching him off and on clears this"
    elif stopped and s.blocking:
        needs = f"this has to go first: {', '.join(_names(s.blocking))}"
    left, right = s.odometer
    return Wheels(
        at,
        s.state.name.lower(),
        waits,
        s.stop_id if stopped else 0,
        _names(s.causes) if stopped else (),
        needs,
        _names(s.limits),
        (float(s.measured[0]), float(s.measured[1])),
        (left * MM, right * MM),
        s.boot,
        s.clearance_mm,
        s.battery_mv,
    )


def _names(flags: IntFlag) -> tuple[str, ...]:
    return tuple((f.name or "").lower().replace("_", " ") for f in flags)


def _standing(w: Wheels) -> object:
    """What the Mac hears of at once."""
    return w.state, w.waits, w.stop, w.because, w.needs


class PoseReports:
    """Likewise, for his head."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._told: Pose | None = None
        self._told_at = -math.inf

    def afresh(self) -> None:
        self._told = None

    def news(self, board: Board, moved: bool) -> Pose | None:
        """`moved`: has somebody just moved it by hand?"""
        s, now = board.status, self._clock()
        if s is None or not board.here:
            return None
        nod, roll, turn = s.angle
        a, b, c = (j.name.lower() for j in s.joints)
        new = Pose(board.heard, (nod, roll, turn), (a, b, c), board.sure, moved)
        if old := self._told:
            if now < self._told_at + POSE:
                return None
            if replace(new, at=old.at, angle=old.angle) == old:
                by = (abs(x - y) for x, y in zip(new.angle, old.angle, strict=True))
                if max(by) < TURNED:
                    return None
        self._told, self._told_at = new, now
        return new
