"""Records what his lidar sees while he stands still, for "How far out is his lidar?" in
body/README.md. It runs on the Pi, once for each place, while both of his programs are
stopped, and prints the turns: nothing is written there. No wheel turns. The Mac starts
it, and keeps what it prints: body/system/lidar_wall.py.

    python -m robin.body.wall_look /etc/robin 30
"""

import json
import sys
import time
import tomllib
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from robin.body.around import fitted, real
from robin.body.braking import attended
from robin.body.wired import Real
from robin.braking_run import NotReady
from robin.head_link import HeadLink
from robin.safety_link import Link


def once(
    watched: Callable[[float], None], plain: Callable[[float], None]
) -> Callable[[float], None]:
    """`watched` until it says that nobody is there, and then `plain`: his lidar still
    has to be stopped, and that takes a moment."""
    gone = False

    def sleep(seconds: float) -> None:
        nonlocal gone
        if gone:
            plain(seconds)
            return
        try:
            watched(seconds)
        except NotReady:
            gone = True
            raise

    return sleep


def look(him: Real, seconds: float) -> str:
    try:
        found = him.slices(seconds)
    finally:
        him.rest()
    if not found:
        raise NotReady("his lidar says nothing, or his eyes don't light for it")
    return "".join(json.dumps(asdict(s)) + "\n" for s in found)


def main(folder: Path, seconds: float) -> int:
    settings = tomllib.loads((folder / "robin.toml").read_text())
    his, clock = fitted(folder / "robin.toml"), time.monotonic
    try:
        him = Real(
            Link.open(settings["safety"]),
            real(his, clock),
            HeadLink.open(settings["head"]),
            (bool(his.lidar), his.lidar_front, bool(his.gyro), his.gyro_left),
            clock,
            once(attended(time.sleep, sys.stdin), time.sleep),
        )
        text = look(him, seconds)
    except (NotReady, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    print(text, end="", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), float(sys.argv[2])))
