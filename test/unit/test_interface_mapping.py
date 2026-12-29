"""Making a map: what ROS 2 is told, and what's kept of what it says."""

import base64
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from interface_legs import Rolls
from interface_maps import a_floor

from robin.body.wire import Drive, Eye, Eyes
from robin.interface.mapping import EMPTY, UNKNOWN, WALL, Mapper, keep
from robin.interface.maps import Maps, NoMap, picture


class Draws:
    """In place of ROS 2. Its plan is two cells high, and three wide."""

    alive = True

    def __init__(self) -> None:
        self.told: list[Mapping[str, object]] = []
        self.news: list[Mapping[str, Any]] = []

    def tell(self, what: Mapping[str, object]) -> None:
        self.told.append(what)

    def heard(self) -> list[Mapping[str, Any]]:
        news, self.news = self.news, []
        return news

    def close(self) -> None: ...

    def draw(self) -> None:
        bottom, top = [100, 0, -1], [0, 0, 50]
        cells = base64.b64encode(np.array([bottom, top], np.int8).tobytes()).decode()
        self.news.append({"map": [3, 2, 0.03, -1.0, -2.0, cells]})


def rolled(seconds: float) -> tuple[Draws, Mapper, Rolls]:
    draws, body = Draws(), Rolls()
    mapper = Mapper(draws, lambda: body.t - 90)
    body.say(Eyes(Eye.RIGHT))
    for _ in range(round(seconds * 100)):
        body.say(Drive(body.t, 100, 0))
        for m in body.step():
            mapper.hear(m)
        mapper.tick()
    return draws, mapper, body


def test_all_that_a_map_needs_is_passed_on() -> None:
    draws, mapper, body = rolled(2)
    kinds = {k for told in draws.told for k in told}
    assert kinds == {"lidar", "odom", "scan", "clock"} and mapper.scans > 10
    clocks = [t["clock"] for t in draws.told if "clock" in t]
    assert clocks[-1] == pytest.approx(body.t, abs=0.02)


def test_the_plan_is_kept_the_right_way_up(tmp_path: Path) -> None:
    draws, mapper, _ = rolled(1)
    with pytest.raises(NoMap):
        mapper.save(tmp_path)
    draws.draw()
    mapper.tick()
    assert mapper.save(tmp_path) is None  # nobody has said where he is on it
    wide, high, greys, *where = picture(tmp_path / "home.yaml")
    assert (wide, high) == (3, 2) and where == [0.03, -1, -2]
    # A picture begins at the top.
    assert [*greys] == [EMPTY, EMPTY, UNKNOWN, WALL, EMPTY, UNKNOWN]
    assert (tmp_path / "home.pgm").stat().st_mode & 0o077 == 0


def test_a_new_map_drops_the_places_of_the_old_one(tmp_path: Path) -> None:
    a_floor(tmp_path / "ground")
    a_floor(tmp_path / "upstairs")
    maps = Maps(tmp_path)
    draws, mapper, body = rolled(1)
    odom = [t["odom"] for t in draws.told if "odom" in t][-1]
    assert isinstance(odom, list)
    draws.news.append({"at": [odom[0], 0.5, -0.5, 1.0]})
    draws.draw()
    mapper.tick()
    keep(maps, "ground", mapper)
    f = maps.floor()
    assert maps.here == "ground" and f and not f.places and f.stands
    assert (f.stands.x, f.stands.y) == pytest.approx((0.5, -0.5), abs=0.02)
    assert math.isclose(f.stands.heading, 1.0, abs_tol=0.01)
    assert body.moving
