"""Makes a map of one floor: an adult steers him round with the Mac's keys, and the plan
grows on the screen.

    pixi run interface-map ground

It takes the Mac's place, so nothing else may be answering him now. Press A: that's
an adult in the room, who says that he may drive. Then steer him slowly, with an arrow
held, through every room and back to where he began. Press S to save.

It keeps nothing but the plan. Whoever steers names the places afterwards, and marks the
stairs, on the adults' pages.
"""

import argparse
import asyncio
import base64
import sys
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from robin.body.battery_log import BatteryLog
from robin.body.by_hand import HELP, HOME, Hand
from robin.body.gate import Identity
from robin.body.mac import Mac
from robin.body.shape import LIDAR
from robin.body.wire import Gyro, Slice, Wheels
from robin.interface.legs import STEP, Finder, PiClock
from robin.interface.maps import Maps, NoMap, Stands, save
from robin.interface.navigator import Missing, Navigator, to_map
from robin.interface.way import Odometry, OnTheMap, Place, Turns

RECORD = Path("~/Library/Application Support/robin")
WALL, EMPTY, UNKNOWN = 0, 254, 205  # as ROS 2 saves them


class Mapper:
    """What he senses in, and a plan out. No window here."""

    def __init__(self, finder: Finder, clock: Callable[[], float]) -> None:
        self._finder, self._clock = finder, clock
        self._pi = PiClock()
        self._odometry = Odometry()
        self._turns = Turns(self._odometry)
        self._on_map = OnTheMap(self._odometry)
        self._was: tuple[float, float] | None = None
        self.scans = 0
        self.ready = False
        self.plan: tuple[int, int, bytes, float, float, float] | None = None
        finder.tell({"lidar": [x / 1000 for x in LIDAR]})

    def hear(self, e: object) -> None:
        match e:
            case Gyro():
                self._odometry.gyro(e)
            case Slice():
                self._turns.add(e)
            case Wheels():
                self._wheels(e)
            case _:
                pass

    def _wheels(self, w: Wheels) -> None:
        self._pi.came(w.at, self._clock())
        p, was = self._odometry.wheels(w), self._was
        self._was = p.at, p.heading
        turn = (p.heading - was[1]) / (p.at - was[0]) if was and p.at > was[0] else 0.0
        speed = (w.speed[0] + w.speed[1]) / 2000
        self._finder.tell({"odom": [p.at, p.x, p.y, p.heading, speed, turn]})
        for scan in self._turns.ready():
            self._finder.tell({"scan": [scan.at, scan.far]})
            self.scans += 1

    def tick(self) -> None:
        """Every STEP."""
        if (at := self._pi.now(self._clock())) is not None:
            self._finder.tell({"clock": at})
        for m in self._finder.heard():
            match m:
                case {"at": [at, x, y, heading]}:
                    self._on_map.told(Place(at, x, y, heading))
                case {"map": [wide, high, cell, left, low, cells]}:
                    self.plan = (
                        *(wide, high, _greys(wide, high, cells)),
                        cell,
                        left,
                        low,
                    )
                case {"ready": _}:
                    self.ready = True
                case _:
                    pass

    @property
    def alive(self) -> bool:
        return self._finder.alive

    def save(self, folder: Path) -> Stands | None:
        """And where he is on it now, if that's known."""
        if self.plan is None:
            raise NoMap("there's nothing on the plan yet")
        save(folder / "home.yaml", *self.plan)
        p = self._on_map.place(self._odometry.newest)
        return Stands(p.x, p.y, p.heading) if p else None


def _greys(wide: int, high: int, cells: str) -> bytes:
    """ROS 2 begins at the bottom, and a picture at the top."""
    found = np.frombuffer(base64.b64decode(cells), np.int8).reshape(high, wide)[::-1]
    greys = np.full(found.shape, UNKNOWN, np.uint8)
    greys[found >= 65] = WALL
    greys[(found >= 0) & (found <= 25)] = EMPTY
    return greys.tobytes()


def keep(maps: Maps, floor: str, mapper: Mapper) -> None:
    """A new plan has other places on it, so those of an older one go."""
    stands = mapper.save(maps.path(floor))
    maps.change(floor, places={}, marks=[], stands=stands)
    maps.now_on(floor)


