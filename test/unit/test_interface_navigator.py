"""Starting ROS 2, talking to it, and ending it, with a small program in its place."""

import os
import sys
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from interface_maps import a_floor

from robin.interface.maps import Floor, Maps, Mark, drawn
from robin.interface.navigator import (
    PROGRAMS,
    Missing,
    Navigator,
    commands,
    to_map,
    with_marks,
)

ECHO = """
import json, socket, sys
line = socket.socket(socket.AF_UNIX)
line.connect(sys.argv[1])
for one in line.makefile("r"):
    m = json.loads(one)
    if "end" in m:
        sys.exit()
    line.sendall(json.dumps({"heard": m}).encode() + b"\\n")
"""
DEAF = "import os, signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n" + (
    "print(os.getpid(), 'ready', flush=True)\ntime.sleep(60)"
)


@pytest.fixture
def floor(tmp_path: Path) -> Floor:
    a_floor(tmp_path / "ground")
    f = Maps(tmp_path).floor()
    assert f
    return f


def soon(what: Callable[[], object], most: float = 10) -> None:
    end = time.monotonic() + most
    while not what():
        assert time.monotonic() < end, "it never happened"
        time.sleep(0.01)


def echo(line: Path) -> list[list[str]]:
    return [[sys.executable, "-c", ECHO, str(line)]]


def test_what_its_told_and_what_it_says() -> None:
    n = Navigator(echo)
    n.tell({"goal": [1, 2]})
    n.tell({"cancel": True})
    news: list[object] = []
    soon(lambda: news.extend(n.heard()) or len(news) == 2)
    assert news == [{"heard": {"goal": [1, 2]}}, {"heard": {"cancel": True}}]
    assert n.alive
    n.close()
    assert not n.alive
    n.tell({"goal": [1, 2]})  # nobody minds
    assert n.ended.wait(10)


def test_it_ends_by_itself() -> None:
    n = Navigator(echo)
    n.tell({"end": True})
    soon(lambda: not n.alive)
    n.close()
    assert n.ended.wait(10)


def test_one_that_wont_end_is_ended(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("robin.interface.navigator.ENDS", 0.2)
    n = Navigator(lambda line: [[sys.executable, "-c", DEAF]], tmp_path)
    soon(lambda: "ready" in (tmp_path / "0.log").read_text())
    n.close()
    assert n.ended.wait(5)
    with pytest.raises(ProcessLookupError):
        os.kill(int((tmp_path / "0.log").read_text().split()[0]), 0)


def test_it_isnt_installed(floor: Floor, tmp_path: Path) -> None:
    with pytest.raises(Missing):
        commands(floor, tmp_path / "way", tmp_path)
    with pytest.raises(Missing):
        to_map(tmp_path / "way", tmp_path)


def test_everything_that_has_to_be_active_is_started(
    floor: Floor, tmp_path: Path
) -> None:
    (tmp_path / ".pixi/envs/default/bin").mkdir(parents=True)
    (tmp_path / ".pixi/envs/default/bin/ros2").touch()
    all_of_it = commands(floor, tmp_path / "way", tmp_path)
    settings = (Path(__file__).parents[2] / "interface/way/finding.yaml").read_text()
    [names] = [x for x in settings.splitlines() if "node_names" in x]
    asked = names.split("[")[1].rstrip("]").split(", ")
    started = {program for _, program in PROGRAMS} | {"barred_server"}
    assert {*asked} == started - {"lifecycle_manager"}
    assert len(all_of_it) == len(PROGRAMS) + 2
    assert str(floor.folder / "home.yaml") in " ".join(all_of_it[2])
    assert "topic_name: barred" in settings and "map_topic: /barred" in settings


def test_his_marks_are_walls_to_the_planner_only(floor: Floor, tmp_path: Path) -> None:
    stairs = Mark(((0, 0), (0.5, 0), (0.5, 0.25), (0, 0.25)))
    with_marks(replace(floor, marks=[stairs]), tmp_path / "barred.yaml")
    walls, cell = drawn(tmp_path / "barred.yaml")
    new = {*walls} - {*floor.drawn}
    assert len(new) == 10 * 5 and {*floor.drawn} <= {*walls} and cell == floor.cell
    assert all(stairs.near(x, y) == 0 for x, y in new)
    assert drawn(floor.folder / "home.yaml")[0] == floor.drawn
