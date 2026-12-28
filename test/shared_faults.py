"""Faults that take several parts at once, by the names in HARDWARE.md, "What can fail,
and what fails together". For the simulators of the safety controller and the head:

    begin("5v-dips", robot, head)
    ...                              # step both for 0.1 to 1 s
    end("5v-dips", robot, head)

Either may be left out. "5v-gone" is the same without an end.
"""

from head_sim import Head
from safety_sim import Robot

# The knobs of each: the safety controller's, and the head's.
KNOBS: dict[str, tuple[str, str | None]] = {
    "5v-dips": ("no_5v", "no_5v"),
    "5v-gone": ("no_5v", "no_5v"),
    "drop-sensors-gone": ("dead_drops", None),
    "depth-sensors-gone": ("dead_depths", None),
}


def begin(name: str, robot: Robot | None = None, head: Head | None = None) -> None:
    _turn(name, robot, head, 1)


def end(name: str, robot: Robot | None = None, head: Head | None = None) -> None:
    _turn(name, robot, head, 0)


def _turn(name: str, robot: Robot | None, head: Head | None, on: int) -> None:
    his, heads = KNOBS[name]
    if robot:
        robot.set(his, on)
    if head and heads:
        head.set(heads, on)
