"""His maps, one for each floor, with the names of the places on it and where he may not
go. Each is a folder beside his record:

    maps/FLOOR/home.yaml, home.pgm    the plan, as ROS 2 saves it
    maps/FLOOR/floor.json             places, marks, and where he was last
    maps/here                         the name of the floor that he's on

A map is a plan of somebody's home. So nothing here puts any of it, or even the name of
a place, in a `repr` or in what it raises.

In m and radians, on the map.
"""

import json
import math
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

FLOOR = re.compile(r"[a-z0-9][a-z0-9 -]{0,30}")
OPEN = 230  # a grey, and that square is empty. What nobody has seen is 205
WIDE = 0.24  # m from his middle to the end of his bumper, and a little


class NoMap(Exception):
    """It can't be read, or isn't there. It never says what was in it."""


type Point = tuple[float, float]


@dataclass(frozen=True)
class Mark:
    """Where he may not go: a shape with straight sides, as somebody drew it."""

    corners: tuple[Point, ...] = field(repr=False)

    def near(self, x: float, y: float) -> float:
        """How far from it, in m. 0: inside."""
        inside, best = False, math.inf
        for (x1, y1), (x2, y2) in zip(
            self.corners, self.corners[1:] + self.corners[:1], strict=True
        ):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
            long = (x2 - x1) ** 2 + (y2 - y1) ** 2
            along = ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / long if long else 0
            along = min(1.0, max(0.0, along))
            best = min(
                best,
                math.hypot(x - x1 - along * (x2 - x1), y - y1 - along * (y2 - y1)),
            )
        return 0.0 if inside else best


@dataclass(frozen=True)
class Stands:
    """Somewhere on the map, and which way he faces."""

    x: float = field(repr=False)
    y: float = field(repr=False)
    heading: float = field(repr=False)


@dataclass(frozen=True)
class Grid:
    """What's known of each square of the map."""

    wide: int
    high: int
    greys: bytes = field(repr=False)  # from the top left
    cell: float
    left: float = field(repr=False)
    low: float = field(repr=False)

    def clear(self, x: float, y: float) -> bool:
        """Has his lidar seen that there's nothing?"""
        i = math.floor((x - self.left) / self.cell)
        j = math.floor((y - self.low) / self.cell)
        if not (0 <= i < self.wide and 0 <= j < self.high):
            return False
        return self.greys[(self.high - 1 - j) * self.wide + i] >= OPEN


@dataclass(frozen=True)
class Floor:
    folder: Path = field(repr=False)
    drawn: Sequence[Point] = field(repr=False)  # the middle of each cell with something
    cell: float = field(repr=False)  # how wide each is
    places: Mapping[str, Point] = field(repr=False, default_factory=dict[str, Point])
    marks: Sequence[Mark] = field(repr=False, default=())
    stands: Stands | None = field(repr=False, default=None)  # when last known, or shown

    grid: Grid | None = field(repr=False, default=None)

    def clear(self, x: float, y: float) -> bool:
        """Is there floor, as far as the map knows?"""
        return self.grid is not None and self.grid.clear(x, y)

    def over(self, x: float, y: float) -> bool:
        return any(m.near(x, y) == 0 for m in self.marks)

    def barred(self, x: float, y: float) -> bool:
        """Would some of him be over a mark, with his middle there?"""
        return any(m.near(x, y) < WIDE for m in self.marks)


def picture(yaml: Path) -> tuple[int, int, bytes, float, float, float]:
    """How wide and high in cells, their greys from the top left, and in m: how wide a
    cell is, and the map's left and lower edge."""
    try:
        about = yaml.read_text()
        [size] = re.findall(r"resolution: ([\d.]+)", about)
        [(left, low)] = re.findall(r"origin: \[([-\d.]+), ([-\d.]+)", about)
        data = yaml.with_suffix(".pgm").read_bytes()
        head = re.match(rb"P5\s+(?:#.*\n)?\s*(\d+)\s+(\d+)\s+(\d+)\s", data)
        if head is None or len(data) - head.end() != int(head[1]) * int(head[2]):
            raise ValueError
    except OSError, ValueError:
        raise NoMap("a map can't be read") from None
    return (
        *(int(head[1]), int(head[2]), data[head.end() :]),
        *(float(size), float(left), float(low)),
    )


