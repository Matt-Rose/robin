"""The head controller's board, as the main loop has it: found, heard and told. If it's
unplugged, it's looked for again. What crosses is in robin/head_link.py."""

import math
from collections.abc import Callable

from robin.head_link import Command, HeadLink, Sign, State, Status

EVERY = 0.04  # s between commands
LISTEN = 0.3  # s to hear what it shows, before it's told anything
REOPEN = 0.5  # s between tries to find it again
SILENT = 1.0  # s without it hearing and answering, and it's as good as gone


class Board:
    def __init__(
        self, find: Callable[[], HeadLink], clock: Callable[[], float]
    ) -> None:
        self._find, self._clock = find, clock
        self._link: HeadLink | None = None
        self.status: Status | None = None  # the last from when it could hear the Pi
        self.heard = clock()  # when that was
        self._look_at = self._found = self._tell_at = -math.inf
        self._asked = Sign(0)

    def listen(self) -> None:
        now = self._clock()
        try:
            if self._link is None and now >= self._look_at:
                self._look_at = now + REOPEN
                self._link, self._found = self._find(), now
            if self._link:
                self._link.poll()
                # A pulled wire is only silence. If it's the other wire, the head
                # answers, but says that it can't hear.
                s = self._link.status
                if s and s is not self.status and s.state is not State.NO_PI:
                    self.status, self.heard = s, now
        except OSError:  # serial's errors are OSErrors
            self._link = None

    @property
    def here(self) -> bool:
        """Is its port open? It may be silent all the same."""
        return self._link is not None

    @property
    def lately(self) -> Status | None:
        """What it last said, unless that's too long ago."""
        return self.status if self._clock() - self.heard <= SILENT else None

    @property
    def answers(self) -> bool:
        return self.here and self._clock() - self.heard <= SILENT

    @property
    def shows(self) -> int | None:
        """What it says that it shows, whoever asked for it. None: it hasn't said."""
        s = self._link.status if self._link else None
        return s.showing if s else None

    @property
    def updating(self) -> bool:
        """Does it show the updating light, because this program asked for it?"""
        return self._link is not None and self._link.updating

    @property
    def sure(self) -> bool:
        """May its angles be used to say where a camera points?"""
        return self._link is not None and self._link.direction is not None

    def showing(self, signs: Sign) -> bool:
        """Can people see all of these lights, at this moment?"""
        return self._link is not None and self._link.confirmed(signs)

    def due(self, signs: Sign) -> bool:
        """Is it time for a command? A change of signs doesn't wait."""
        now = self._clock()
        if self._link is None or now < self._tell_at and signs == self._asked:
            return False
        # It may still show the updating light from before a restart
        return self.shows is not None or now >= self._found + LISTEN

    def tell(self, c: Command) -> None:
        now = self._clock()
        self._tell_at, self._asked = now + EVERY, c.signs
        try:
            if self._link:
                self._link.send(c)
        except OSError:
            self._link = None
            self._look_at = now + REOPEN
