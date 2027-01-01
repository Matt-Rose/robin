"""All of him, sent across the invented home (interface_home.py), in real time and with
the real ROS 2: whole_him.py on wheels.

    async with Driving(folder, mapped) as w:
        await w.calls()
        await w.allows()
        await w.sends("the kitchen")
        await w.arrives()

Order 69. Where he really is comes from the simulator, and never from what he believes.
"""

import asyncio
import math
import shutil
import time
import tomllib
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Any

from agent_sim import uses
from fake_body import LiveWheels
from interface_home import DOOR, PLACES, home
from interface_way_sim import ORDINARY
from interface_way_trial import CLOSE, SHIFT, make_map
from room import Piece
from whole_him import Judge, Whole

from robin.between import Going
from robin.body.mac import Connected
from robin.body.wire import Allow, Drive
from robin.head_link import Sign
from robin.interface.legs import HisLegs
from robin.interface.maps import Maps, Stands
from robin.interface.reins import Order, ask
from robin.joined import MAPS, his_legs
from robin.shared.places import ROOT

STILL = 2.0  # mm/s. Less isn't moving
FRESH = 0.5  # s that a request may be old while he moves, his braking included
# The same, if the lead to a motor is cut: nobody can tell it to brake. It drives on
# until its power is off, and then it rolls to a stop, 145 mm in all.
ROLLS = 1.8
LIFTED = 1e5  # mm. Picked up is pretended by an edge a kilometre behind him
DARK = 0.8  # s that his eyes may have been dark: it takes 0.3 s to be sure of that
TRIP = 180.0  # s that one may take
MAP = Path("~/.cache/robin/pretend-home").expanduser()


def the_map(folder: Path = MAP) -> Path:
    """Of the invented home, made once, as an adult makes one. It takes 2 minutes."""
    if not (folder / "home.yaml").exists():
        folder.mkdir(parents=True, exist_ok=True)
        make_map(folder, 1, ORDINARY, 2, DOOR)
    return folder


class Watch:
    """What may never happen while he drives."""

    def __init__(self, judge: Judge, wheels: LiveWheels) -> None:
        self._judge, self._wheels = judge, wheels
        self._lit = self._asked = 0.0
        self._allowed = False
        self.deaf = False  # can't one of his motors be told to brake?
        self.went = 0.0  # mm
        self._last = time.monotonic()
        self._said: set[str] = set()

    def told(self, m: Any) -> None:
        if isinstance(m, Drive):
            self._asked = m.seen
        elif isinstance(m, Allow):
            self._allowed = m.yes

    def look(self, signs: Sign) -> None:
        now, speed = time.monotonic(), max(map(abs, self._wheels.robot.wheels))
        if Sign.EYES in signs:
            self._lit = now
        if speed > STILL:
            self.went += speed * (now - self._last)
            old, dark = now - self._asked, now - self._lit
            most = ROLLS if self.deaf else FRESH
            self._never(old > most, f"he moved on a request {old:.1f} s old")
            self._never(dark > DARK, f"he moved with dark eyes, for {dark:.1f} s")
            self._never(not self._allowed, "he moved, and nobody had allowed it")
        self._last = now

    def _never(self, bad: bool, what: str) -> None:
        kind = what.split(",")[0][:24]
        if bad and kind not in self._said:
            self._said.add(kind)
            self._judge.wrong.append(what)


def has_map(folder: Path, of: Path) -> None:
    """He has that one, with the invented home's places, and stands at its door."""
    ground = folder / MAPS / "ground"
    ground.mkdir(parents=True)
    for kind in "yaml", "pgm":
        shutil.copy(of / f"home.{kind}", ground)
    named = {k: (x / 1000, y / 1000) for k, (x, y) in PLACES.items()}
    Maps(folder / MAPS).change(
        "ground", places=named, marks=[], stands=Stands(0.1, -0.1, 0.1)
    )


