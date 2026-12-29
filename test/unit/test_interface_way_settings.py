"""ROS 2's settings have his outline and speed written out, because it can't read
config.hpp. This holds them to it, and to what the safety controller needs."""

import json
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
    assert 0 <= float(radius) - number("bumper_half_width") / 1000 < 0.03


def test_navigation_asks_for_no_more_than_his_top_speed() -> None:
    [speed] = re.findall(r"desired_linear_vel: ([\d.]+)", FINDING)
    assert float(speed) * 1000 <= FASTEST


def test_he_backs_off_to_look_again() -> None:
    """The safety controller remembers whoever stood close to him. Only backing away
    shows it that they've gone, and without that he stood still for good."""
    tree = ElementTree.parse(WAY / "patient.xml")
    [back] = tree.iter("BackUp")
    assert float(back.attrib["backup_dist"]) * 1000 >= number("remember_gone")
