"""May he drive? Asked afresh in every round of the main loop. drive.py, which has the
wheels, is told the answer every 50 ms, and each answer soon runs out.

This also decides when he's *out*: the Mac may send him off with nobody talking to him,
and then he gets his cameras for it. Design: body/README.md, "Driving" and "When he's
out".
"""

import math
from collections.abc import Callable

from robin.body.attention import Attention
from robin.body.battery import Battery
from robin.body.reins import LASTS
from robin.body.symptoms import Safety
from robin.body.update import Updating
from robin.body.wire import (
    ASLEEP,
    DARK,
    FORBIDDEN,
    LOW,
    Drive,
    Driving,
    Health,
    Permit,
)
from robin.head_link import Sign
from robin.safety_link import State

EVERY = 0.05  # s between two answers. Each lasts LASTS, in case this program dies
MOVING = 5.0  # mm/s. Slower is standing still
CLAUDE = 900.0  # s that what the Mac said of Claude is believed


class Leave:
    def __init__(
        self,
        safety: Safety,
        battery: Battery,
        updating: Updating,
        attention: Attention,
        showing: Callable[[Sign], bool],
        online: Callable[[], bool],
        clock: Callable[[], float],
    ) -> None:
        self._safety, self._battery, self._updating = safety, battery, updating
        self._attention, self._showing = attention, showing
        self._online, self._clock = online, clock
        self.allowed = False  # by an adult
        self.waits = ""  # why he may not drive now. "": he may
        self._asked = False  # has the Mac just asked him to move?
        self._orders: list[Driving] = []  # to pass on, once the answer has gone ahead
        self._claude: Health | None = None
        self._claude_until = 0.0
        self._tell_at = -math.inf

    # ---- what the Mac says ----

    def order(self, m: Driving) -> None:
        self._orders.append(m)
        if isinstance(m, Drive) and (m.speed or m.turn):
            self._asked = 0 <= self._clock() - m.seen <= LASTS

    def good_night(self) -> None:
        """Whatever it asked just before doesn't send him out again."""
        self._asked = False

    def claude(self, health: Health) -> None:
        """For the light on his back."""
        self._claude, self._claude_until = health, self._clock() + CLAUDE

    # ---- in every round ----

    def _against(self) -> str:
        """What speaks against driving, apart from his eyes."""
        if not self._safety.answers:
            return "the safety controller doesn't answer"
        if self._updating.busy:
            return "an update is going in"
        if not self._battery.may_drive:
            return LOW
        return "" if self.allowed else FORBIDDEN

    def _why_not(self) -> str:
        """Why he may not drive. It's asked all the time that he does, too."""
        if why := self._against():
            return why
        if not self._attention.looking:
            return ASLEEP
        return "" if self._showing(Sign.EYES) else DARK

    def go_out(self, reached: bool) -> None:
        """Somebody needn't have talked to him, if the Mac wants him to go somewhere.
        He only gets his cameras for it here. tick() still wants his eyes lit.
        `reached`: are his head and the Mac both there?"""
        asked, self._asked = self._asked, False
        s = self._safety.status
        state = s.state if s else State.STOPPED
        speed = max(map(abs, s.measured)) if s else 0
        self._attention.wheels(
            reached and not self._against(),
            asked=asked and state is not State.STOPPED,
            moving=speed > MOVING,
        )

    def tick(self, mac: bool) -> None:
        """`mac`: is it connected?"""
        now = self._clock()
        was, self.waits = self.waits, self._why_not()
        orders, self._orders = self._orders, []
        link = self._safety.link
        if link is None:
            return
        if now >= self._tell_at or self.waits != was:
            self._tell_at = now + EVERY
            link.say(self._answer(now, mac))
        for m in orders:
            link.say(m)

    def _answer(self, now: float, mac: bool) -> Permit:
        return Permit(
            0 if self.waits else now + LASTS,
            Health.OK if mac or self._online() else Health.DOWN,
            Health.OK if mac else Health.DOWN,
            self._claude if now < self._claude_until else None,
        )
