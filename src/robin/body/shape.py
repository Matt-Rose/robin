"""The few numbers about his body that the Pi needs too. Their one home is the safety
controller's config.hpp, which goes on the card for this."""

import math
import re
from pathlib import Path

CONFIG = Path(__file__).parents[3] / "safety-controller/core/config.hpp"
TURN = 32768  # of the odometer, once round


def number(name: str) -> float:
    found = re.findall(rf"\b{name} = (-?[\d.]+)f?[,;]", CONFIG.read_text())
    if len(found) != 1:
        raise ValueError(f"config.hpp doesn't say {name} once")
    return float(found[0])


TRACK = number("track")  # mm between the middles of his two wheels
BRAKES = number("decel")  # mm/s for each s
FASTEST = number("v_forward")  # mm/s. The safety controller holds him to it
BUMPER = number("bumper_front")  # mm ahead of that axle
HALF_WIDTH = number("bumper_half_width")
# How far back, and how far to each side: the bumper's part, the body and the tail.
OUTLINE = (
    (number("sides_back"), HALF_WIDTH),
    (number("body_back"), number("body_half_width")),
    (number("tail_back"), number("tail_half_width")),
)
# mm forwards, to his left and up, from the point on the floor midway between his
# driving wheels. From the model, until he's built (HARDWARE.md, "Pi 5 header").
LIDAR = number("lidar_x"), number("lidar_y"), number("lidar_z")
GYRO = number("gyro_x"), number("gyro_y"), number("gyro_z")
FRONT = number("bumper_front")  # mm: his foremost part, from the same point
MM = 2 * math.pi * number("wheel_radius") / TURN  # for each step of the odometer
