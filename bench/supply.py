"""The bench supply: a Tenma 72-2540, which is a rebadged Korad KA3005P.

Its replies have a fixed length and no ending, it needs about 80 ms after each command,
and it says nothing when it's told to change something. So everything is read back.
Sources, read 25 Dec 2026: sigrok.org/wiki/Korad_KAxxxxP_series, libsigrok's driver, and
koradctl 0.8.
"""

from collections.abc import Callable
from typing import Protocol

from bench import BenchError

CONSTANT_VOLTAGE = 0x01  # clear: it's holding the current down
# Over-voltage or over-current, or both: it doesn't say which. The sources disagree on
# the bit, and one says that 0x20 is the panel's lock. koradctl's author has this model,
# and found 0x80.
TRIPS = 0x20 | 0x80
OUTPUT = 0x40
GAP = 0.08  # s


class Port(Protocol):
    def read(self, size: int, /) -> bytes: ...
    def write(self, data: bytes, /) -> object: ...


class Supply:
    def __init__(self, port: Port, wait: Callable[[float], None]) -> None:
        self._port = port
        self._wait = wait  # it goes on talking to the bench Pico meanwhile
        self.volts = 0.0  # what it was last set to

    def _tell(self, command: str) -> None:
        self._port.write(command.encode())
        self._wait(GAP)

    def _ask(self, command: str, size: int) -> bytes:
        self._port.read(64)  # one version adds a stray byte to some replies
        self._port.write(command.encode())
        reply = b""
        for _ in range(4):
            self._wait(GAP)
            reply += self._port.read(64)
            if len(reply) >= size:
                return reply[:size]
        raise BenchError(f"the supply didn't answer {command}")

    def _number(self, command: str) -> float:
        reply = self._ask(command, 5)
        try:
            return float(reply)
        except ValueError:
            raise BenchError(f"the supply answered {command} with {reply!r}") from None

    def status(self) -> int:
        return self._ask("STATUS?", 1)[0]

    def set(self, volts: float, amps: float) -> None:
        for name, value, places in (("VSET1", volts, 2), ("ISET1", amps, 3)):
            text = f"{value:0{5}.{places}f}"
            self._tell(f"{name}:{text}")
            if (got := self._number(f"{name}?")) != float(text):
                raise BenchError(f"the supply was told {name} {text} and says {got}")
        self.volts = volts

    def arm_over_voltage(self) -> None:
        """Both trips off, then this one on. A bit that comes on with it proves it."""
        self._tell("OCP0")
        self._tell("OVP0")
        before = self.status()
        self._tell("OVP1")
        if not self.status() & ~before & TRIPS:
            raise BenchError("the supply doesn't show its over-voltage trip coming on")

    def arm_over_current(self) -> None:
        """Only once the reading has settled, or the rush at switch-on sets it off. The
        supply can't confirm it. The current limit holds without it."""
        self._tell("OCP1")

    def disarm_over_current(self) -> None:
        self._tell("OCP0")

    def on(self) -> None:
        self._tell("OUT1")
        if not self.status() & OUTPUT:
            raise BenchError("the supply didn't switch on, or tripped at once")

    def off(self) -> None:
        for _ in range(3):
            try:
                self._tell("OUT0")
                if not self.status() & OUTPUT:
                    return
            except OSError, BenchError:
                continue
        raise BenchError("THE SUPPLY MAY STILL BE ON. Use the hand switch.")

    def reading(self) -> tuple[float, float]:
        return self._number("VOUT1?"), self._number("IOUT1?")
