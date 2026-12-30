"""ROS 2's settings have his outline and speed written out, because it can't read
config.hpp. This holds them to it, and to what the safety controller needs."""

import json
import math
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest

from robin.body.shape import FASTEST, number

WAY = Path(__file__).parents[2] / "interface/way"
FINDING = (WAY / "finding.yaml").read_text()


def outline() -> list[tuple[float, float]]:
    """config.hpp's, in m, from his left front corner and round."""
    wide, body, tail = (
        number(f"{part}_half_width") for part in ("bumper", "body", "tail")
    )
    sides, back, end = (-number(f"{part}_back") for part in ("sides", "body", "tail"))
    left = [
        *[(number("bumper_front"), wide), (sides, wide), (sides, body)],
        *[(back, body), (back, tail), (end, tail)],
    ]
    mm = left + [(x, -y) for x, y in reversed(left)]
    return [(x / 1000, y / 1000) for x, y in mm]


def test_navigation_has_his_real_outline() -> None:
    [found] = re.findall(r'footprint: "(.*)"', FINDING)
    ours = [x for p in outline() for x in p]
    assert [x for p in json.loads(found) for x in p] == pytest.approx(ours)
    # A long way takes him for round, and as wide as he is or a little more.
    [radius] = re.findall(r"robot_radius: ([\d.]+)", FINDING)
    half = number("bumper_half_width") / 1000
    [square] = {float(x) for x in re.findall(r" resolution: ([\d.]+)", FINDING)}
    # The nearest square that he clears has to stay open: at 0.25 it was shut.
    assert half <= float(radius) < math.ceil(half / square) * square


def test_only_sides_py_says_whether_hed_touch_something() -> None:
    """ROS 2's squares are too coarse. Close to a thing it forbids even moving away."""
    assert re.findall(r"use_collision_detection: (\w+)", FINDING) == ["false"]
    assert re.findall(r"simulate_ahead_time: ([\d.]+)", FINDING) == ["0.0"]


def test_navigation_asks_for_no_more_than_his_top_speed() -> None:
    [speed] = re.findall(r"desired_linear_vel: ([\d.]+)", FINDING)
    assert float(speed) * 1000 <= FASTEST


def test_ros_2_doesnt_say_itself_where_he_is() -> None:
    """legs.py does, more exactly. Two that said it would pull him to and fro."""
    assert re.findall(r"^    tf_broadcast: (\w+)", FINDING, re.M) == ["false"]


def test_he_backs_off_to_look_again() -> None:
    """The safety controller remembers whoever stood close to him. Only backing away
    shows it that they've gone, and without that he stood still for good."""
    tree = ElementTree.parse(WAY / "patient.xml")
    [back] = tree.iter("BackUp")
    assert float(back.attrib["backup_dist"]) * 1000 >= number("remember_gone")


def test_with_a_chair_close_behind_him_he_tries_forwards() -> None:
    """His tail can't swing round then, and it isn't free behind him."""
    tree = ElementTree.parse(WAY / "patient.xml")
    [on] = tree.iter("DriveOnHeading")
    assert float(on.attrib["dist_to_travel"]) > 0
    assert "nav2_behaviors::DriveOnHeading" in FINDING


def test_what_he_tries_is_told_by_the_steps_own_names() -> None:
    """bridge.py goes by them, and it runs in ROS 2's own Python."""
    tree = ElementTree.parse(WAY / "patient.xml")
    [tries] = tree.iter("RoundRobin")
    names = {step.tag for one in tries for step in one}
    bridge = (WAY / "bridge.py").read_text()
    [doing] = re.findall(r"^DOING = (\{.*\})$", bridge, re.M)
    assert names == json.loads(doing).keys()
    assert '"ComputePathToPose"' in bridge
    assert len([*tree.iter("ComputePathToPose")]) == 1


def test_nothing_that_fails_while_he_waits_ends_the_trip() -> None:
    """A failure there would, with all of his tries left."""
    tree = ElementTree.parse(WAY / "patient.xml")
    [keeps] = tree.iter("RecoveryNode")
    again = list(keeps)[1]
    kinds = {"Sequence", "RoundRobin", "ForceSuccess"}
    inside = {id(e) for f in again.iter("ForceSuccess") for e in f}
    done = [e for e in again.iter() if e.tag not in kinds]
    assert len(done) == 5 and all(id(e) in inside for e in done)


def test_the_way_is_found_with_all_his_senses_and_his_place_with_the_lidar_alone() -> (
    None
):
    """What may stand in his way (worst.py) isn't on the map, so it says nothing about
    where he is."""
    assert re.findall(r"scan_topic: (\S+)", FINDING) == ["/scan"]
    assert re.findall(r"topic: (/\S+)  #", FINDING) == ["/cut", "/cut"]
    assert len(re.findall(r"observation_sources:", FINDING)) == 2
