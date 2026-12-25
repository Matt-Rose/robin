"""Serial ports that aren't always there."""

from collections.abc import Callable
from typing import Protocol


class Closable(Protocol):
    def read(self, size: int, /) -> bytes: ...
    def write(self, data: bytes, /) -> object: ...
    def close(self) -> None: ...


class ComesAndGoes:
    """The safety Pico is its own USB port, so the port vanishes whenever the Pico is
    held in reset, and comes back once it has started. Until then this hears nothing,
    and whoever is waiting for the Pico gives up in their own time."""

    AGAIN = 0.2  # s between tries

    def __init__(
        self, open: Callable[[], Closable], clock: Callable[[], float]
    ) -> None:
        self._open, self._clock = open, clock
        self._port: Closable | None = None
        self._tried = -1e9

    def _there(self) -> Closable | None:
        if self._port is None and self._clock() - self._tried >= self.AGAIN:
            self._tried = self._clock()
            try:
                self._port = self._open()
            except OSError:
                pass
        return self._port

    def _lost(self) -> None:
        port, self._port = self._port, None
        try:
            if port is not None:
                port.close()
        except OSError:
            pass

    def read(self, size: int, /) -> bytes:
        try:
            return port.read(size) if (port := self._there()) else b""
        except OSError:
            self._lost()
            return b""

    def write(self, data: bytes, /) -> None:
        try:
            if port := self._there():
                port.write(data)
        except OSError:
            self._lost()


class Nothing:
    """For a test that doesn't need whatever would be on this port."""

    def read(self, size: int, /) -> bytes:
        return b""

    def write(self, data: bytes, /) -> None:
        pass
