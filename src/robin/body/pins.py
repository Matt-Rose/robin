"""Two of the Pi's own pins, for the gyro, through Linux's own interface to them. The
numbers and layouts are from the kernel's gpio.h. Every fault is an OSError."""

import fcntl
import os
import struct
from pathlib import Path

HEADER = "pinctrl-rp1"  # what a Pi 5 calls the chip that has its 40 pins
MODE, RESET = 17, 27  # HARDWARE.md, "Pi 5 header"

INFO, TAKE, SET = 0x8044B401, 0xC250B407, 0xC010B40F
_OUTPUT, _FIRST_VALUES = 1 << 3, 2
# Which pins and who has them; how: the flags, and their values from the first moment.
_TAKE = struct.Struct("<64I32sQI20xI4xQQ216xII20xi")


def chip(label: str = HEADER) -> int:
    for path in sorted(Path("/dev").glob("gpiochip*")):
        file = os.open(path, os.O_RDWR | os.O_CLOEXEC)
        about = bytearray(68)
        fcntl.ioctl(file, INFO, about)
        if bytes(about[32:64]).rstrip(b"\0") == bytes(label, "ascii"):
            return file
        os.close(file)
    raise OSError(f"there's no {label}")


class Pins:
    """The gyro's `mode` is high from now on, and its `reset` too until it's used."""

    def __init__(self, file: int, mode: int = MODE, reset: int = RESET) -> None:
        """Takes `file`, and closes it."""
        pins = [mode, reset, *[0] * 62]
        ask = bytearray(
            _TAKE.pack(
                *pins,
                b"robin",
                _OUTPUT,
                1,
                _FIRST_VALUES,
                0b11,
                0b11,
                len(pins[:2]),
                0,
                0,
            )
        )
        try:
            fcntl.ioctl(file, TAKE, ask)
        finally:
            os.close(file)
        self._lines: int = _TAKE.unpack(ask)[-1]

    def set(self, reset: bool, /) -> None:
        values = struct.pack("<QQ", 0 if reset else 0b10, 0b10)  # reset is low
        fcntl.ioctl(self._lines, SET, bytearray(values))

    def close(self) -> None:
        os.close(self._lines)
