"""Gives one neck servo its ID and speed, before the head is built (work order 19).

    python -m robin.neck_number /dev/cu.usbmodem101 roll

Connect ONE servo at a time, to the neck test's board. They all leave the factory as
number 1, so two on the wire can't be told apart. The servo stays limp. Running this
twice does no harm, and if the power goes halfway, run it again.
"""

import argparse
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass

from robin.neck_test import Port, Usb

IDS = {"nod": 1, "roll": 2, "turn": 3}
BAUD = 115200
TOO_LONG = 20.0  # s. It asks 253 IDs at two speeds, which takes about 6
WHY = {
    "none": "No servo answered. Check its power and wiring.",
    "several": "More than one servo answered. Connect one at a time.",
    "garbled": "The answers were garbled. Is there more than one servo? If not, "
    "check the wiring.",
    "wrong_servo": "That isn't an XL330-M288-T.",
    "wont_go_limp": "It won't switch its torque off. Turn its power off and on.",
    "wont_change": "It didn't take the new number. Try again.",
    "busy": "The board is still busy. Try again in a moment.",
}


@dataclass(frozen=True)
class Numbered:
    ok: bool
    why: str  # "ok", or what's wrong
    was: int = -1  # the ID it had, -1 if none was found
    baud: int = 0  # the speed it had


def number(
    port: Port,
    servo: int,
    wait: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Numbered:
    port.read()  # whatever is left over from before
    port.write(f"number {servo}\n".encode())
    text = b""
    start = clock()
    while clock() - start < TOO_LONG:
        text += port.read()
        *lines, text = text.split(b"\n")
        for line in lines:
            match line.decode("ascii", "replace").split():
                case ["refused", why]:
                    return Numbered(False, why)
                case ["numbered", why, was, baud]:
                    old = int(was.removeprefix("was=")), int(baud.removeprefix("baud="))
                    return Numbered(why == "ok", why, *old)
                case _:
                    pass
        wait(0.01)
    return Numbered(False, "silent")


def main() -> int:
    p = argparse.ArgumentParser(description="Give one neck servo its ID and speed.")
    p.add_argument("port")
    p.add_argument("joint", choices=IDS)
    a = p.parse_args()
    servo = IDS[a.joint]
    print("One servo only. This takes about 6 seconds, and nothing moves.")
    done = number(Usb(a.port), servo)
    if not done.ok:
        print(WHY.get(done.why, f"The board said nothing useful: {done.why}."))
        return 1
    print(f"Found number {done.was} at {done.baud} baud.")
    print(f"It's now number {servo} at {BAUD} baud. Label it {a.joint!r}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
