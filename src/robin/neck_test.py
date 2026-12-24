"""Works one neck servo back and forth, for testing the neck joint (work order 12).

    python -m robin.neck_test /dev/cu.usbmodem101 nod --times 500

STAY WITH IT. Ctrl-C makes the servo go limp, so whatever it's holding up will drop.
So does closing this program, or any trouble the board notices by itself. If the board
loses its own power the servo stops but KEEPS HOLDING: cut the servo's power too. See
head-controller/README.md. Nothing starts again until you run this again.

Each run writes a file, one JSON object a line: its settings, the limits the servo
confirmed, every movement, and why it ended.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, TextIO

import serial

KEEP_EVERY = 0.1  # s. The board gives up after 0.5.
BOARD_SILENT = 2.0  # s. It reports twice a second.
ZERO = 2048  # servo steps: the middle of its turn

# The servo's degrees, and seconds one way. These take the head to its own limits: 35
# down and up, 20 to the right and left, 120 each way (HARDWARE.md, "Nod and roll").
JOINTS = {
    "nod": (-52.6, 52.0, 2.0),
    "roll": (-36.2, 38.0, 2.0),
    "turn": (-120, 120, 4.0),
    "centre": (-5, 5, 0.5),  # a loose servo, before anything is screwed to it
}


class Port(Protocol):
    def read(self) -> bytes: ...
    def write(self, data: bytes) -> object: ...


@dataclass(frozen=True)
class Plan:
    """Angles are the servo's own. For nod and roll the head turns less, because an arm
    and a rod come between: HARDWARE.md has the table."""

    joint: str
    low: float
    high: float
    times: int  # there and back
    seconds: float  # one way
    zero: int = ZERO
    servo: int = 1

    def command(self) -> bytes:
        low, high, ms = round(self.low * 100), round(self.high * 100), self.seconds
        numbers = (self.servo, low, high, self.times, round(ms * 1000), self.zero)
        return f"run {' '.join(map(str, numbers))}\n".encode()


@dataclass(frozen=True)
class Result:
    why: str  # "finished", or what stopped it
    sweeps: int  # one way
    limp: bool  # confirmed by the servo. False means: cut its power

    @property
    def ok(self) -> bool:
        return self.why == "finished" and self.limp


def run(
    port: Port,
    plan: Plan,
    record: TextIO,
    wait: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    say: Callable[[str], None] = print,
) -> Result:
    """Start the test and stay with it until the board says that it has ended."""

    def write(kind: str, **what: object) -> None:
        record.write(json.dumps({"kind": kind, **what}) + "\n")
        record.flush()  # so that a crash here loses nothing

    write("start", at=datetime.now(UTC).isoformat(timespec="seconds"), **asdict(plan))
    port.read()  # whatever is left over from before
    port.write(plan.command())
    text = b""
    sweeps = recorded = 0
    ended: Result | None = None
    heard = kept = clock()
    give_up = float("inf")

    while True:
        try:
            now = clock()
            if now - kept >= KEEP_EVERY:
                kept = now
                port.write(b"keep\n")
            text += port.read()
            *lines, text = text.split(b"\n")
            for line in lines:
                heard = now
                match line.decode("ascii", "replace").split():
                    case ["refused", why]:
                        limp = why != "busy"  # busy: still trying to go limp
                        write("end", why=f"refused: {why}", sweeps=0, limp=limp)
                        return Result(f"refused: {why}", 0, limp)
                    case ["limits", *pairs]:
                        write("limits", **numbers(pairs))
                        say(f"The servo confirms its limits: {' '.join(pairs)}")
                    case ["now", angle, ma, mv, hot]:
                        at = int(angle) / 100
                        say(
                            f"\r{at:7.1f} deg {ma:>4} mA {mv} mV {hot} C  {sweeps} done"
                        )
                    case ["sweep", n, start, end, ma, error, short, failed]:
                        sweeps, recorded = int(n), recorded + 1
                        write(
                            "sweep",
                            n=sweeps,
                            start_deg=int(start) / 100,
                            end_deg=int(end) / 100,
                            peak_ma=int(ma),
                            peak_error_deg=int(error) / 100,
                            short_by_deg=int(short) / 100,  # binding shows up here
                            failed_requests=int(failed),
                        )
                    case ["end", why, *pairs]:
                        end = numbers(pairs)
                        limp = bool(end.pop("limp"))
                        lost = end["sweeps"] - recorded
                        write("end", why=why, limp=limp, lost_records=lost, **end)
                        ended = Result(why, end["sweeps"], limp)
                        if limp:
                            return ended
                        if why == "no_answer":
                            say("No servo answered. Check power, wiring, --servo.")
                            return ended
                        say("THE SERVO HASN'T CONFIRMED THAT IT'S LIMP. CUT ITS POWER.")
                        give_up = now + 10
                    case ["limp"] if ended:
                        write("limp")
                        say("It's limp now.")
                        return Result(ended.why, ended.sweeps, True)
                    case _:
                        write("not_understood", line=line.decode("ascii", "replace"))
            if ended and now > give_up:
                return ended
            if now - heard > BOARD_SILENT and not ended:
                raise OSError("nothing heard from the board")
            wait(0.01)
        except KeyboardInterrupt:
            say("\nStopping.")
            port.write(b"stop\n")
        except OSError as trouble:  # includes pyserial's own errors
            say(f"\nLOST THE BOARD: {trouble}.")
            say("The servo may still be holding. CUT THE SERVO'S POWER.")
            write("end", why="lost_board", sweeps=sweeps, limp=False)
            return Result("lost_board", sweeps, False)


def numbers(pairs: list[str]) -> dict[str, int]:
    return {name: int(value) for name, value in (p.split("=") for p in pairs)}


class Usb:
    def __init__(self, port: str) -> None:
        self._port = serial.Serial(port, 115200, timeout=0, write_timeout=0.2)

    def read(self) -> bytes:
        return self._port.read(4096)

    def write(self, data: bytes) -> object:
        return self._port.write(data)


def main() -> int:
    p = argparse.ArgumentParser(description="Work one neck servo back and forth.")
    p.add_argument("port")
    p.add_argument("joint", choices=JOINTS)
    p.add_argument("--times", type=int, help="there and back. Usually 500")
    p.add_argument("--low", type=float, help="degrees at the servo")
    p.add_argument("--high", type=float, help="degrees at the servo")
    p.add_argument("--seconds", type=float, help="one way")
    p.add_argument("--zero", type=int, default=ZERO, help="servo steps, 0 to 4095")
    p.add_argument("--servo", type=int, default=1, help="its ID")
    p.add_argument("--out", type=Path, default=Path("head-controller/runs"))
    a = p.parse_args()
    low, high, seconds = JOINTS[a.joint]
    usual = 1 if a.joint == "centre" else 500
    times = usual if a.times is None else a.times
    plan = Plan(
        a.joint,
        low if a.low is None else a.low,
        high if a.high is None else a.high,
        times,
        seconds if a.seconds is None else a.seconds,
        a.zero,
        a.servo,
    )
    minutes = 2 * plan.times * (plan.seconds + 0.3) / 60
    print(
        f"{plan}\nAbout {minutes:.0f} minutes. Stay with it. Ctrl-C makes it go limp."
    )
    input("Hands clear? Press Enter to start. ")

    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{plan.joint}.jsonl"
    with path.open("x") as record:
        result = run(
            Usb(a.port), plan, record, say=lambda s: print(s, end="", flush=True)
        )
    print(f"\n{result.why} after {result.sweeps} movements. Written to {path}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
