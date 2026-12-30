"""Numbers that the Mac's where.py has from the Pi's program. Not one of the interface's
own tests, because those are also run where the Pi's settings aren't."""

from robin.body import eyes, reports, shape
from robin.interface import where


def test_the_pi_and_the_mac_agree() -> None:
    assert where.LATE == eyes.LATE and where.EVERY == reports.POSE
    assert where.NECK[:2] == shape.LIDAR[:2]  # right above the lidar's middle
