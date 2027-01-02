"""ROS 2, which finds his way: starting it, talking to its bridge, and ending all of it.
It's installed by itself, by interface/way/pixi.toml, and nothing else here needs it.

Its programs only hear each other on this Mac (`ROS_AUTOMATIC_DISCOVERY_RANGE`), and
what they print is thrown away, because it would have the map's places in it.

**They talk through Cyclone DDS, not Fast DDS,** which ROS 2 uses unless it's told
otherwise. It's installed with it. On a busy Mac, programs on Fast DDS stop hearing some
of the others, for good, and without a word: decisions.md 64.
"""

import itertools
import json
import os
import signal
import socket
import subprocess
import tempfile
import threading
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from robin.interface.maps import Floor, picture, save

WAY = Path(__file__).parents[3] / "interface/way"
# Where it's installed, if not here: a second copy of this repository needn't have it.
ROS = Path(os.environ.get("ROBIN_ROS", WAY))
PROGRAMS = (
    ("nav2_map_server", "map_server"),
    ("nav2_amcl", "amcl"),
    ("nav2_planner", "planner_server"),
    ("nav2_controller", "controller_server"),
    ("nav2_behaviors", "behavior_server"),
    ("nav2_bt_navigator", "bt_navigator"),
    ("nav2_lifecycle_manager", "lifecycle_manager"),
)
ENDS = 5.0  # s that they may take to end by themselves
# Each has a network of its own: ROS_DOMAIN_ID, one of these. Those above 166 have ports
# that macOS gives to anybody. Whoever has one holds this port + its number meanwhile.
NETWORKS, HELD = range(20, 160), 47000
STARTED = itertools.count(os.getpid())  # so that one that has just ended isn't next
BEHIND = 200  # messages that may wait for the bridge. More, and it hangs


class Missing(Exception):
    """ROS 2 isn't installed."""


def with_marks(floor: Floor, yaml: Path) -> None:
    """The map again, with his marks filled in, to plan by. He looks for himself on the
    other, or he'd miss walls that aren't there."""
    wide, high, greys, cell, left, low = picture(floor.folder / "home.yaml")
    barred = bytearray(greys)
    for j in range(high) if floor.marks else ():
        for i in range(wide):
            if floor.over(left + (i + 0.5) * cell, low + (high - j - 0.5) * cell):
                barred[j * wide + i] = 0
    save(yaml, wide, high, bytes(barred), cell, left, low)


def _run(ros: Path) -> list[str]:
    if not (ros / ".pixi/envs/default/bin/ros2").exists():
        raise Missing("ROS 2 isn't installed: interface/README.md")
    return ["pixi", "run", "--manifest-path", str(ros / "pixi.toml")]


def to_map(line: Path, ros: Path = ROS) -> list[list[str]]:
    """What makes a map, for mapping.py."""
    run = _run(ros)
    settings = ["--ros-args", "--params-file", str(WAY / "mapping.yaml")]
    slam = ["slam_toolbox", "async_slam_toolbox_node", *settings]
    manager = ["nav2_lifecycle_manager", "lifecycle_manager", *settings]
    return [
        [*run, "python", str(WAY / "bridge.py"), str(line), "mapping"],
        [*run, "ros2", "run", *slam, "-r", "__node:=slam_toolbox"],
        [*run, "ros2", "run", *manager],
    ]


def commands(floor: Floor, line: Path, ros: Path = ROS) -> list[list[str]]:
    """Each program, and what to start it with. `line`'s folder is for this alone."""
    run = _run(ros)
    settings = ["--ros-args", "--params-file", str(WAY / "finding.yaml")]
    barred = line.with_name("barred.yaml")
    with_marks(floor, barred)
    found = [
        [*run, "python", str(WAY / "bridge.py"), str(line)],
        [
            *(*run, "ros2", "run", "nav2_map_server", "map_server", *settings),
            *("-r", "__node:=barred_server", "-p", f"yaml_filename:={barred}"),
        ],
    ]
    for package, program in PROGRAMS:
        its: list[str] = []
        if program == "map_server":
            its = ["-p", f"yaml_filename:={floor.folder / 'home.yaml'}"]
        if program == "bt_navigator":
            its = ["-p", f"default_nav_to_pose_bt_xml:={WAY / 'patient.xml'}"]
        found.append([*run, "ros2", "run", package, program, *settings, *its])
    return found


def network() -> tuple[socket.socket, int]:
    """One that nobody else on this Mac has, and what holds it until it's closed. Two
    on the same one would hear each other's lidar."""
    for _ in NETWORKS:
        its = NETWORKS[next(STARTED) % len(NETWORKS)]
        holds = socket.socket()
        try:
            holds.bind(("127.0.0.1", HELD + its))
        except OSError:
            holds.close()
        else:
            return holds, its
    raise OSError("every network for ROS 2 is taken")


