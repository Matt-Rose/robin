"""His gyro, a BNO085 in serial mode: it sends how he's turned and tilted by itself, a
hundred times a second. No ports, no files.

Two of its wires choose the mode, as it starts: `mode` has to be high, and then `reset`
goes low for a moment. Its heading starts afresh with that, so it's done only when it
says nothing. What it sends is read by braking_run.py, which needed it first.
"""

from collections.abc import Callable
from typing import Protocol as Interface

from robin.body.lidar import Steady
from robin.body.wire import Gyro
from robin.braking_run import Readings

PORT = "/dev/ttyAMA3"  # UART3. A guess, until there's a Pi
BAUD = 115200
EACH = 0.01  # s (maker)
STARTS = 2.0  # s for it to say something after a reset (guess)
SILENT = 0.5  # s without a good reading, once they come
LATE = 0.06  # s. After longer than this without one, the times are found anew


class Wires(Interface):
    def set(self, reset: bool, /) -> None: ...  # `mode` is high as soon as they exist


class Turning:
    """Give it whatever has come, at every tick."""

    def __init__(self, wires: Wires, clock: Callable[[], float], left: int = 1) -> None:
        """`left`: -1 if it counts to the right."""
        self._wires, self._clock, self._left = wires, clock, left
        self._readings = Readings()
        self._steady = Steady(EACH)
        self._number: int | None = None  # the last one's
        self._last = 0.0  # when that came
        self._resetting = False
        self._until = clock() + SILENT  # when it has been silent for too long
        self._tried = False  # to reset it, since it last said something
        self.fault = ""

    def tick(self, came: bytes) -> list[Gyro]:
        now = self._clock()
        if self._resetting:
            self._resetting = False
            self._wires.set(False)
        new = self._readings.feed(came)
        found: list[Gyro] = []
        for i, r in enumerate(new):
            after = 1 if self._number is None else (r.number - self._number) % 256
            if self._number is None or now - self._last > LATE or not after:
                self._steady.begin()
            self._number, self._last = r.number, now
            # Those that came together were sent one after another.
            at = self._steady.at(now - (len(new) - 1 - i) * EACH, max(after, 1))
            degrees = self._left * r.yaw / 100, r.pitch / 100, r.roll / 100
            found.append(Gyro(at, *degrees, r.x / 1000, r.y / 1000, r.z / 1000))
        if found:
            self.fault, self._tried, self._until = "", False, now + SILENT
        elif now >= self._until:
            if self._tried:
                self.fault = "silent"
            self._number, self._tried = None, True
            self._wires.set(True)
            self._resetting, self._until = True, now + STARTS
        return found
