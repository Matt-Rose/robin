"""Starts him, on the Pi: joins the real devices to the program, and runs it.

    python -m robin.body.start /etc/robin

The folder holds robin.toml, this body's certificate and key, the Mac's certificate,
and the wake word file. `pixi run card` puts them there. Whatever isn't plugged in is
missing, never a reason not to start: he shows it, and looks for it again.
"""

import signal
import sys
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from robin.body.eyes import Eyes
from robin.body.gate import Dialler, Identity
from robin.body.goodbye import PowerFile, recording
from robin.body.health import Linux as Kernel, Pi
from robin.body.main import Body, run
from robin.body.reins import NEWS, ORDERS, Reins, Socket
from robin.body.sound import BOARD, Chip, SoundCard, chip
from robin.body.update import Files
from robin.body.v4l2 import Linux
from robin.body.wake import Ears, LiveKit
from robin.body.wire import Step
from robin.head_link import HeadLink


@dataclass(frozen=True)
class Settings:
    name: str  # which body this is
    program: str  # which version of this program
    mac: str  # the Mac's name on the network
    port: int
    head: str  # the head's serial port
    # The safety controller's, for drive.py. Cards from before order 29 don't name it
    safety: str = "/dev/ttyACM0"
    # Also for drive.py, which says what they mean: around.Fitted
    lidar: str = ""
    gyro: str = ""
    lidar_front: float = 0
    gyro_left: int = 1
    # 1 if a positive current flows out of the battery, or -1. How its sensor was
    # soldered in decides that
    battery_out: int = 1


def settings(folder: Path) -> Settings:
    """Stops with a plain reason if one is missing or misspelt."""
    return Settings(**tomllib.loads((folder / "robin.toml").read_text()))


def online(state: Path = Path("/sys/class/net/wlan0/operstate")) -> bool:
    """Has it joined the Wi-Fi? Whether that's any good is another matter."""
    try:
        return state.read_text().strip() == "up"
    except OSError:
        return False


def main(folder: Path, sounddevice: Any, usb: Any, going: Callable[[], bool]) -> None:
    s = settings(folder)
    me = Identity(folder / f"{s.name}.pem", folder / f"{s.name}.key")
    card = SoundCard(sounddevice, BOARD)
    board = Chip(chip(usb))
    board.start()
    ears = Ears(card, LiveKit(folder / "hello_robin.onnx"), board)
    ears.start()
    eyes = Eyes(Linux())
    dial = Dialler(s.mac, s.port, me, folder / "mac.pem")
    pi = Pi(Kernel())
    pi.start()
    body = Body(
        s.name,
        s.program,
        lambda: HeadLink.open(s.head),
        ears,
        eyes,
        card,
        dial,
        Files(),
        lambda: Reins(Socket(NEWS, ORDERS), time.monotonic),
        power=PowerFile(),
        lines={step: recording(folder / f"{step}.wav") for step in Step},
        battery_out=s.battery_out,
        online=online,
        health=pi.read,
    )
    print(f"{s.name}, program {s.program}, started", flush=True)
    try:
        run(body, going)
    finally:
        for device in (ears, board, eyes, card, pi):
            device.close()


if __name__ == "__main__":
    import sounddevice
    import usb.core

    stopping: list[int] = []
    signal.signal(signal.SIGTERM, lambda number, _: stopping.append(number))
    main(Path(sys.argv[1]), sounddevice, usb.core, lambda: not stopping)
