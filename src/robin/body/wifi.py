"""Where in a home is his Wi-Fi good enough? On the Mac, never on the Pi.

    pixi run wifi FOLDER

It takes the Mac's place, so nothing else may be answering him meanwhile. Somebody
carries him from place to place, or only a Pi with a battery, and names each one here.
FOLDER is private: the names of rooms never go in this repository.

He's told to move many times a second, and each request counts for only 0.28 s. So the
slowest answers decide whether he can drive in a place, and not the usual ones. They're
timed while as much is sent as his video would. How to use it: body/README.md, "Where is
his Wi-Fi good enough?".
"""

import argparse
import asyncio
import json
import time
import tomllib
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from robin.body.by_hand import HOME
from robin.body.gate import ROOM, Identity
from robin.body.mac import Connected, Mac
from robin.body.wire import MORE, Channel, Ping, Pong
from robin.shared.places import ROOT

TRIPS = 200
EVERY = 0.05  # s between two. He's told to move about as often
LATE = 0.15  # s. Slower than this is late
FEW = 6  # of TRIPS that may be late: 3 in a hundred
GIVE_UP = 3.0  # s for the last ones to come
VIDEO = 25.0  # Mbit/s that ten full pictures a second take. Guess: body/README.md
PICTURES = 10
FILL = ROOM[Channel.PICTURES] // MORE  # on their way at once, as with his video


@dataclass(frozen=True)
class Place:
    name: str
    signal: int | None  # dBm, the weakest. None: the Pi can't tell
    slowest: float | None  # s. None: it never came
    late: int  # of TRIPS
    mbit: float  # a second, from him to here
    gone: str  # why the connection ended meanwhile, or ""

    @property
    def drive(self) -> bool:
        return not self.gone and self.late <= FEW

    @property
    def pictures(self) -> int:
        """A second, of those that he'd send."""
        return min(PICTURES, int(PICTURES * self.mbit / VIDEO))

    def __str__(self) -> str:
        signal = "unknown" if self.signal is None else f"{self.signal} dBm"
        slowest = "never came" if self.slowest is None else f"{self.slowest:.2f} s"
        found = (
            f"{self.name}: drive here: {'yes' if self.drive else 'NO'}. Signal"
            f" {signal}, slowest answer {slowest}, {self.late} of {TRIPS} late,"
            f" {self.pictures} of {PICTURES} pictures a second ({self.mbit:.0f} Mbit/s)"
        )
        return found + (f". The connection broke: {self.gone}" if self.gone else "")


class Meter:
    """Times one body's connection. Give it every event that comes."""

    def __init__(self, body: Connected, clock: Callable[[], float]) -> None:
        self._body, self._clock = body, clock
        self._number = 0
        self._asked: dict[int, float] = {}  # when, of those that aren't back
        self._took: list[float] = []
        self._signals: list[int] = []
        self._bytes = 0
        self._filling = False

    def hear(self, event: object) -> None:
        if not isinstance(event, Pong):
            return
        if event.signal is not None:
            self._signals.append(event.signal)
        if event.more:
            self._bytes += len(event.more)
            if self._filling:
                self._fill()
        elif (asked := self._asked.pop(event.number, None)) is not None:
            self._took.append(self._clock() - asked)

    def _fill(self) -> None:
        self._body.ping(Ping(0, MORE), Channel.PICTURES)

    async def measure(
        self, name: str, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    ) -> Place:
        self._asked, self._took, self._signals, self._bytes = {}, [], [], 0
        began, self._filling = self._clock(), True
        for _ in range(FILL):
            self._fill()
        for _ in range(TRIPS):
            if self._body.gone:
                break
            self._number += 1
            self._asked[self._number] = self._clock()
            self._body.ping(Ping(self._number), Channel.TALK)
            await sleep(EVERY)
        mbit = 8e-6 * self._bytes / max(self._clock() - began, EVERY)
        self._filling = False
        end = self._clock() + GIVE_UP
        while self._asked and not self._body.gone and self._clock() < end:
            await sleep(EVERY)
        missing = TRIPS - len(self._took)
        return Place(
            name,
            min(self._signals, default=None),
            None if missing else max(self._took),
            sum(t > LATE for t in self._took) + missing,
            mbit,
            self._body.gone,
        )


async def walk(
    mac: Mac,
    ask: Callable[[], Awaitable[str]],
    tell: Callable[[str], None],
    file: Path,
    clock: Callable[[], float] = time.monotonic,
) -> list[Place]:
    """Until an empty name. Each result is in the file before the next is asked for."""
    found: list[Place] = []
    while True:
        tell("Waiting for him to call.")
        body = await mac.next()
        meter = Meter(body, clock)

        async def listen(body: Connected = body, meter: Meter = meter) -> None:
            async for event in body:
                meter.hear(event)

        listening = asyncio.create_task(listen())
        try:
            while not body.gone:
                name = (await ask()).strip()
                if not name:
                    return found
                if body.gone:
                    tell("The connection broke meanwhile. Name it again.")
                    break
                tell("Leave him where he is for 10 seconds.")
                place = await meter.measure(name)
                found.append(place)
                with file.open("a") as f:
                    at = f"{datetime.now(UTC):%Y-%m-%d %H:%M}"
                    line = {"at": at, **asdict(place), "drive": place.drive}
                    f.write(json.dumps(line) + "\n")
                tell(str(place))
        finally:
            listening.cancel()


def private(folder: Path) -> Path:
    if folder.resolve().is_relative_to(ROOT):
        raise SystemExit("The names of rooms never go in this repository.")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


async def main(keys: Path, port: int | None, into: Path) -> None:
    settings = {"name": "robin-1", "port": 4747}
    if (keys / "robin.toml").exists():
        settings |= tomllib.loads((keys / "robin.toml").read_text())
    name = str(settings["name"])
    me = Identity(keys / "mac.pem", keys / "mac.key")

    async def ask() -> str:
        return await asyncio.to_thread(
            input, "\nWhere is he now? Name it and press Enter, or only Enter to stop: "
        )

    async with Mac(
        me, {name: keys / f"{name}.pem"}, port or int(settings["port"])
    ) as m:
        found = await walk(m, ask, print, into / "wifi.jsonl")
    if bad := [p.name for p in found if not p.drive]:
        print(f"\nHe'd drive badly, or not at all, in: {', '.join(bad)}.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Where is his Wi-Fi good enough?")
    p.add_argument("into", type=Path, help="a private folder, for the results")
    p.add_argument("--keys", type=Path, default=HOME / "card", help="certificates")
    p.add_argument("--port", type=int)
    a = p.parse_args()
    try:
        asyncio.run(main(a.keys, a.port, private(a.into)))
    except KeyboardInterrupt:
        print()
