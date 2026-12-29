"""A pretend speaker for him. It needs no compiler, unlike body_sim.py."""

from collections.abc import Callable

from robin.body.wire import VOICE_RATE


class SimSpeaker:
    """Plays what it's given at the right pace. People hear it `late` seconds later."""

    def __init__(self, clock: Callable[[], float], late: float = 0.04) -> None:
        self._clock = clock
        self._late = late
        self.here = True
        self.heard = b""  # all that it was ever given, less what was stopped
        self._runs: list[tuple[float, int]] = []  # when each unbroken part begins

    def play(self, data: bytes, /) -> None:
        now = self._clock()
        start = now + self._late
        if self._runs and self._end() > start:
            at, n = self._runs.pop()
            self._runs.append((at, n + len(data) // 2))
        else:
            self._runs.append((start, len(data) // 2))
        self.heard += data

    def _end(self) -> float:
        at, n = self._runs[-1]
        return at + n / VOICE_RATE

    def _count(self) -> int:
        since = [(self._clock() - at, n) for at, n in self._runs]
        return sum(min(max(round(s * VOICE_RATE), 0), n) for s, n in since)

    def played(self) -> int | None:
        return self._count() if self.here else None

    def stop(self) -> None:
        unheard = sum(n for _, n in self._runs) - self._count()
        self.heard = self.heard[: len(self.heard) - 2 * unheard]
        self._runs.clear()
