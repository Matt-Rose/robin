"""The plan of a floor as a picture, and what somebody's finger on it means. A picture
that's a form's button sends where it was touched, so no script is needed."""

import math
import re
from collections.abc import Mapping
from typing import Any

import cv2
import numpy as np

from robin.interface.maps import Floor, Mark, Point, Stands, picture
from robin.interface.pages.accounts import Refused

SCALE = 3  # pixels for each cell
MOST = 30  # places, and as many marks
NAME = re.compile(r"[^\W_][\w \'-]{0,39}")
RED, BLUE, GREEN = (60, 60, 220), (200, 90, 20), (40, 140, 40)  # blue, green, red


def _to_pixels(f: Floor, x: float, y: float) -> tuple[int, int]:
    _, high, _, cell, left, low = picture(f.folder / "home.yaml")
    return round((x - left) / cell * SCALE), round((high - (y - low) / cell) * SCALE)


def _to_m(f: Floor, across: float, down: float) -> Point:
    wide, high, _, cell, left, low = picture(f.folder / "home.yaml")
    if not (0 <= across <= wide * SCALE and 0 <= down <= high * SCALE):
        raise Refused("That isn't on the plan.")
    return left + across / SCALE * cell, low + (high - down / SCALE) * cell


def png(f: Floor) -> bytes:
    wide, high, greys, *_ = picture(f.folder / "home.yaml")
    grey = np.frombuffer(greys, np.uint8).reshape(high, wide)
    big = cv2.resize(grey, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_NEAREST)
    seen = cv2.cvtColor(big, cv2.COLOR_GRAY2BGR)

    def number(i: int, at: tuple[int, int], colour: tuple[int, int, int]) -> None:
        cv2.putText(seen, str(i), at, cv2.FONT_HERSHEY_SIMPLEX, 0.6, colour, 2)

    for i, m in enumerate(f.marks, 1):
        corners = [_to_pixels(f, *c) for c in m.corners]
        cv2.polylines(seen, [np.array(corners, np.int32)], True, RED, 2)
        number(i, corners[0], RED)
    for i, name in enumerate(sorted(f.places), 1):
        x, y = _to_pixels(f, *f.places[name])
        cv2.circle(seen, (x, y), 6, BLUE, -1)
        number(i, (x + 9, y + 6), BLUE)
    if s := f.stands:
        ahead = s.x + 0.3 * math.cos(s.heading), s.y + 0.3 * math.sin(s.heading)
        ends = _to_pixels(f, s.x, s.y), _to_pixels(f, *ahead)
        cv2.arrowedLine(seen, *ends, GREEN, 3, tipLength=0.4)
    return cv2.imencode(".png", seen)[1].tobytes()


def as_drawn(f: Floor) -> dict[str, Any]:
    wide, high, *_ = picture(f.folder / "home.yaml")
    return {
        "wide": wide * SCALE,
        "high": high * SCALE,
        "places": sorted(f.places),
        "marks": [_size(m) for m in f.marks],
    }


def _size(m: Mark) -> str:
    x, y = ([c[i] for c in m.corners] for i in (0, 1))
    return f"{max(x) - min(x):.1f} by {max(y) - min(y):.1f} m"


def change(f: Floor, said: Mapping[str, str]) -> tuple[dict[str, Any], str]:
    """What's to be changed on that floor. Or, if it takes two touches and this was the
    first, where that was."""
    match said.get("what"):
        case "unname":
            left = {k: v for k, v in f.places.items() if k != said.get("name")}
            return {"places": left}, ""
        case "unmark":
            try:
                gone = f.marks[int(said.get("number", ""))]
            except ValueError, IndexError:
                raise Refused("It has gone already.") from None
            return {"marks": [m for m in f.marks if m is not gone]}, ""
        case "place":
            name = " ".join(said.get("name", "").split())
            if not NAME.fullmatch(name):
                raise Refused("A place needs a name, of letters and figures.")
            if name not in f.places and len(f.places) >= MOST:
                raise Refused("There are too many places already.")
            at = _touched(f, said)
            if f.barred(*at):
                raise Refused("He may not go there: it's marked.")
            return {"places": {**f.places, name: at}}, ""
        case "mark" | "here" as what:
            at = _touched(f, said)
            if "first" not in said:
                return {}, f"{at[0]:.3f} {at[1]:.3f}"
            return _both(f, what, _first(said["first"]), at), ""
        case _:
            raise Refused("What is it?")


def _both(f: Floor, what: str, a: Point, b: Point) -> dict[str, Any]:
    if math.dist(a, b) < 0.05:
        raise Refused("Those two are the same.")
    if what == "here":
        return {"stands": Stands(*a, math.atan2(b[1] - a[1], b[0] - a[0]))}
    if len(f.marks) >= MOST:
        raise Refused("There are too many marks already.")
    new = Mark((a, (b[0], a[1]), b, (a[0], b[1])))
    return {"marks": [*f.marks, new]}


def _touched(f: Floor, said: Mapping[str, str]) -> Point:
    try:
        across, down = float(said["at.x"]), float(said["at.y"])
    except KeyError, ValueError:
        raise Refused("Touch the plan.") from None
    return _to_m(f, across, down)


def _first(text: str) -> Point:
    try:
        x, y = (float(v) for v in text.split())
    except ValueError:
        raise Refused("Touch the first one again.") from None
    if not (math.isfinite(x) and math.isfinite(y)):
        raise Refused("Touch the first one again.")
    return x, y
