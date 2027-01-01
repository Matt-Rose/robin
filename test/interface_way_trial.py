"""Order 65: can he find his way? With ROS 2, on the owner's Mac.

    pixi run interface-way map FOLDER --hard ordinary --seed 1
    pixi run interface-way drive FOLDER --hard ordinary --seed 2 --trips 10
    pixi run interface-way send FOLDER --hard ordinary --seed 3 --trips 10

`map`: somebody walks him round the invented home, and ROS 2 makes a map of it. FOLDER
gets the map, what each program said, and how far the map is from the truth.

`lose`: he's told wrongly where he is on that map. How well does what he sees fit then?

`drive`: he finds his own way on the map that's in FOLDER, from place to place. A trip
counts if he really is there, whatever he believes.

`send`: the same, but as his mind does it (order 78): `Legs` in between.py is told the
name of a place, and half of the hall is marked as somewhere that he may not go. With
`--furniture`, low tables, chairs and a bed come, go and move between two trips (order
75), and nothing is marked.

`come`: somebody stands somewhere in sight and asks him over (order 82). He's pointed at
them in a still, as far out as a real Claude was, and sent again if he could only go
part of the way. A trip counts if he stops 0.7 to 1.5 m from them, and touches nothing.
"""

import argparse
import json
import math
import os
import random
import re
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path

from interface_home import DOOR, PLACES, ROUND, Moves, home, passable
from interface_legs import LENS, SENT, aimed
from interface_way_sim import (
    EASY,
    NASTY,
    ORDINARY,
    STALLS,
    Hard,
    Hardly,
    Pace,
    Runners,
    Spot,
    Surprises,
    Way,
)
from room import Leg, Room, Step, Upright, Wall

from robin.between import Going, Why
from robin.body.wire import Clear, Eye, FromMac, Gyro, InFront, Slice, Wheels
from robin.interface.legs import PUSHING, STEP, HisLegs
from robin.interface.mapping import Mapper
from robin.interface.maps import WIDE, Floor, Maps, Mark, Stands
from robin.interface.navigator import ROS, WAY, Navigator, commands, network, to_map
from robin.interface.way import Plan
from robin.interface.where import Held

AT = str(ROS / "pixi.toml")
HARD: Mapping[str, Hard] = {
    "easy": EASY,
    "ordinary": ORDINARY,
    "nasty": NASTY,
    "stalls": STALLS,
}
SEEN = 186  # mm. What the lidar can see
TIMES = 5.0  # as fast as real time
CLOSE = 0.3  # m from the place that he was sent to
# m by which his map lies beside the invented home, and he beside where he thinks he is.
# In a real home his places are on his own map, so there it counts for nothing.
SHIFT = 0.05
LONG = 240.0  # s of his that a trip may take
MANAGER = "lifecycle_manager"
RESET, STARTUP = 3, 0  # what it can be asked for
NEAR = 90  # mm: a thing that has a mark this near is on the map


