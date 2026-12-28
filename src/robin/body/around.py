"""His lidar and his gyro, in the program that drives him. Design: body/README.md, "What
he senses around him".

They're read there because it keeps a better pace than the main program, so the times
are better, and because the wheels' figures have to go with them. They stop nothing, and
nothing that goes wrong with them may stop that program either.
"""

import math
import termios
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, fields
from pathlib import Path

import serial

from robin.body.gyro import BAUD as GYRO_BAUD, PORT as GYRO_PORT, Turning, Wires
from robin.body.lidar import BAUD as LIDAR_BAUD, PORT as LIDAR_PORT, Lidar
from robin.body.pins import Pins, chip
from robin.body.wire import Around, Devices
from robin.safety_link import Port

REOPEN = 0.5  # s between tries to open a port or the pins


@dataclass(frozen=True)
class Fitted:
    """How his were built in: robin.toml. A path of "" means that he has none."""

    lidar: str = LIDAR_PORT
    gyro: str = GYRO_PORT
    lidar_front: float = 0  # degrees, clockwise from its own 0 to his front
    gyro_left: int = 1  # or -1, if it counts to the right


def fitted(robin_toml: Path) -> Fitted:
    known = {f.name for f in fields(Fitted)}
    settings = tomllib.loads(robin_toml.read_text())
    return Fitted(**{k: v for k, v in settings.items() if k in known})


class Reopened:
    """A port that may not be there, or may go, and is looked for again."""

    def __init__(self, find: Callable[[], Port], clock: Callable[[], float]) -> None:
        self._find, self._clock = find, clock
        self._port: Port | None = None
        self._open_at = -math.inf

    def read(self) -> bytes:
        now = self._clock()
        try:
            if self._port is None and now >= self._open_at:
                self._open_at = now + REOPEN
                self._port = self._find()
            return self._port.read(4096) if self._port else b""
        except OSError:
            self._port = None
            return b""

    def write(self, data: bytes) -> None:
        try:
            if self._port and data:
                self._port.write(data)
        except OSError:
            self._port = None


class RealWires:
    """The Pi's pins, taken when they're first needed."""

    def __init__(self) -> None:
        self._pins: Pins | None = None

    def set(self, reset: bool, /) -> None:
        try:
            self._pins = self._pins or Pins(chip())
            self._pins.set(reset)
        except OSError:
            pass  # the gyro stays silent, and that's told


class Sensors:
    def __init__(
        self,
        clock: Callable[[], float],
        his: Fitted,
        open_lidar: Callable[[], Port],
        open_gyro: Callable[[], Port],
        wires: Wires,
    ) -> None:
        self._lidar = Lidar(clock, his.lidar_front) if his.lidar else None
        self._gyro = Turning(wires, clock, his.gyro_left) if his.gyro else None
        self._lidar_port = Reopened(open_lidar, clock)
        self._gyro_port = Reopened(open_gyro, clock)

    def tick(self, wanted: bool) -> list[Around]:
        """`wanted`: may the lidar turn?"""
        found: list[Around] = []
        if self._lidar:
            say, slices = self._lidar.tick(self._lidar_port.read(), wanted)
            self._lidar_port.write(say)
            found += slices
        if self._gyro:
            found += self._gyro.tick(self._gyro_port.read())
        return found

    @property
    def devices(self) -> Devices:
        return Devices(
            self._lidar.fault if self._lidar else "",
            self._gyro.fault if self._gyro else "",
            self._lidar is not None and self._lidar.turning,
        )


def port(path: str, baud: int) -> Port:
    try:
        return serial.Serial(path, baud, timeout=0, write_timeout=0.05, exclusive=True)
    except termios.error as e:
        raise OSError(*e.args) from e


def real(his: Fitted, clock: Callable[[], float]) -> Sensors:
    return Sensors(
        clock,
        his,
        lambda: port(his.lidar, LIDAR_BAUD),
        lambda: port(his.gyro, GYRO_BAUD),
        RealWires(),
    )
