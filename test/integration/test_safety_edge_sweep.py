"""Random approaches to an edge, forwards and in reverse: no wheel may go over.

Slow, so not part of `check`. APPROACHES sets how many each way.
"""

import math
import os
import random
from concurrent.futures import ProcessPoolExecutor

import pytest
from safety_sim import Robot

from robin.safety_link import State

APPROACHES = int(os.environ.get("APPROACHES", "1500"))


def approach(seed: int, direction: int) -> float:
    """How far past the edge the worst contact point got, mm. Negative: short of it."""
    rnd = random.Random(f"{direction} {seed}")  # it ignores a minus sign
    a = rnd.uniform(-math.pi, math.pi)
    r = Robot(
        seed=seed,
        edge_on=1,
        edge_nx=math.cos(a),
        edge_ny=math.sin(a),
        edge_d=rnd.uniform(420, 700),
        caster_angle=rnd.uniform(-math.pi, math.pi),
    )
    r.start()
    for _ in range(12):
        v = direction * rnd.uniform(100, 400)
        w = rnd.choice([0, 0, rnd.uniform(-250, 250)])
        r.drive(v - w, v + w)
        r.run(rnd.uniform(300, 1500))
        if r.state == State.STOPPED:
            r.run(800)
            break
    return r.overrun


@pytest.mark.parametrize("direction", [1, -1], ids=["forwards", "reverse"])
def test_no_wheel_goes_over(direction: int) -> None:
    seeds = range(1, APPROACHES + 1)
    with ProcessPoolExecutor() as pool:
        worst = max(pool.map(approach, seeds, [direction] * APPROACHES, chunksize=25))
    assert worst < 0
