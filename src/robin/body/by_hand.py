"""Drives him by hand, from the Mac's keyboard, for the first tests. Never on the Pi.

    pixi run drive-by-hand

It takes the Mac's place, so nothing else may be answering him meanwhile. Press A:
that's an adult, in the room with him, who says that he may drive. Hold an arrow, and he
opens his eyes and moves. Let go, and he stops. Nobody has to say his name.
"""

import argparse
import asyncio
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from robin.body.battery_log import BatteryLog
from robin.body.gate import Identity
from robin.body.mac import Event, Mac
from robin.body.wire import (
    DARK,
    Allow,
    Arm,
    Asleep,
    Charge,
    Clear,
    Drive,
    Eye,
    Eyes,
    Stay,
    Wheels,
    Wish,
    Woken,
)

HOME = Path.home() / ".config/robin"
AHEAD, BACK, TURN = 150.0, -80.0, 0.6  # mm/s, mm/s and rad/s
STAY = 10.0  # s between two
SPEEDS = {"Up": (AHEAD, 0), "Down": (BACK, 0), "Left": (0, TURN), "Right": (0, -TURN)}
HELP = (
    "Hold an arrow: move     A: he may drive     Space: he may not     C: clear a stop"
)


class Hand:
    """Keys in, and what to say to him. No window here."""

    def __init__(
        self, log: BatteryLog, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._log, self._clock = log, clock
        self._held = set[str]()
        self._wishes: list[Wish] = []  # from keys, until he next says how he is
        self._stay_at = 0.0
        self.wheels: Wheels | None = None
        self.said = "He hasn't called yet."

    def press(self, key: str) -> None:
        match key:
            case "a" if self.wheels:  # or it would count much later, unseen
                self._wishes.append(Allow(True))
            case "space":
                self.let_go()
                self._wishes = [Allow(False)]
            case "c" if self.wheels and self.wheels.stop:
                self._wishes.append(Clear(self.wheels.at, self.wheels.stop))
            case _ if key in SPEEDS:
                self._held.add(key)
            case _:
                pass

    def release(self, key: str) -> None:
        self._held.discard(key)

    def let_go(self) -> None:
        """Of everything: somebody has clicked on another window, say."""
        self._held.clear()

    def begin(self, said: str) -> None:
        """Another connection, or none. Nothing from before counts."""
        self.said, self.wheels = said, None
        self._wishes = []
        self.let_go()

    def hear(self, body: str, e: Event) -> list[Wish]:
        match e:
            case Woken():
                self.said = "He's awake."
                return [Stay(3 * STAY), Eyes(Eye.RIGHT)]
            case Asleep():
                self.said = f"He isn't listening now: {e.why}."
            case Charge():
                answer = self._log.hear(body, e)
                return [answer] if answer else []
            case Wheels():
                return self._go(e)
            case _:
                pass
        return []

    def _go(self, w: Wheels) -> list[Wish]:
        self.wheels = w
        found, self._wishes = self._wishes, []
        if any(m == Allow(True) for m in found):
            found.append(Arm(w.at))
        if self._clock() >= self._stay_at:
            self._stay_at = self._clock() + STAY
            found.append(Stay(3 * STAY))
        speed = sum(SPEEDS[k][0] for k in self._held)
        turn = sum(SPEEDS[k][1] for k in self._held)
        if (speed or turn) and w.waits == DARK:
            found.append(Eyes(Eye.RIGHT))  # nobody has to have said his name
        return [*found, Drive(w.at, speed, turn)]

    def lines(self) -> list[str]:
        w = self.wheels
        if w is None:
            return [self.said]
        left, right = w.speed
        ahead = "nothing" if w.clear_mm >= 4000 else f"{w.clear_mm} mm"
        found = [
            self.said,
            f"{w.state}. {f'He may not drive: {w.waits}' if w.waits else ''}",
            f"wheels {left:.0f} and {right:.0f} mm/s, ahead: {ahead}, battery"
            f" {w.battery_mv / 1000:.1f} V",
            f"held back by: {', '.join(w.limits) or 'nothing'}",
        ]
        if w.stop:
            found.append(
                f"STOPPED by {', '.join(w.because)}. {w.needs or 'C clears it'}"
            )
        return found


async def serve(mac: Mac, hand: Hand) -> None:
    while True:
        body = await mac.next()
        hand.begin(f"{body.name} has called.")
        async for e in body:
            for m in hand.hear(body.name, e):
                body.say(m)
        hand.begin(f"He has gone: {body.gone}")


async def show(hand: Hand) -> None:
    """The window, until somebody closes it."""
    import tkinter

    window: Any = tkinter.Tk()
    window.title("Drive him by hand")
    text = tkinter.StringVar()
    tkinter.Label(
        window, textvariable=text, justify="left", font=("Menlo", 14), width=90
    ).pack(padx=20, pady=20)

    def press(e: Any) -> None:
        hand.press(e.keysym)

    def release(e: Any) -> None:
        hand.release(e.keysym)

    def let_go(_: Any) -> None:
        hand.let_go()

    window.bind("<KeyPress>", press)
    window.bind("<KeyRelease>", release)
    window.bind("<FocusOut>", let_go)
    closed: list[bool] = []
    window.protocol("WM_DELETE_WINDOW", lambda: closed.append(True))
    while not closed:
        text.set("\n".join([*hand.lines(), "", HELP]))
        window.update()
        await asyncio.sleep(0.01)
    window.destroy()


async def main(folder: Path, port: int | None, log: Path) -> None:
    settings: dict[str, Any] = {"name": "robin-1", "port": 4747}
    if (folder / "robin.toml").exists():
        settings |= tomllib.loads((folder / "robin.toml").read_text())
    name = settings["name"]
    me = Identity(folder / "mac.pem", folder / "mac.key")
    hand = Hand(BatteryLog(log))
    bodies = {name: folder / f"{name}.pem"}
    async with Mac(me, bodies, port or settings["port"]) as mac:
        # Until the window is closed, or either fails.
        both = [asyncio.create_task(x) for x in (serve(mac, hand), show(hand))]
        done, rest = await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
        for task in rest:
            task.cancel()
        for task in done:
            task.result()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Drives him by hand, from the keyboard.")
    p.add_argument("--keys", type=Path, default=HOME / "card", help="certificates")
    p.add_argument("--port", type=int)
    p.add_argument(
        "--battery", type=Path, help="what he owes. By default with the keys"
    )
    a = p.parse_args()
    asyncio.run(main(a.keys, a.port, a.battery or a.keys / "battery.json"))