def drawn(yaml: Path) -> tuple[list[Point], Grid]:
    """The middle of each filled cell, in m, and all of them."""
    wide, high, greys, cell, left, low = picture(yaml)
    return [
        (left + (i % wide + 0.5) * cell, low + (high - 1 - i // wide + 0.5) * cell)
        for i, v in enumerate(greys)
        if v < 90
    ], Grid(wide, high, greys, cell, left, low)


def _points(them: Any) -> tuple[Point, ...]:
    return tuple((float(x), float(y)) for x, y in them)


def save(
    yaml: Path, wide: int, high: int, greys: bytes, cell: float, left: float, low: float
) -> None:
    """As `picture` reads it, and ROS 2 too."""
    _write(yaml.with_suffix(".pgm"), b"P5\n%d %d\n255\n" % (wide, high) + greys)
    _write(
        yaml,
        f"image: {yaml.stem}.pgm\nmode: trinary\nresolution: {cell}\n"
        f"origin: [{left}, {low}, 0]\n"
        "negate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.25\n",
    )


class Maps:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._plans: dict[str, tuple[float, list[Point], Grid]] = {}  # it's slow

    def floors(self) -> list[str]:
        if not self._folder.is_dir():
            return []
        return sorted(p.parent.name for p in self._folder.glob("*/home.yaml"))

    def path(self, floor: str) -> Path:
        """The name comes from a person, and becomes a folder's."""
        if not FLOOR.fullmatch(floor):
            raise NoMap("a floor's name is small letters, figures and spaces")
        return self._folder / floor

    @property
    def here(self) -> str | None:
        """The floor that he's on. If there's only one, it's that."""
        floors = self.floors()
        try:
            named = (self._folder / "here").read_text().strip()
        except OSError:
            named = ""
        if named in floors:
            return named
        return floors[0] if len(floors) == 1 else None

    def now_on(self, floor: str) -> None:
        if floor not in self.floors():
            raise NoMap("there's no such floor")
        _write(self._folder / "here", floor + "\n")

    def floor(self, name: str | None = None) -> Floor | None:
        """The one that he's on, unless another is named. None: there's no map."""
        name = name or self.here
        if name is None:
            return None
        folder = self.path(name)
        yaml = folder / "home.yaml"
        try:
            changed = yaml.stat().st_mtime
        except OSError:
            raise NoMap("there's no such floor") from None
        if name not in self._plans or self._plans[name][0] != changed:
            self._plans[name] = changed, *drawn(yaml)
        _, marks, grid = self._plans[name]
        try:
            text = (folder / "floor.json").read_text()
        except FileNotFoundError:
            return Floor(folder, marks, grid.cell, grid=grid)
        try:
            said = json.loads(text)
            stands = said.get("stands")
            return Floor(
                folder,
                marks,
                grid.cell,
                {str(k): _points([v])[0] for k, v in said["places"].items()},
                [Mark(_points(m)) for m in said["marks"]],
                Stands(*(float(v) for v in stands)) if stands else None,
                grid,
            )
        except ValueError, KeyError, TypeError, AttributeError:
            # Without its marks he might drive where he mustn't.
            raise NoMap("the places and marks of a floor can't be read") from None

    def change(self, name: str, **what: Any) -> Floor:
        """Some of `places`, `marks` and `stands`."""
        floor = self.floor(name)
        if floor is None:
            raise NoMap("there's no such floor")
        new = replace(floor, **what)
        s = new.stands
        _write(
            new.folder / "floor.json",
            json.dumps(
                {
                    "places": {k: list(v) for k, v in new.places.items()},
                    "marks": [[list(c) for c in m.corners] for m in new.marks],
                    "stands": [s.x, s.y, s.heading] if s else None,
                }
            ),
        )
        return new


def _write(path: Path, what: str | bytes) -> None:
    """All of it, or nothing, for the owner's account only."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    file, made = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(file, "wb") as f:
            f.write(what.encode() if isinstance(what, str) else what)
        os.replace(made, path)
    except BaseException:
        Path(made).unlink(missing_ok=True)
        raise