async def _serve(mac: Mac, hand: Hand, mapper: Mapper) -> None:
    while True:
        body = await mac.next()
        hand.begin(f"{body.name} has called.")
        async for e in body:
            for m in hand.hear(body.name, e):
                body.say(m)
            mapper.hear(e)
        hand.begin(f"He has gone: {body.gone}")


async def _show(hand: Hand, mapper: Mapper, kept: Callable[[], str]) -> None:
    """The window, until somebody closes it."""
    import tkinter

    window: Any = tkinter.Tk()
    window.title("Make a map of this floor")
    text = tkinter.StringVar()
    label: Any = tkinter.Label(
        window, textvariable=text, justify="left", font=("Menlo", 14), width=90
    )
    label.pack(padx=20, pady=20)
    picture: Any = tkinter.Label(window)
    picture.pack(padx=20, pady=20)
    said, closed, shown = [""], list[bool](), None

    def press(e: Any) -> None:
        if e.keysym == "s":
            hand.let_go()
            said[0] = kept()
        else:
            hand.press(e.keysym)

    def release(e: Any) -> None:
        hand.release(e.keysym)

    def let_go(_: Any) -> None:
        hand.let_go()

    def close(_: Any) -> None:
        closed.append(True)

    window.bind("<KeyPress>", press)
    window.bind("<KeyRelease>", release)
    window.bind("<FocusOut>", let_go)
    window.bind("<Destroy>", close)
    while not closed:
        if not mapper.alive:
            raise Missing("ROS 2 has stopped, so the map can't go on")
        mapper.tick()
        if mapper.plan is not shown and mapper.plan:
            shown = mapper.plan
            wide, high, greys, *_ = shown
            image: Any = tkinter.PhotoImage(
                data=b"P5\n%d %d\n255\n" % (wide, high) + greys
            )
            image = image.zoom(2)
            picture.configure(image=image)
            picture.image = image  # or it's gone at once
        state = "" if mapper.ready else "The map isn't ready to begin yet. Wait."
        lines = [*hand.lines(), "", HELP + "     S: save", state, said[0]]
        text.set("\n".join(lines))
        window.update()
        await asyncio.sleep(STEP)


async def run(floor: str, keys: Path, port: int | None, maps: Maps) -> None:
    settings: dict[str, Any] = {"name": "robin-1", "port": 4747}
    if (keys / "robin.toml").exists():
        settings |= tomllib.loads((keys / "robin.toml").read_text())
    name = settings["name"]
    navigator = Navigator(to_map)
    mapper = Mapper(navigator, time.monotonic)
    hand = Hand(BatteryLog(keys / "battery.json"))

    def kept() -> str:
        try:
            keep(maps, floor, mapper)
        except (NoMap, OSError) as e:
            return f"NOT SAVED: {e}"
        return "Saved. Name the places, and mark the stairs, on the adults' pages."

    me = Identity(keys / "mac.pem", keys / "mac.key")
    try:
        async with Mac(
            me, {name: keys / f"{name}.pem"}, port or settings["port"]
        ) as mac:
            both = [
                asyncio.create_task(x)
                for x in (_serve(mac, hand, mapper), _show(hand, mapper, kept))
            ]
            done, rest = await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
            for task in rest:
                task.cancel()
            for task in done:
                task.result()
    finally:
        navigator.close()
        navigator.ended.wait(15)


def main() -> None:
    p = argparse.ArgumentParser("interface-map", description="A map of one floor.")
    p.add_argument("floor", help='its name: "ground", say')
    p.add_argument("--keys", type=Path, default=HOME / "card", help="certificates")
    p.add_argument("--port", type=int)
    p.add_argument("--record", type=Path, default=RECORD, help="where his record is")
    p.add_argument("--again", action="store_true", help="replace the map there is")
    a = p.parse_args()
    maps = Maps(a.record.expanduser() / "maps")
    try:
        maps.path(a.floor)
        if a.floor in maps.floors() and not a.again:
            sys.exit(
                "There's a map of that floor already. --again makes a new one, and its "
                "places and marks go when you save."
            )
        asyncio.run(run(a.floor, a.keys, a.port, maps))
    except (NoMap, Missing) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
