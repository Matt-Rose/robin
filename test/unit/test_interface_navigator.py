"""Starting ROS 2, talking to it, and ending it, with a small program in its place."""

import itertools
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from interface_maps import a_floor

from robin.interface.maps import Floor, Maps, Mark, drawn
from robin.interface.navigator import (
    OUTLIVES,
    PROGRAMS,
    Missing,
    Navigator,
    commands,
    network,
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


def soon(what: Callable[[], object], most: float = 60) -> None:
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


def test_each_has_a_network_of_its_own_and_none_goes_deaf(tmp_path: Path) -> None:
    """The one before may still be ending. And with ROS 2's usual library, Fast DDS, its
    programs stopped hearing each other on a busy Mac."""
    names = "RMW_IMPLEMENTATION", "ROS_DOMAIN_ID", "ROS_AUTOMATIC_DISCOVERY_RANGE"
    says = f"import os\nprint(*(os.environ[n] for n in {names}), flush=True)"
    found: list[list[str]] = []
    for i in range(2):
        log = tmp_path / str(i)
        log.mkdir()
        n = Navigator(lambda _: [[sys.executable, "-c", says]], log)
        soon(lambda log=log: (log / "0.log").read_text().endswith("\n"))
        found.append((log / "0.log").read_text().split())
        n.close()
        assert n.ended.wait(10)
    [one, first, here], [other, second, _] = found
    assert one == other == "rmw_cyclonedds_cpp" and here == "LOCALHOST"
    assert first != second and all(0 < int(d) <= 166 for d in (first, second))


def test_two_programs_never_share_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each counts for itself. Two trials side by side once landed on the same, and each
    heard the other's lidar."""
    monkeypatch.setattr("robin.interface.navigator.STARTED", itertools.count(7))
    one, first = network()
    monkeypatch.setattr("robin.interface.navigator.STARTED", itertools.count(7))
    other, second = network()
    assert first != second
    one.close()
    other.close()
    monkeypatch.setattr("robin.interface.navigator.STARTED", itertools.count(7))
    again, third = network()
    again.close()
    assert third == first  # it's free again


def test_it_ends_by_itself() -> None:
    n = Navigator(echo)
    n.tell({"end": True})
    soon(lambda: not n.alive)
    n.close()
    assert n.ended.wait(10)


DIES = """
import sys
from pathlib import Path
from robin.interface.navigator import Navigator
n = Navigator(lambda line: [["/bin/sh", "-c", "trap '' TERM HUP; sleep 600 & wait"]])
print(n._all[0].pid, flush=True)
sys.stdin.read()
"""


def test_if_robins_program_is_killed_they_end_too() -> None:
    """96 of them once ran on for an hour after a trial had been broken off."""
    him = subprocess.Popen(
        [sys.executable, "-c", DIES], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    assert him.stdout
    its = int(him.stdout.readline())
    os.killpg(its, 0)
    him.kill()
    him.communicate()

    def gone() -> bool:
        try:
            os.killpg(its, 0)
        except ProcessLookupError, PermissionError:
            return True
        return False

    try:
        soon(gone, 30)  # much less than they sleep, or they'd end by themselves
    finally:
        if not gone():
            os.killpg(its, signal.SIGKILL)


def test_what_the_first_kill_misses_gets_another(tmp_path: Path) -> None:
    """A program that's just starting another: that one ran on, 12 times in 3,500."""
    its = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True)
    missed = tmp_path / "missed"
    first = 'kill() { [ -e "$M" ] && command kill "$@" || : > "$M"; }\n'
    subprocess.run(
        ["/bin/sh", "-c", first + OUTLIVES, "sh", str(its.pid)],
        env={**os.environ, "M": str(missed)},
        stdin=subprocess.DEVNULL,
        timeout=60,
    )
    assert missed.exists()
    try:
        assert its.wait(10) == -signal.SIGKILL
    finally:
        its.kill()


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
    walls, grid = drawn(tmp_path / "barred.yaml")
    new = {*walls} - {*floor.drawn}
    assert len(new) == 10 * 5 and {*floor.drawn} <= {*walls} and grid.cell == floor.cell
    assert all(stairs.near(x, y) == 0 for x, y in new)
    assert drawn(floor.folder / "home.yaml")[0] == floor.drawn
