"""Joins the parts: one loop, every 10 ms, that makes every decision.

The devices are handed in, so that the simulator can use the same program. The real
ones, the face and the neck come with work orders 21, 23 and 24.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol as Interface

from robin.body.attention import Attention, State
from robin.body.gate import Deadman, Dial, Gate, Picture
from robin.body.wire import (
    Asleep,
    Eye,
    Eyes,
    NoStill,
    Open,
    Sleep,
    Sound,
    Stay,
    Still,
    Trouble,
    Woken,
)
from robin.head_link import Command, HeadLink, Sign

TICK = 0.01  # s
COMMAND = 0.04  # s between commands to the head
REOPEN = 0.5  # s between tries to find the head again
STILL = 10.0  # s from asking for a still to giving up


@dataclass(frozen=True)
class Heard:
    sound: list[Sound] = field(default_factory=list[Sound])
    speech: bool = False  # is somebody speaking? The sound chip's own opinion
    name: float | None = None  # when somebody finished saying his name
    direction: float | None = None  # where that came from
    score: float = 0


class Microphones(Interface):
    def read(self) -> Heard | None: ...  # None: they've gone


class Cameras(Interface):
    def watch(self, eye: Eye | None, /) -> None: ...  # the others are closed
    def still(self, eye: Eye, /) -> None: ...
    def read(self) -> list[Picture]: ...
    def missing(self) -> set[Eye]: ...


class Body:
    def __init__(
        self,
        name: str,
        program: str,
        open_head: Callable[[], HeadLink],
        microphones: Microphones,
        cameras: Cameras,
        dial: Dial,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clock = clock
        self._open_head = open_head
        self._microphones = microphones
        self._cameras = cameras
        self._link: HeadLink | None = None
        self._reopen_at = 0.0
        self._command_at = 0.0
        self._asked = Sign(0)
        self.attention = Attention(clock)
        self.gate = Gate(name, program, self.attention, self.showing, dial, clock)
        self._video: Eye | None = None
        self._still: Eye | None = None
        self._still_at = 0.0
        self._still_taking = self._still_offered = False
        self._heard = Heard()  # the last time that somebody said his name
        self._told = (State.ASLEEP, Sign(0), dict[str, str]())
        self._was_connected = False

    def showing(self, signs: Sign) -> bool:
        """Can people see all of these lights, at this moment?"""
        return self._link is not None and self._link.confirmed(signs)

    def tick(self) -> None:
        now = self._clock()
        self._hear_the_head(now)
        for m in self.gate.receive():
            self._obey(m, now)
        troubles = self._listen()
        if not self.gate.connected:
            self.attention.sleep("the Mac has gone")
        if self._link is None:
            self.attention.sleep("head")
            troubles["head"] = "no answer"
        self.attention.tick(self.showing(Sign.EARS))
        self._look(now, troubles)
        self._tell(troubles)
        self.gate.flush()
        self._command(now)

    # ---- the head ----

    def _hear_the_head(self, now: float) -> None:
        try:
            if self._link is None and now >= self._reopen_at:
                self._reopen_at = now + REOPEN
                self._link = self._open_head()
            if self._link:
                self._link.poll()
        except OSError:  # serial's errors are OSErrors
            self._link = None

    def _signs(self) -> Sign:
        signs = self.gate.holding
        if self.attention.state is not State.ASLEEP:
            signs |= Sign.EARS
        if self._video:
            signs |= Sign.EYES
        if self._still:
            signs |= _still_sign(self._still)
        return signs

    def _command(self, now: float) -> None:
        signs = self._signs()
        if self._link is None or now < self._command_at and signs == self._asked:
            return
        self._command_at, self._asked = now + COMMAND, signs
        try:
            self._link.send(Command(signs=signs))
        except OSError:
            self._link = None
            self._reopen_at = now + REOPEN

    # ---- ears and eyes ----

    def _listen(self) -> dict[str, str]:
        heard = self._microphones.read()
        if heard is None:
            self.attention.sleep("microphones")
            return {"microphones": "gone"}
        if heard.name is not None and self.gate.connected and self._link:
            self._heard = heard
            self.attention.name(heard.name)
        if heard.speech:
            self.attention.speech()
        if self.attention.state is not State.ASLEEP:
            for piece in heard.sound:
                self.gate.offer(piece)
        return {}

    def _obey(self, m: Stay | Sleep | Eyes | Still, now: float) -> None:
        awake = self.attention.state is State.AWAKE
        match m:
            case Stay():
                self.attention.stay(m.seconds)
            case Sleep():
                self.attention.sleep("the Mac said so")
            case Eyes():
                self._video = m.eye  # _look() closes it again if he isn't awake
            case Still():
                if not awake or self._still:
                    why = "another is being taken" if awake else "asleep"
                    self.gate.tell(NoStill(m.eye, why))
                else:
                    self._still, self._still_at = m.eye, now
                    self._still_taking = self._still_offered = False

    def _look(self, now: float, troubles: dict[str, str]) -> None:
        missing = self._cameras.missing()
        troubles.update({f"{eye} eye": "gone" for eye in missing})
        awake = self.attention.state is State.AWAKE
        if not awake or self._video in missing:
            self._video = None
        if self._video is None:
            self.gate.give_up(Sign.EYES)
        watching = self._video if self.showing(Sign.EYES) else None
        self._cameras.watch(watching)
        if self._still:
            self._take(self._still, now, awake, missing)
        for p in self._cameras.read():
            if p.still and p.eye is self._still and not self._still_offered:
                self._still_offered = True
                self.gate.offer(p)
            elif not p.still and p.eye is watching:
                self.gate.offer(p)

    def _take(self, eye: Eye, now: float, awake: bool, missing: set[Eye]) -> None:
        sign = _still_sign(eye)
        why = ""
        if not awake:
            why = "asleep"
        elif eye in missing:
            why = "that camera has gone"
        elif now - self._still_at > STILL:
            why = "it took too long"
        elif self._still_offered:
            if not self.gate.busy(sign):
                self._still = None
        elif not self._still_taking and self.showing(sign):
            self._still_taking = True
            self._cameras.still(eye)
        if why:
            self._still = None
            self.gate.give_up(sign)
            self.gate.tell(NoStill(eye, why))

    # ---- what the Mac is told ----

    def _tell(self, troubles: dict[str, str]) -> None:
        state, signs, told = self._told
        connected = self.gate.connected
        if connected and not self._was_connected:
            state, signs, told = State.ASLEEP, Sign(0), {}
        self._was_connected = connected
        if not connected:
            return
        now = self.attention.state
        if now is State.AWAKE and state is not State.AWAKE:
            self.gate.tell(Woken(self._heard.direction, self._heard.score))
        if now is not State.AWAKE and state is State.AWAKE:
            self.gate.tell(Asleep(self.attention.why))
        showing = Sign(0)
        for s in Sign:
            if self.showing(s):
                showing |= s
        if showing != signs:
            self.gate.tell(Open(int(showing)))
        for part in troubles.keys() | told.keys():
            if (why := troubles.get(part, "")) != told.get(part, ""):
                self.gate.tell(Trouble(part, why))
        self._told = now, showing, troubles


def _still_sign(eye: Eye) -> Sign:
    return Sign.STILL_LEFT if eye is Eye.LEFT else Sign.STILL_RIGHT


def run(body: Body, going: Callable[[], bool] = lambda: True) -> None:
    """The loop. It never waits for a device: threads do that."""
    deadman = Deadman(body.gate)
    deadman.start()
    try:
        while going():
            start = time.monotonic()
            body.tick()
            time.sleep(max(0, start + TICK - time.monotonic()))
    finally:
        deadman.stop()
