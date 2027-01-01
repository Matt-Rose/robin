"""His maps: read, changed, and never told to anybody by accident."""

import math
import os
from dataclasses import replace
from pathlib import Path

import pytest
from interface_maps import a_floor

from robin.interface.maps import WIDE, Grid, Maps, Mark, NoMap, Stands

SQUARE = Mark(((0, 0), (1, 0), (1, 1), (0, 1)))


def test_how_far_a_mark_is() -> None:
    assert SQUARE.near(0.5, 0.5) == 0
    assert SQUARE.near(1.5, 0.5) == pytest.approx(0.5)
    assert SQUARE.near(2, 2) == pytest.approx(math.sqrt(2))
    hook = Mark(((0, 0), (2, 0), (2, 2), (1, 2), (1, 1), (0, 1)))
    assert hook.near(0.5, 1.5) == pytest.approx(0.5) and hook.near(1.5, 1.5) == 0


def test_no_map_at_all(tmp_path: Path) -> None:
    m = Maps(tmp_path / "maps")
    assert m.floors() == [] and m.here is None and m.floor() is None


def test_a_floor_is_read(tmp_path: Path) -> None:
    a_floor(tmp_path / "ground", places=False)
    m = Maps(tmp_path)
    f = m.floor()
    assert f and not f.places and not f.marks and f.stands is None
    assert f.cell == 0.05 and len(f.drawn) == 2 * 100 + 2 * 78
    assert min(f.drawn) == pytest.approx((-0.975, -1.975))
    assert max(f.drawn) == pytest.approx((3.975, 1.975))


def test_changes_are_kept(tmp_path: Path) -> None:
    a_floor(tmp_path / "ground")
    m = Maps(tmp_path)
    m.change("ground", marks=[SQUARE])
    m.change("ground", stands=Stands(1, 2, 3))
    f = Maps(tmp_path).floor()
    assert f and f.places == {"the plant": (1, 0)} and f.marks == [SQUARE]
    assert f.stands == Stands(1, 2, 3)
    assert f.over(0.5, 0.5) and not f.over(1.1, 0.5)
    assert f.barred(1 + WIDE - 0.01, 0.5) and not f.barred(1 + WIDE + 0.01, 0.5)
    file = tmp_path / "ground/floor.json"
    assert file.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    "text", ["", "{", "[]", '{"places": {}}', '{"places": {"x": 1}, "marks": []}']
)
def test_without_its_marks_a_floor_isnt_used(text: str, tmp_path: Path) -> None:
    a_floor(tmp_path / "ground")
    (tmp_path / "ground/floor.json").write_text(text)
    with pytest.raises(NoMap) as e:
        Maps(tmp_path).floor()
    assert "plant" not in str(e.value)


def test_half_a_picture_is_no_map(tmp_path: Path) -> None:
    folder = a_floor(tmp_path / "ground")
    all_of_it = (folder / "home.pgm").read_bytes()
    (folder / "home.pgm").write_bytes(all_of_it[:4000])
    with pytest.raises(NoMap):
        Maps(tmp_path).floor()


@pytest.mark.parametrize("name", ["..", "a/b", "", "Attic", ".ssh", "x" * 40])
def test_a_floors_name_is_never_a_way_somewhere_else(name: str, tmp_path: Path) -> None:
    with pytest.raises(NoMap):
        Maps(tmp_path).path(name)


def test_a_new_map_is_read_again(tmp_path: Path) -> None:
    folder = a_floor(tmp_path / "ground")
    m = Maps(tmp_path)
    assert m.floor()
    text = (folder / "home.yaml").read_text().replace("0.050", "0.100")
    (folder / "home.yaml").write_text(text)
    os.utime(folder / "home.yaml", (1, 1))
    f = m.floor()
    assert f and f.cell == 0.1


def test_only_floor_that_his_lidar_has_seen_is_open(tmp_path: Path) -> None:
    a_floor(tmp_path / "ground")
    f = Maps(tmp_path).floor()
    assert f and f.clear(0, 0) and f.clear(1, -1)
    assert not f.clear(*f.drawn[0])  # a wall
    assert not f.clear(40, 0) and not f.clear(0, -40)  # beyond the map
    # What nobody has seen, with its rows from the top.
    g = Grid(2, 2, bytes([254, 205, 205, 254]), 1.0, 0, 0)
    assert g.clear(0.5, 1.5) and g.clear(1.5, 0.5)
    assert not g.clear(0.5, 0.5) and not g.clear(1.5, 1.5)
    assert not replace(f, grid=None).clear(0, 0)
