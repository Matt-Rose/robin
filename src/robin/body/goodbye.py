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
        self._heard_at = -math.inf  # when he last made a sound, since then
        self._recorded = False
        self.over = False  # he has said it, and sleeps from here on

    def tick(
        self,
        due: bool,
        connected: bool,
        talking: bool,
        limp: bool,
        busy: bool,
        play: Callable[[], bool],
    ) -> None:
        """`busy`: his card is being written to. `play` begins the recording, and is
        False if there's none."""
        now = self._clock()
        if not due:
            self._since = self._gone_at = math.inf
            self._heard_at, self._recorded, self.over = -math.inf, False, False
            return
        self._since = min(self._since, now)
        if talking:
            self._heard_at = now
        spoke = self._heard_at > -math.inf
        if not connected and not spoke and not self._recorded:
            self._recorded = True
            if play():
                self._heard_at = now
                return
            self._heard_at = now - QUIET
        waited = now - self._since
        finished = now - self._heard_at >= QUIET if spoke else waited >= BEGIN
        if finished or waited >= MOST or self._recorded and not spoke:
            self.over = True
        if not self.over:
            return
        self._gone_at = min(self._gone_at, now)
        if (limp or now - self._gone_at >= LIMP) and not busy:
            self._power.off()
