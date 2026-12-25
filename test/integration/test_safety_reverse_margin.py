"""How far short of an edge the caster stops in reverse, starting close to the edge.

Prints the table in safety-controller/README.md, "Reverse margin":

    pixi run pytest -s test/integration/test_safety_reverse_margin.py

The caster reaches furthest back just after driving forwards, while it still trails
behind its swivel. From far away it swings round first, so these start close.
"""

import math
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import product

from safety_sim import Robot, cfg

from robin.safety_link import State

TRAILS = (24, 30, 30.5, 35)
TAILS = (336, 343, 361, 376)  # where the beams land, mm behind the axle
USUAL, NOTHING = 180, 2000  # mm to the lower floor. The second returns no reading


@dataclass(frozen=True)
class Start:
    trail: float
    tail: float
    drop: float
    brake: float
    near: float  # from the middle of the first beam to the edge, mm
    swing: float  # how far the caster has swung from trailing, radians
    oblique: float  # degrees
    seed: int


def margin(s: Start) -> float:
    """How far short of the edge the caster stayed, mm. Negative: it went over."""
    a = math.radians(180 + s.oblique)
    beam = max(-s.tail * math.cos(a) + y * math.sin(a) for y in (60, -60))
    r = Robot(
        cfg_caster_trail=s.trail,
        cfg_tail_x=-s.tail,
        seed=s.seed,
        brake=s.brake,
        edge_on=1,
        edge_nx=math.cos(a),
        edge_ny=math.sin(a),
        edge_d=beam + s.near,
        edge_drop=s.drop,
        caster_angle=math.pi + s.swing,
    )
    r.start()
    r.drive(-1000)  # held to v_reverse
    assert r.run(4000, lambda r: r.state == State.STOPPED) is not None
    r.run(500)
    assert r.speed == 0
    return -r.caster_overrun


def starts(trail: float, tail: float, drop: float, brake: float) -> Iterator[Start]:
    """The worst is square on and trailing, so that gets the finest look."""
    for near, seed in product(range(4, 101, 2), (1, 2, 3)):
        yield Start(trail, tail, drop, brake, near, 0, 0, seed)
    for near, swing, oblique in product(
        range(4, 101, 6), (0, 0.4, 0.8, 1.2, 1.6), (0, 20, 45)
    ):
        yield Start(trail, tail, drop, brake, near, swing, oblique, 4)


def test_the_caster_stays_short_of_an_edge_behind() -> None:
    rows = [(1500, trail) for trail in TRAILS] + [(1000, 30.5)]
    cases = [
        (trail, tail, drop, brake)
        for (brake, trail), drop, tail in product(rows, (USUAL, NOTHING), TAILS)
    ]
    jobs = [s for case in cases for s in starts(*case)]
    worst: dict[tuple[float, ...], float] = {}
    with ProcessPoolExecutor() as pool:
        for s, m in zip(jobs, pool.map(margin, jobs, chunksize=50), strict=True):
            case = (s.trail, s.tail, s.drop, s.brake)
            worst[case] = min(worst.get(case, math.inf), m)

    print(f"\n{len(jobs)} runs. Worst margin, mm, tail sensors landing at {TAILS}")
    for (brake, trail), drop in product(rows, (USUAL, NOTHING)):
        margins = (f"{worst[trail, tail, drop, brake]:6.1f}" for tail in TAILS)
        print(f"brake {brake}, trail {trail:4}, drop {drop:4}:", *margins)

    as_built = cfg("caster_trail"), -cfg("tail_x")
    for drop, brake in product((USUAL, NOTHING), (1500, 1000)):
        assert worst[*as_built, drop, brake] > 0