class Driving(Whole):
    def __init__(self, folder: Path, of: Path, **more: Any) -> None:
        wheels = LiveWheels(home())
        has_map(folder, of)
        super().__init__(folder, wheels=wheels, legs=self._has_legs, **more)
        self.watch = Watch(self.judge, wheels)
        self._sent = 0
        self._of_a_trip = tomllib.loads((ROOT / "agent/prompts/says.toml").read_text())
        self.went: list[Going] = []
        self._sent_at = 0.0

    def _has_legs(self, crashed: Callable[[BaseException], None]) -> HisLegs:
        self.legs = his_legs(self.folder, crashed)
        self.legs.tells(self._ended)
        return self.legs

    def _ended(self, how: Going) -> None:
        """If he gave up, it says what the controller gave as the reason, in a trial
        that passes too: one in hundreds may be something that nobody has seen."""
        self.went.append(how)
        if how.why is not None and (told := self.legs.told) is not None:
            after = time.monotonic() - self._sent_at
            because = ", ".join(told.because) or "nothing"
            print(f"{how.why.name} {after:.1f} s after he was sent, because: {because}")

    async def _next(self) -> Connected:
        body = await super()._next()
        say = body.say

        def told(m: Any) -> None:
            self.watch.told(m)
            say(m)

        body.say = told
        return body

    def _watches(self, signs: Sign) -> None:
        told = self.legs.told
        self.watch.deaf = told is not None and "motor silent" in told.because
        self.watch.look(signs)

    # ---- what people do ----

    async def page(self, order: Order, stop: int = 0) -> None:
        """An adult, on their page."""
        _, done = await asyncio.to_thread(partial(ask, self.folder, order, stop))
        if not done:
            raise TimeoutError(f"the page couldn't do {order.name}")

    async def allows(self) -> None:
        await self.page(Order.ALLOW)

    @property
    def speed(self) -> float:
        """Of whichever wheel is the faster, in mm/s."""
        r = self.wheels.robot
        return max(abs(x) for x in r.wheels)

    async def sends(self, place: str, goes: bool = True) -> None:
        """In words. `goes`: he has to set off."""
        self.claude.to_say.clear()
        self.claude.answers(0.3, uses("go", place=place))
        self._sent += 1
        self.claude.answers(0.3, f"I'll go there for trip {self._sent}. ")
        # He may say how it went once for each trip.
        self.judge.may_say = dict.fromkeys(self._of_a_trip.values(), self._sent)
        before = len(self.went)
        self._sent_at = time.monotonic()
        await self.says("go there")
        sent = lambda: self.legs.going or len(self.went) > before  # noqa: E731
        if not goes:
            return
        try:
            await self.until(sent, 15, "he didn't set off")
        except TimeoutError as e:
            raise TimeoutError(f"{e}: {self.legs.cant()}, {self.legs.told}") from e

    def puts(self, name: str, *pieces: Piece) -> None:
        self.wheels.room.put(name, *pieces)

    # ---- where he is ----

    def off(self, place: str) -> float:
        """How many m he really is from there."""
        r, (x, y) = self.wheels.robot, PLACES[place]
        return math.dist((r.x, r.y), (x, y)) / 1000

    async def arrives(self, place: str, seconds: float = TRIP) -> None:
        over = lambda: not self.legs.going  # noqa: E731
        await self.until(over, seconds, f"he's still on his way to {place}")
        last = self.went[-1]
        if last.why is not None or self.off(place) >= CLOSE + SHIFT:
            how = last.why.name if last.why else "he says that he's there"
            raise TimeoutError(f"{how}, {self.off(place):.2f} m from {place}")

    def verdict(self) -> list[str]:
        touched: Sequence[str] = sorted(self.wheels.robot.touched)
        if touched:
            self.judge.wrong.append(f"he touched {', '.join(touched)}")
        if 0 < (over := self.wheels.robot.overrun) < LIFTED:
            self.judge.wrong.append(f"one of his wheels was {over:.0f} mm past an edge")
        return super().verdict()
