"""His face in the terminal, for `fake_body.py`."""

import math
import shutil
import threading
from collections import deque
from typing import TYPE_CHECKING, TextIO

from robin.head_link import Rgb

if TYPE_CHECKING:
    from fake_body import Fake


def dot(x: Rgb) -> str:
    """A light, as bright as it would look. A screen's numbers aren't a lamp's."""
    if not any(x):
        return "\x1b[38;2;50;50;50m·\x1b[0m"
    r, g, b = (round(255 * (v / 255) ** 0.45) for v in x)
    return f"\x1b[38;2;{r};{g};{b}m●\x1b[0m"


def _ring(lights: list[Rgb]) -> list[str]:
    """Eight lights in a circle, from the top and then clockwise, seen from in front."""
    rows = [[" "] * 9 for _ in range(5)]
    for i, x in enumerate(lights):
        a = 2 * math.pi * i / 8
        rows[2 - round(2 * math.cos(a))][4 + round(4 * math.sin(a))] = dot(x)
    return ["".join(row) for row in rows]


def _brow(degrees: float) -> str:
    return ("▔" if degrees > 5 else "▁" if degrees < -5 else "─") * 5


def picture(lights: list[Rgb], brows: tuple[float, float]) -> list[str]:
    """His face from in front, so that his right eye is on the left."""
    left, right = brows
    rows = [f"      {_brow(right)}          {_brow(left)}"]
    eyes = zip(_ring(lights[0:8]), _ring(lights[8:16]), strict=True)
    rows += [f"    {a}      {b}" for a, b in eyes]
    return [*rows, "", "        " + "  ".join(map(dot, lights[16:24]))]


class Screen(threading.Thread):
    """Draws, in a thread of its own: a slow terminal mustn't hold up the program."""

    def __init__(self, fake: Fake, notes: deque[str], out: TextIO) -> None:
        super().__init__(daemon=True, name="screen")
        self._fake, self._notes, self._out = fake, notes, out
        self._over = threading.Event()

    def frame(self, size: tuple[int, int] | None = None) -> str:
        """All of it, no bigger than the terminal: columns, lines."""
        wide, high = size or shutil.get_terminal_size()
        lights, brows, turned = self._fake.seen
        rows = [
            "",
            f"  {self._fake.states()}. Head turned {turned:.0f} degrees",
            "",
            *([f"  {self._fake.wheels.where()}"] if self._fake.wheels else []),
            *(f"  {k}" for k in self._fake.KEYS),
            "",
        ]
        face = picture(lights, brows)
        room = max(0, high - len(face) - len(rows))
        rows += [f"  {n}" for n in list(self._notes)[-room:]] if room else []
        rows = [*face, *(row[: wide - 1] for row in rows)][:high]
        return "\x1b[H" + "\r\n".join(f"{row}\x1b[K" for row in rows) + "\x1b[J"

    def run(self) -> None:
        while not self._over.wait(0.08):
            self._out.write(self.frame())
            self._out.flush()

    def stop(self) -> None:
        self._over.set()
        self.join(1)
