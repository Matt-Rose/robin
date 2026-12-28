"""Records one stop on the floor, or him standing still, for bench/README.md's "Braking
on the floor". It runs on the Pi, once for each, while robin-drive is stopped, and
prints the recording: nothing is written there. The Mac starts it, and keeps what it
prints: body/system/braking.py.

    python -m robin.body.braking /etc/robin '{"speed": 250, "floor": "A", ...}' looked
    python -m robin.body.braking /etc/robin nose-up          # or `level`
"""

import json
import select
import sys
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from robin.body.around import GYRO_BAUD, RealWires, fitted, port
from robin.body.gyro import STARTS, Wires
from robin.braking_run import NotReady, Plan, Source, record_still, record_stop
from robin.safety_link import Link

LOW = 0.02  # s that the gyro's reset is held


def awake(
    source: Source,
    wires: Wires,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> None:
    """The gyro is silent if robin-drive never chose its mode, or was stopped."""
    sleep(0.1)
    if source.read(4096):
        return
    wires.set(True)
    sleep(LOW)
    wires.set(False)
    until = clock() + STARTS
    while clock() < until:
        if source.read(4096):
            return
        sleep(LOW)
    raise NotReady("his gyro says nothing")


def attended(sleep: Callable[[float], None], stdin: TextIO) -> Callable[[float], None]:
    """Whoever started this may have gone, or pressed Ctrl-C: then he stops at once."""

    def watched(seconds: float) -> None:
        sleep(seconds)
        if select.select([stdin], [], [], 0)[0] and not stdin.read(1):
            raise NotReady("nobody is there any more")

    return watched


def record(
    what: str,
    looked: bool,
    open_link: Callable[[], Link],
    source: Source,
    wires: Wires,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> str:
    awake(source, wires, clock, sleep)
    if what in ("level", "nose-up"):
        return record_still(source, what == "nose-up", clock, sleep)
    plan = Plan(**json.loads(what))
    return record_stop(open_link(), source, plan, clock, sleep, looked)


def main(folder: Path, what: str, looked: bool) -> int:
    settings = tomllib.loads((folder / "robin.toml").read_text())
    try:
        text = record(
            what,
            looked,
            lambda: Link.open(settings["safety"]),
            port(fitted(folder / "robin.toml").gyro, GYRO_BAUD),
            RealWires(),
            time.monotonic,
            attended(time.sleep, sys.stdin),
        )
    except (NotReady, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    print(text, end="", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2], "looked" in sys.argv[3:]))