class Ros:
    """ROS 2's programs, each in its own folder's log, and apart from any others."""

    def __init__(self, folder: Path, domain: int) -> None:
        self._folder, self._all = folder, list[subprocess.Popen[bytes]]()
        self._env = {
            **os.environ,
            "RMW_IMPLEMENTATION": "rmw_cyclonedds_cpp",
            "ROS_DOMAIN_ID": str(domain),
            "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
            "ROS_LOG_DIR": str(folder / "ros"),
        }

    def start(self, name: str, *command: str) -> subprocess.Popen[bytes]:
        with (self._folder / f"{name}.log").open("wb") as log:
            started = subprocess.Popen(
                ["pixi", "run", "--manifest-path", AT, *command],
                env=self._env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        self._all.append(started)
        return started

    def node(self, package: str, program: str, *more: str) -> subprocess.Popen[bytes]:
        return self.start(program, "ros2", "run", package, program, *more)

    def do(self, *command: str) -> str:
        done = subprocess.run(
            ["pixi", "run", "--manifest-path", AT, *command],
            env=self._env,
            capture_output=True,
            text=True,
            timeout=40,
        )
        return (done.stdout + done.stderr).strip()

    def uses(self) -> tuple[int, float]:
        """KB of memory, and s of the processor so far."""
        ours, kb, busy = {str(p.pid) for p in self._all}, 0, 0.0
        for line in subprocess.run(
            ["ps", "-axo", "pgid=,rss=,time="],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines():
            group, memory, took = line.split()
            if group in ours:
                kb += int(memory)
                minutes, seconds = took.rsplit(":", 1)
                hours, _, rest = minutes.rpartition(":")
                busy += 3600 * int(hours or 0) + 60 * int(rest) + float(seconds)
        return kb, busy

    def stop(self) -> None:
        for p in self._all:
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError, PermissionError:
                pass  # it has ended already
        for p in self._all:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
            # What it started may take no notice of the first request.
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError, PermissionError:
                pass


@contextmanager
def together(
    folder: Path, seed: int, hard: Hard, door: float
) -> Generator[tuple[Ros, Way]]:
    folder.mkdir(parents=True, exist_ok=True)
    holds, its = network()
    ros = Ros(folder, its)
    # The name of a socket may only be 104 long.
    with tempfile.TemporaryDirectory(dir="/tmp") as short:
        try:
            bridge = str(WAY / "bridge.py")
            way = Way(
                seed,
                Path(short) / "way",
                lambda p: void(ros.start("bridge", "python", bridge, str(p))),
                hard,
                door,
            )
            way.set_off()
            way.w.mac.going = 0, 0
            yield ros, way
        finally:
            ros.stop()
            holds.close()


def void(_: object) -> None:
    pass


def make_map(
    folder: Path, seed: int, hard: Hard, times: float, door: float
) -> dict[str, object]:
    """As `interface-map` does, with somebody who steers well."""
    sim = Hardly(seed, hard, door)
    logs = folder / "map"
    logs.mkdir(parents=True, exist_ok=True)
    navigator = Navigator(to_map, logs)
    mapper = Mapper(navigator, sim.w.clock)
    pace = Pace(1, sim.w.clock)

    def run(steps: int) -> None:
        for _ in range(steps):
            sim.make_it_hard()
            sim.w.run(10)
            heard, sim.w.mac.heard = sim.w.mac.heard, []
            for m in heard:
                mapper.hear(m)
            mapper.tick()
            pace.wait()

    try:
        sim.set_off()
        sim.w.mac.going = 0, 0
        while not mapper.ready:
            if not navigator.alive or sim.w.clock() > 200:
                raise SystemExit(f"ROS 2 won't start: {logs}")
            run(10)
        pace, began = Pace(times, sim.w.clock), sim.w.clock()
        for place in ROUND:
            for _ in range(15_000):
                if sim.by_hand(*place):
                    break
                run(1)
            else:
                raise SystemExit(f"He never got to {place}. He's at {sim.pose}.")
        sim.w.mac.going = 0, 0
        run(300)
        stands = mapper.save(folder)
        x, y, heading = sim.pose
        assert stands
    finally:
        navigator.close()
        navigator.ended.wait(20)
    return {
        "seconds": round(sim.w.clock() - began),
        "thinks_he_is_off_mm": round(1000 * math.hypot(x - stands.x, y - stands.y)),
        "and_turned_degrees": round(math.degrees(heading - stands.heading), 1),
        **score(folder / "home.yaml", door),
    }


def drive(
    folder: Path,
    seed: int,
    hard: Hard,
    times: float,
    trips: int,
    surprises: bool,
    what: str,
    via: str,
) -> dict[str, object]:
    settings = str(WAY / "finding.yaml")
    logs = folder / f"drive-{seed}"
    r = random.Random(seed)
    drawn = [(x / 1000, y / 1000) for x, y in marks(folder / "home.yaml")[0]]
    door = json.loads(next(folder.glob("map-*.json")).read_text())["door"]
    with together(logs, seed, hard, door) as (ros, way):
        pace = Pace(times, way.w.clock)

        new = Surprises(way) if surprises else None

        def run(steps: int) -> None:
            for _ in range(steps):
                way.obey()
                if new:
                    new.step()
                way.step()
                pace.wait()

        def look(steps: int) -> None:
            for _ in range(steps):
                way.look_round()
                way.step()
                pace.wait()

        look(50)
        more = "--ros-args", "--params-file", settings
        yaml = f"yaml_filename:={folder / 'home.yaml'}"
        ros.node("nav2_map_server", "map_server", *more, "-p", yaml)
        # The planner's map, which has no marks on it here.
        ros.start(
            "barred_server",
            *("ros2", "run", "nav2_map_server", "map_server", *more),
            *("-r", "__node:=barred_server", "-p", yaml),
        )
        for package, program in (
            ("nav2_amcl", "amcl"),
            ("nav2_planner", "planner_server"),
            ("nav2_controller", "controller_server"),
            ("nav2_behaviors", "behavior_server"),
            ("nav2_bt_navigator", "bt_navigator"),
            ("nav2_lifecycle_manager", MANAGER),
        ):
            tree = f"default_nav_to_pose_bt_xml:={WAY / 'patient.xml'}"
            its = ["-p", tree] if program == "bt_navigator" else []
            if program == "amcl":  # nobody else says here where he is
                its = ["-p", "tf_broadcast:=true"]
            ros.node(package, program, *more, *its)
        if what == "lose":
            return lose(way, Plan(drawn), r, look)
        # Somebody says roughly where he is, until he agrees.
        plan, told, asked = Plan(drawn), 0, 0
        end = time.monotonic() + 60
        while not way.last or not plan.knows(way.last, way.on_map.place(way.last.at)):
            if time.monotonic() > end:
                raise SystemExit(f"He never found himself on the map: {logs}")
            x, y, heading = (v + r.gauss(0, 0.1) for v in way.pose)
            way.tell(here=[way.odometry.newest, x, y, heading, 0.3])
            told += 1
            look(400)
        end = time.monotonic() + 90
        while "Managed nodes are active" not in (log := said(logs / f"{MANAGER}.log")):
            if time.monotonic() > end:
                raise SystemExit(f"Navigation won't start: {logs}")
            if log.count("Aborting bringup") > asked:
                # On a busy Mac one of them answers too late, and it doesn't try again.
                asked += 1
                for i, command in enumerate((RESET, STARTUP)):
                    again = ros.start(
                        f"again-{asked}-{i}",
                        *("ros2", "service", "call", f"/{MANAGER}/manage_nodes"),
                        "nav2_msgs/srv/ManageLifecycleNodes",
                        f"{{command: {command}}}",
                    )
                    while again.poll() is None and time.monotonic() < end:
                        look(50)
            look(50)
        (_, before), since = ros.uses(), time.monotonic()
        found: list[dict[str, object]] = []
        last = ""
        for _ in range(trips):
            others = [p for p in PLACES if p != last]
            last = via if via and last != via else r.choice(others)
            found.append({"to": last, **trip(way, PLACES[last], run, new)})
            print(json.dumps(found[-1]), flush=True)
        kb, busy = ros.uses()
        share = (busy - before) / (time.monotonic() - since)
    there = sum(bool(t["there"]) for t in found)
    return {
        "told_where_he_is": told,
        "started_again": asked,
        "there": there,
        "of": trips,
        "memory_mb": kb // 1024,
        "cores": round(share, 2),
        "trips": found,
    }


HALL = Mark(((3.6, 0.1), (4.2, 0.1), (4.2, 0.6), (3.6, 0.6)))  # half of its width


class Sent:
    """The simulated Robin, with `HisLegs` and the real ROS 2 at the Mac's end."""

    name = "robin-1"

    def __init__(self, logs: Path, seed: int, hard: Hard, door: float) -> None:
        self.sim = Hardly(seed, hard, door)
        self.maps = Maps(logs / "maps")
        self.went: list[Going] = []
        self.finders: list[Navigator] = []
        self._logs = logs

        def finder(floor: Floor) -> Navigator:
            self.finders.append(Navigator(lambda line: commands(floor, line), logs))
            return self.finders[-1]

        def fail(e: BaseException) -> None:
            raise e

        self.legs = HisLegs(
            self.maps.floor,
            finder,
            self.sim.w.clock,
            lambda s: void(self.maps.change("ground", stands=s)),
            fail,
        )
        self.legs.tells(self.went.append)
        self.nearest = math.inf  # to the mark
        self.under: dict[str, int] = {}  # how often he wanted to go under each
        self._under, self._free = "", 0.0
        self.pushed = 0  # times that he only stopped because he pushed on something
        self._pushes = False
        self.w = self.sim.w
        self.w.run(1200)
        self.legs.here(self)
        self.legs.allow(True)
        self.steps(100)

    def say(self, m: FromMac) -> None:
        self.w.mac.say(m)

    def steps(self, n: int) -> None:
        for _ in range(n):
            self.sim.make_it_hard()
            self.w.run(10)
            heard, self.w.mac.heard = self.w.mac.heard, []
            for m in heard:
                if isinstance(m, Wheels | Gyro | Slice | InFront):
                    self.legs.hear(m)
            if self.w.ms % round(1000 * STEP) == 0:
                self.legs.tick()
            x, y, _ = self.sim.pose
            self.nearest = min(self.nearest, HALL.near(x, y))
            self._look_under()

    def _look_under(self) -> None:
        """Does the safety controller hold him in front of something that the lidar
        looks under? Once more counts after he has been free of it for 1 s."""
        now, w = self.w.clock(), self.legs.told
        if self.w.ms % 50 or w is None:
            return
        pushes = PUSHING in w.because
        self.pushed += pushes and not self._pushes
        self._pushes = pushes
        name = ""
        if "obstacle" in w.limits and w.clear_mm < 80 and self.legs.going:
            x, y, heading = self.sim.pose
            ahead = 88 + w.clear_mm
            fronts = [
                (
                    1000 * x + ahead * math.cos(heading) - side * math.sin(heading),
                    1000 * y + ahead * math.sin(heading) + side * math.cos(heading),
                )
                for side in range(-230, 231, 46)
            ]
            for thing, pieces in self.w.lidar.room.things():
                over = [
                    p for p in pieces if not isinstance(p, Step) and p.bottom > SEEN
                ]
                if any(p.off(*f) < 60 for p in over for f in fronts):
                    name = thing
        if name:
            if name != self._under or now - self._free > 1:
                self.under[name] = self.under.get(name, 0) + 1
            self._under, self._free = name, now


def mapped(folder: Path, logs: Path, marks: list[Mark]) -> None:
    """The map, with its places named and marked, as an adult does it on a page. Each
    run has its own: he writes there where he stands, and another run beside this one
    would tell him that he stands where its own Robin does. It has happened."""
    shutil.rmtree(logs / "maps", ignore_errors=True)
    ground = logs / "maps/ground"
    ground.mkdir(parents=True)
    for kind in "yaml", "pgm":
        (ground / f"home.{kind}").write_bytes((folder / f"home.{kind}").read_bytes())
    named = {k: (x / 1000, y / 1000) for k, (x, y) in PLACES.items()}
    Maps(logs / "maps").change(
        "ground", places=named, marks=marks, stands=Stands(0.1, -0.1, 0.1)
    )


def send(
    folder: Path,
    seed: int,
    hard: Hard,
    times: float,
    trips: int,
    surprises: bool,
    furniture: bool,
    odd: bool,
    people: bool,
) -> dict[str, object]:
    logs = folder / f"send-{seed}"
    logs.mkdir(parents=True, exist_ok=True)
    mapped(folder, logs, [] if furniture or odd else [HALL])
    door = json.loads(next(folder.glob("map-*.json")).read_text())["door"]
    r = random.Random(seed)
    s = Sent(logs, seed, hard, door)
    new = Surprises(s.sim) if surprises else None
    if people:
        new = Runners(s.sim, seed)
    # ROS 2 takes as long to start however fast the clock runs.
    pace, robot = Pace(1, s.w.clock), s.w.pico
    assert robot
    moves = Moves(s.sim.w.lidar.room, seed, odd) if furniture or odd else None
    found: list[dict[str, object]] = []
    last = ""
    try:
        for _ in range(trips):
            last = r.choice([p for p in PLACES if p != last])
            x, y, _ = s.sim.pose
            at = 1000 * x, 1000 * y
            new_there = moves.some(*at) if moves else []
            # Clearly a way, clearly none, or so tight that either will do.
            room = s.sim.w.lidar.room
            ways = [passable(room, at, PLACES[last], c) for c in (300, 236)]
            s.under.clear()
            s.pushed = 0
            came = dict(new.came) if isinstance(new, Runners) else {}
            began, on_the_way, first = s.w.clock(), 0.0, len(s.went)
            told_at: list[list[object]] = []  # what he was trying, when and where
            assert s.legs.go(last) is None, s.legs.cant()
            while s.legs.going:
                if new:
                    new.step()
                s.steps(1)
                pace.wait()
                for g in s.went[first + len(told_at) :]:
                    x, y, h = s.sim.pose
                    q = g.search
                    how = [q.trying.name, q.ahead and q.ahead.name] if q else [None] * 2
                    where = round(1000 * x), round(1000 * y), round(math.degrees(h))
                    told_at.append([round(s.w.clock() - began), *how, *where])
                if not on_the_way and len(s.went) > first:
                    on_the_way = s.w.clock() - began
                if s.finders[0].ready and pace.times != times:
                    pace = Pace(times, s.w.clock)
            x, y, _ = s.sim.pose
            tx, ty = PLACES[last]
            off = math.dist((x, y), (tx / 1000, ty / 1000))
            why, told = s.went[-1].why, s.legs.told
            found.append(
                {
                    "to": last,
                    "there": why is None and off < CLOSE + SHIFT,
                    "why": why and why.name,
                    "off_mm": round(1000 * off),
                    "seconds": round(s.w.clock() - began),
                    "found_himself_after": round(on_the_way, 1),
                    "because": told.because if told else (),
                    "nearest_mark_mm": round(1000 * s.nearest),
                    "touched": {k: round(v) for k, v in robot.touched.items()},
                    "a_way": "yes" if ways[0] else "tight" if ways[1] else "no",
                    "asked_under": dict(s.under),
                    "pushed": s.pushed,
                    "people": {k: new.came[k] - n for k, n in came.items()}
                    if isinstance(new, Runners)
                    else {},
                    "new": new_there,
                    "searched": told_at[1:],
                }
            )
            print(json.dumps(found[-1]), flush=True)
            if why in (Why.STOPPED, Why.BUTTON):
                # Somebody looks, and lets him go on.
                s.legs.clear(s.legs.stop_number)
            s.steps(100)
    finally:
        s.legs.close()
        for f in s.finders:
            f.ended.wait(20)
    return {
        "there": sum(bool(t["there"]) for t in found),
        "of": trips,
        "right": sum(
            t["a_way"] == "tight" or bool(t["there"]) == (t["a_way"] == "yes")
            for t in found
        ),
        "never_on_the_mark": s.nearest >= WIDE - 0.004,
        "nearest_mark_mm": round(1000 * s.nearest),
        "trips": found,
    }


def in_sight(room: Room, a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Is there no wall between the two, as high as his eyes? In mm."""
    (x1, y1), (x2, y2) = a, b
    for _, pieces in room.things():
        for p in pieces:
            if not isinstance(p, Wall) or not p.bottom <= 380 < p.top:
                continue
            dx, dy, ex, ey = x2 - x1, y2 - y1, p.x2 - p.x1, p.y2 - p.y1
            across = dx * ey - dy * ex
            if abs(across) < 1e-9:
                continue
            t = ((p.x1 - x1) * ey - (p.y1 - y1) * ex) / across
            u = ((p.x1 - x1) * dy - (p.y1 - y1) * dx) / across
            if 0 <= t <= 1 and 0 <= u <= 1:
                return False
    return True


def pointed_at(s: Sent, r: random.Random, x: float, y: float) -> tuple[int, Spot]:
    """A still with his head that way, and where a Claude says that they stand. By the
    test of pointing (decisions.md 86): 9 times in 10 within 1.2 degrees up or down and
    1.1 to the side, and up to 3.9 and 3.3 otherwise."""
    hx, hy, heading = s.sim.pose
    c, n = math.cos(heading), math.sin(heading)
    dx, dy = x / 1000 - hx, y / 1000 - hy
    ahead, left = dx * c + dy * n, dy * c - dx * n
    turned = math.degrees(math.atan2(left, ahead))
    u, v = aimed(ahead, left, turned)
    far = r.random() < 0.05
    one = 500 * math.radians(1)  # pixels for each degree
    u += r.gauss(0, 1.6 if far else 0.67) * one
    v += r.gauss(0, 2.0 if far else 0.73) * one
    held = Held((-10, 0, turned), 0, True, False)
    at = s.w.clock()
    return s.legs.took(Eye.RIGHT, held, LENS, SENT, at), (u, v)


def come(
    folder: Path, seed: int, hard: Hard, times: float, trips: int
) -> dict[str, object]:
    logs = folder / f"come-{seed}"
    logs.mkdir(parents=True, exist_ok=True)
    mapped(folder, logs, [])
    door = json.loads(next(folder.glob("map-*.json")).read_text())["door"]
    r = random.Random(seed)
    s = Sent(logs, seed, hard, door)
    room, robot = s.sim.w.lidar.room, s.w.pico
    assert robot
    pace = Pace(1, s.w.clock)
    found: list[dict[str, object]] = []
    tries = 0
    try:
        # He may end up facing a wall, with every place to stand behind him, where his
        # neck doesn't reach. Then there are fewer trips, and "of" says how many.
        while len(found) < trips and tries < 2000:
            tries += 1
            x, y, _ = s.sim.pose
            here = 1000 * x, 1000 * y
            a, far = r.uniform(-math.pi, math.pi), r.uniform(1400, 5000)
            if not abs(math.degrees(a)) <= 120:
                continue
            a += s.sim.pose[2]
            at = here[0] + far * math.cos(a), here[1] + far * math.sin(a)
            inside = passable(room, here, at, 300)
            if not inside or not in_sight(room, here, at):
                continue
            tries = 0
            # Two legs, and a body above them.
            side = r.uniform(0, math.pi)
            i, j = 90 * math.cos(side), 90 * math.sin(side)
            legs = [Leg(at[0] + k * i, at[1] + k * j, 50, 0, 700) for k in (-1, 1)]
            room.put("somebody", *legs, Leg(*at, 140, 700, 1100))
            began, sets_off, looks, why = s.w.clock(), 0.0, 0, None
            while looks < 4:
                looks += 1
                still, spot = pointed_at(s, r, *at)
                why = s.legs.go_to(still, *spot, "them", True)
                if why:
                    break
                while s.legs.going:
                    s.steps(1)
                    pace.wait()
                    if not sets_off and math.dist(s.sim.pose[:2], (x, y)) > 0.05:
                        sets_off = s.w.clock() - began
                    if s.finders[0].ready and pace.times != times:
                        pace = Pace(times, s.w.clock)
                why = s.went[-1].why
                if why or not s.went[-1].part:
                    break
            x, y, _ = s.sim.pose
            off = math.dist((1000 * x, 1000 * y), at)
            told = s.legs.told
            found.append(
                {
                    "far_mm": round(far),
                    "off_mm": round(off),
                    "right": why is None and 700 <= off <= 1500,
                    "why": why and why.name,
                    "looks": looks,
                    "set_off_after": round(sets_off, 1),
                    "seconds": round(s.w.clock() - began),
                    "because": told.because if told else (),
                    "touched": {k: round(v) for k, v in robot.touched.items()},
                }
            )
            print(json.dumps(found[-1]), flush=True)
            if why in (Why.STOPPED, Why.BUTTON):
                s.legs.clear(s.legs.stop_number)
            room.take("somebody")
            s.steps(100)
    finally:
        s.legs.close()
        for f in s.finders:
            f.ended.wait(20)
    return {
        "right": sum(bool(t["right"]) for t in found),
        "of": len(found),
        "trips": found,
    }


def lose(
    way: Way, plan: Plan, r: random.Random, look: Callable[[int], None]
) -> dict[str, object]:
    """Tells him wrongly where he is, again and again. Can he say that he's lost?"""
    end = time.monotonic() + 30
    while way.thinks is None:
        if time.monotonic() > end:
            raise SystemExit("He never found himself on the map.")
        way.tell(here=[way.odometry.newest, *way.pose, 0.3])
        look(200)
    found: list[list[float]] = []
    for i in range(30):
        x, y, heading = way.pose
        by = 0.1 + 0.02 * i  # m and radians
        x, y, heading = x + r.gauss(0, by), y + r.gauss(0, by), heading + r.gauss(0, by)
        way.tell(here=[way.odometry.newest, x, y, heading, 0.3])
        look(400)
        scan = way.last
        thinks = scan and way.on_map.place(scan.at)
        if scan and thinks:
            x, y, heading = way.pose
            off = 1000 * math.hypot(x - thinks.x, y - thinks.y)
            turned = math.degrees(math.remainder(heading - thinks.heading, math.tau))
            found.append(
                [round(off), round(turned, 1), round(plan.fits(scan, thinks), 2)]
            )
    return {"off_mm_turned_degrees_fits": sorted(found)}


def ended(way: Way) -> str:
    """By his own account, or "" so far."""
    return way.done


def said(log: Path) -> str:
    return log.read_text(errors="replace") if log.exists() else ""


def trip(
    way: Way,
    to: tuple[float, float],
    run: Callable[[int], None],
    new: Surprises | None,
) -> dict[str, object]:
    """Until he says that he's there, or gives up, or has had long enough."""
    way.done, began, robot = "", way.w.clock(), way.w.pico
    assert robot
    x0, y0, _ = way.pose
    lost, stops = 0.0, list[str]()
    stood, since, held = (x0, y0), began, list[str]()
    way.tell(goal=[to[0] / 1000, to[1] / 1000])
    while not ended(way) and way.w.clock() - began < LONG:
        run(10)
        x, y, _ = way.pose
        if math.dist((x, y), stood) > 0.05:
            stood, since = (x, y), way.w.clock()
        elif way.w.clock() - since > 10 and way.told:
            # Why he isn't getting on, for whoever reads the figures.
            since, m = way.w.clock(), way.told
            held.append(
                f"asked {way.wanted}, {m.state} {m.waits} {list(m.limits)}"
                f" {m.clear_mm} mm clear. He's at {x:.2f}, {y:.2f},"
                f" {math.degrees(way.pose[2]):.0f}. They: {new and new.where}"
            )
        if thinks := way.thinks:
            lost = max(lost, math.hypot(x - thinks.x, y - thinks.y))
        if way.told and way.told.stop:
            stops += way.told.because
            break
    end = ended(way) or ("stopped" if stops else "too slow")
    if stops:
        # Somebody looks, and moves him clear. That trip is lost.
        way.tell(goal=[x0, y0])
        way.w.mac.say(Clear(way.w.mac.seen, way.told.stop if way.told else 0))
        run(200)
    run(50)
    x, y, _ = way.pose
    off = math.dist((x, y), (to[0] / 1000, to[1] / 1000))
    return {
        "there": end == "there" and off < CLOSE,
        "end": end,
        "off_mm": round(1000 * off),
        "seconds": round(way.w.clock() - began),
        "metres": round(math.dist((x0, y0), (x, y)), 1),
        "lost_mm": round(1000 * lost),
        "stops": stops,
        "held": held,
        "touched": {k: round(v) for k, v in robot.touched.items()},
    }


def marks(file: Path) -> tuple[list[tuple[float, float]], float]:
    """The middle of each filled cell, in mm from where he began, and a cell's size."""
    about = file.read_text()
    [size] = re.findall(r"resolution: ([\d.]+)", about)
    [(left, low)] = re.findall(r"origin: \[([-\d.]+), ([-\d.]+)", about)
    data = file.with_suffix(".pgm").read_bytes()
    head = re.match(rb"P5\s+(?:#.*\n)?\s*(\d+)\s+(\d+)\s+(\d+)\s", data)
    assert head
    wide, high, cell = int(head[1]), int(head[2]), 1000 * float(size)
    x0, y0 = 1000 * float(left), 1000 * float(low)
    return [
        (x0 + (i % wide + 0.5) * cell, y0 + (high - 1 - i // wide + 0.5) * cell)
        for i, v in enumerate(data[head.end() :])
        if v < 90
    ], cell


def laid_over(
    drawn: list[tuple[float, float]], real: list[Upright]
) -> tuple[float, float, float]:
    """How to move and turn the map so that it lies on the real home as well as it can.
    Where a map has its zero says nothing about how good it is: it's wherever he stood
    when it began, give or take."""
    some = drawn[:: max(1, len(drawn) // 400)]

    def off(by: tuple[float, float, float]) -> float:
        return sum(
            min(min(abs(p.off(*m)) for p in real), 200.0) for m in moved(some, by)
        )

    best = 0.0, 0.0, 0.0
    least = off(best)
    step = 32.0  # mm, and as many mm at 4 m from the middle for the turn
    while step >= 1:
        for i, way in ((i, way) for i in range(3) for way in (-step, step)):
            new = list(best)
            new[i] += way / 4000 if i == 2 else way
            tried = new[0], new[1], new[2]
            if (now := off(tried)) < least:
                best, least = tried, now
                break
        else:
            step /= 2
    return best


def moved(
    marks: list[tuple[float, float]], by: tuple[float, float, float]
) -> list[tuple[float, float]]:
    c, s = math.cos(by[2]), math.sin(by[2])
    return [(by[0] + x * c - y * s, by[1] + x * s + y * c) for x, y in marks]


def score(file: Path, door: float) -> dict[str, object]:
    drawn, cell = marks(file)
    room = home(door)
    real: list[Upright] = [p for p in room.at(SEEN) if not isinstance(p, Step)]
    by = laid_over(drawn, real)
    filled = moved(drawn, by)
    off = sorted(min(abs(p.off(*m)) for p in real) for m in filled)
    cells = {(round(x / cell), round(y / cell)) for x, y in filled}
    reach = range(-round(NEAR / cell), round(NEAR / cell) + 1)

    def there(x: float, y: float) -> bool:
        i, j = round(x / cell), round(y / cell)
        return any((i + a, j + b) in cells for a in reach for b in reach)

    found: dict[str, int] = {}
    for name, pieces in room.things():
        points: list[tuple[float, float]] = []
        for p in pieces:
            if isinstance(p, Step) or not p.bottom <= SEEN <= p.top:
                continue
            if isinstance(p, Leg):
                points.append((p.x, p.y))
            else:
                n = max(2, int(math.hypot(p.x2 - p.x1, p.y2 - p.y1) / 50))
                points += [
                    (p.x1 + (p.x2 - p.x1) * k / n, p.y1 + (p.y2 - p.y1) * k / n)
                    for k in range(n + 1)
                ]
        found[name] = 100 * sum(there(*p) for p in points) // len(points)
    return {
        "marks": len(off),
        "moved_mm": round(math.hypot(*by[:2])),
        "turned_degrees": round(math.degrees(by[2]), 1),
        "off_middle_mm": round(off[len(off) // 2]),
        "off_95_mm": round(off[int(0.95 * len(off))]),
        "off_worst_mm": round(off[-1]),
        "on_the_map_percent": found,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("what", choices=["map", "drive", "lose", "send", "come"])
    p.add_argument("folder", type=Path)
    p.add_argument("--hard", choices=[*HARD], default="ordinary")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--times", type=float, default=TIMES, help="as fast as real time")
    p.add_argument(
        "--surprises", action="store_true", help="a moved chair, and somebody walking"
    )
    p.add_argument("--furniture", action="store_true", help="some of it moves, by seed")
    p.add_argument("--odd", action="store_true", help="and is of other shapes too")
    p.add_argument("--people", action="store_true", help="who don't watch out for him")
    p.add_argument("--door", type=float, default=DOOR, help="mm, for a map")
    p.add_argument("--delay", type=int, help="ms each way, in place of --hard's")
    p.add_argument("--via", default="", help="there on every other trip")
    p.add_argument("--trips", type=int, default=10)
    a = p.parse_args()
    folder = a.folder.resolve()
    hard = HARD[a.hard]
    if a.delay is not None:
        hard = replace(hard, delay=a.delay)
    found = {"hard": a.hard, "seed": a.seed, **asdict(hard)}
    if a.what == "map":
        found["door"] = a.door
        found |= make_map(folder, a.seed, hard, a.times, a.door)
    elif a.what == "send":
        more = a.surprises, a.furniture, a.odd, a.people
        found |= send(folder, a.seed, hard, a.times, a.trips, *more)
    elif a.what == "come":
        found |= come(folder, a.seed, hard, a.times, a.trips)
    else:
        found |= drive(
            folder, a.seed, hard, a.times, a.trips, a.surprises, a.what, a.via
        )
    name = f"{a.what}-{a.seed}.json"
    (folder / name).write_text(json.dumps(found, indent=1) + "\n")
    print(json.dumps(found))


if __name__ == "__main__":
    main()