# Reads until whoever started it is gone, however that came about, and ends the rest.
# Over and over, for 5 s at most, until nobody's left: what a program was just starting
# may miss the first KILL, and would run on.
OUTLIVES = """read _
for _ in $(seq 50); do
  some=
  for p in "$@"; do kill -KILL -- "-$p" 2>/dev/null && some=1; done
  [ "$some" ] || exit 0
  sleep 0.1
done"""


class Navigator:
    """A Finder. It never waits for ROS 2, except in `close`, which a thread does."""

    def __init__(
        self,
        start: Callable[[Path], list[list[str]]],
        log: Path | None = None,  # a folder for what they print. Only for trials
    ) -> None:
        self._short = tempfile.TemporaryDirectory(
            dir="/tmp"
        )  # a socket's name is short
        path = Path(self._short.name) / "way"
        self._news: deque[Mapping[str, Any]] = deque()
        self._out: deque[bytes] = deque()
        self._more, self._over = threading.Condition(), False
        self._all: list[subprocess.Popen[bytes]] = []
        self._outlives: subprocess.Popen[bytes] | None = None
        self._listens = socket.socket(socket.AF_UNIX)
        self.ended = threading.Event()  # all of it
        self.ready = False  # it has said so
        self._holds, its = network()
        env = {
            **os.environ,
            "RMW_IMPLEMENTATION": "rmw_cyclonedds_cpp",
            "ROS_DOMAIN_ID": str(its),
            "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
            "ROS_LOG_DIR": str(log or self._short.name),
        }
        try:
            self._listens.bind(str(path))
            self._listens.listen(1)
            for i, command in enumerate(start(path)):
                out = (log / f"{i}.log").open("wb") if log else subprocess.DEVNULL
                self._all.append(
                    subprocess.Popen(
                        command,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=out,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                )
                if not isinstance(out, int):
                    out.close()
            self._outlives = subprocess.Popen(
                ["/bin/sh", "-c", OUTLIVES, "sh", *(str(p.pid) for p in self._all)],
                stdin=subprocess.PIPE,
                start_new_session=True,
            )
        except BaseException:
            self._stop()
            raise
        threading.Thread(target=self._talk, daemon=True).start()

    # ---- a Finder ----

    @property
    def alive(self) -> bool:
        return not self._over and all(p.poll() is None for p in self._all)

    def tell(self, what: Mapping[str, object]) -> None:
        with self._more:
            if self._over:
                return
            if len(self._out) >= BEHIND and "clock" in what:
                return  # there will be another
            self._out.append(json.dumps(what).encode() + b"\n")
            self._more.notify()

    def heard(self) -> Sequence[Mapping[str, Any]]:
        found: list[Mapping[str, Any]] = []
        while self._news:
            found.append(self._news.popleft())
            self.ready |= "ready" in found[-1]
        return found

    def close(self) -> None:
        """At once, as far as anybody here can tell."""
        with self._more:
            self._over = True
            self._more.notify()
        threading.Thread(target=self._stop).start()

    # ---- behind it ----

    def _talk(self) -> None:
        try:
            self._listens.settimeout(60)
            line, _ = self._listens.accept()
            with line:
                line.settimeout(None)
                threading.Thread(target=self._hear, args=(line,), daemon=True).start()
                while True:
                    with self._more:
                        self._more.wait_for(lambda: self._out or self._over)
                        if self._over:
                            line.shutdown(socket.SHUT_RDWR)
                            return
                        all_of_it = b"".join(self._out)
                        self._out.clear()
                    line.sendall(all_of_it)
        except OSError:
            self._over = True  # `alive` says so

    def _hear(self, line: socket.socket) -> None:
        try:
            with line.makefile("rb") as lines:
                for one in lines:
                    self._news.append(json.loads(one))
        except OSError, ValueError:
            pass
        self._over = True

    def _stop(self) -> None:
        for how in signal.SIGTERM, signal.SIGKILL:
            for p in self._all:
                try:
                    os.killpg(p.pid, how)
                except ProcessLookupError, PermissionError:
                    pass  # it has ended already
            for p in self._all:
                try:
                    p.wait(ENDS)
                except subprocess.TimeoutExpired:
                    pass
        if self._outlives:
            self._outlives.communicate()  # there's nobody left for it to end
        self._listens.close()
        self._holds.close()
        self._short.cleanup()
        self.ended.set()


def navigate(floor: Floor) -> Navigator:
    """What `HisLegs` is given."""
    return Navigator(lambda line: commands(floor, line))
