"""His own reckoning, over a whole walk round the invented home. No ROS 2: only what's
handed to it."""

import math
import socket
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from interface_home import ROUND, home
from interface_way_sim import Way
from room import Step

from robin.interface.way import BEAMS, Place, Scan, eye


def off_the_walls(scan: Scan, where: Place) -> list[float]:
    """mm from each point to the nearest thing that's really there."""
    things = [p for p in home().at(186) if not isinstance(p, Step)]
    x, y = eye(where)
    found: list[float] = []
    for i, far in enumerate(scan.far):
        if far is not None and far != math.inf:
            a = where.heading - math.pi + i * math.tau / BEAMS
            px, py = 1000 * (x + far * math.cos(a)), 1000 * (y + far * math.sin(a))
            found.append(min(abs(p.off(px, py)) for p in things))
    return sorted(found)


def test_he_knows_where_he_is_after_a_walk_round() -> None:
    def listen(path: Path) -> None:
        """Takes all that's meant for ROS 2, and says nothing."""
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(path))

        def take() -> None:
            with s:
                while s.recv(1 << 16):
                    pass

        threading.Thread(target=take, daemon=True).start()

    # Not tmp_path: the name of a socket may only be 104 long.
    with TemporaryDirectory(dir="/tmp") as folder:
        way = Way(1, Path(folder) / "way", listen)
        way.set_off()
        x0, y0, h0 = way.pose
        for place in ROUND:
            for _ in range(4000):
                if way.by_hand(*place):
                    break
                way.step()
            else:
                pytest.fail(f"he never got to {place}: {way.pose}")
        way.step(200)
        x, y, heading = way.pose
        way.line.close()
    said = way.odometry.place(way.odometry.newest)
    assert said
    assert math.hypot(x - x0 - said.x, y - y0 - said.y) < 0.05
    assert abs(math.degrees(heading - h0 - said.heading)) < 0.5
    assert not way.w.wrong
    assert way.last
    points = off_the_walls(way.last, Place(0, x, y, heading))
    assert len(points) > 300 and points[len(points) // 2] < 25
