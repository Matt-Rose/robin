"""Switching himself off, before his battery does it for him. No I/O.

First he says goodbye: the Mac's words, or a recording from his card if he can't reach
it. Then he sleeps, his head goes limp, and the Pi shuts down. Plugged in before that,
he stays. Design: body/README.md, "His battery".
"""

import math
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Protocol as Interface

from robin.body.wire import VOICE_RATE

BEGIN = 8.0  # s for the Mac to begin to say something. At night it may choose not to
QUIET = 1.5  # s without a sound, and he has finished
MOST = 20.0  # s for all of it
LIMP = 5.0  # s for the head to let go


class Power(Interface):
    def off(self) -> None: ...  # the Pi shuts down. May be asked more than once


class NoPower:
    """Where there's nothing to switch off, such as on a Mac."""

    def off(self) -> None:
        pass


class PowerFile:
    """The real one. He has no right to shut the Pi down, only to ask: systemd watches
    for this file, and does that and nothing else (robin-off.path)."""

    def __init__(self, file: Path = Path("/run/robin/off")) -> None:
        self._file = file

    def off(self) -> None:
        try:
            self._file.touch()
        except OSError:
            pass  # it's asked again


def recording(file: Path) -> bytes:
    """A line of his for when the Mac can't be reached. b"": there's none that can be
    played, and he says nothing."""
    try:
        with wave.open(str(file)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (
                1,
                2,
                VOICE_RATE,
            ):
                return b""
            return w.readframes(w.getnframes())
    except OSError, EOFError, wave.Error:
        return b""


class Goodbye:
    def __init__(self, power: Power, clock: Callable[[], float]) -> None:
        self._power, self._clock = power, clock
        self._since = self._gone_at = math.inf
        self._talked_at = -math.inf
        self._said = 0  # sentences before this began
        self._recorded = False
        self.over = False  # he has said it, and sleeps from here on

    def tick(
        self,
        due: bool,
        connected: bool,
        talking: bool,
        said: int,
        limp: bool,
        busy: bool,
        play: Callable[[], object],
    ) -> None:
        """`said`: how many sentences he has begun, ever. `busy`: his card is being
        written to. `play` says the recording, if there is one."""
        now = self._clock()
        if not due:
            self._since = self._gone_at = math.inf
            self._recorded = self.over = False
            return
        if self._since == math.inf:
            self._since, self._said = now, said
        if talking:
            self._talked_at = now
        if not (connected or self._recorded) and said == self._said:
            self._recorded = True
            if play():
                self._talked_at = now
        # He may have been in the middle of something else. So the Mac always has its
        # time to begin.
        waited = now - self._since
        quiet = now - self._talked_at >= QUIET
        if quiet and (self._recorded or waited >= BEGIN) or waited >= MOST:
            self.over = True
        if not self.over:
            return
        self._gone_at = min(self._gone_at, now)
        if (limp or now - self._gone_at >= LIMP) and not busy:
            self._power.off()
