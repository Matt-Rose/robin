"""What remembering obstacles is worth: one upright post in his way, on many paths.

Prints the tables in safety-controller/forward-depth.md:

    pixi run pytest -s test/integration/test_safety_obstacle_memory.py

A second robot, which can't see the post at all, says which posts he'd have hit.
"""

import math
import random
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import cache
from itertools import product

from safety_sim import Robot

from robin.safety_link import State

AHEAD = 900.0  # mm the axle travels before the bumper reaches the post
IN_TIME = 200.0  # mm ahead of the bumper, when it was first seen
FRONT, TRACK = 88.0, 407.0


@dataclass(frozen=True)
class Case:
    width: int
    side: int  # mm from the bumper's middle, + is left
    bend: float  # how far to one side the circle's centre is, mm. 0 is straight on
    knobs: tuple[tuple[str, float], ...] = ()


# Some posts miss the body. They're here for false slowdowns.
GRID = [
    Case(w, s, b)
    for w, s, b in product(
        (20, 60, 150), range(-340, 341, 20), (0, 1000, -1000, 500, -500)
    )
]
# None of these helped to choose the numbers.
UNSEEN = [
    Case(w, s, b, (("seed", 1 + i), ("depth_noise", 15)))
    for i, (w, s, b) in enumerate(
        product((35, 100, 220), range(-330, 331, 30), (0, 1500, -1500, 700, -700, 350))
    )
]


@dataclass(frozen=True)
class Run:
    hit: float  # mm
    first_seen: float  # mm ahead of the bumper. -1: never
    passed: bool
    escaped: bool  # if it was held up: it backed away 150 mm without a stop


@dataclass(frozen=True)
class Score:
    early: int  # in his way, and seen in time
    early_hit: int
    due: int  # in his way
    due_hit: int
    never_seen: int  # of those hit
    spare: int  # he'd have missed it
    held_up: int  # of those
    trapped: int  # held up, and couldn't back away

    def __str__(self) -> str:
        return (
            f"seen in time, hit {self.early_hit:3} of {self.early:3}; all, hit"
            f" {self.due_hit:3} of {self.due:3} ({self.never_seen} never seen);"
            f" held up {self.held_up:2} of {self.spare:3} he'd have missed;"
            f" trapped {self.trapped}"
        )


def wheels(bend: float) -> tuple[float, float]:
    share = 0.0 if bend == 0 else TRACK / 2 / bend
    return 1000 * (1 - share), 1000 * (1 + share)


@cache
def arrival(bend: float) -> tuple[float, float, float]:
    """Where the axle is after AHEAD mm, with nothing in the way."""
    r = Robot().cruise(*wheels(bend), ms=0)
    r.run(20000, lambda r: r.travel >= AHEAD, step=1)
    return r.x, r.y, r.heading


def place(case: Case, **knobs: float) -> Robot:
    x, y, h = arrival(case.bend)
    ahead = FRONT + case.width / 2
    return Robot(
        post_on=1,
        post_w=case.width,
        post_x=x + ahead * math.cos(h) - case.side * math.sin(h),
        post_y=y + ahead * math.sin(h) + case.side * math.cos(h),
        **{**dict(case.knobs), **knobs},
    )


def one(job: tuple[bool, Case]) -> Run:
    blind, case = job
    r = place(case, **({"post_share": 9.0} if blind else {}))
    r.cruise(*wheels(case.bend), ms=700)
    end = AHEAD + case.width + 60
    r.run(7000, lambda r: r.travel > end or r.state != State.RUN)
    passed, hit = r.travel > end, r.hit
    if passed or r.state != State.RUN:
        return Run(hit, r.first_seen, passed, True)
    at = r.travel
    r.drive(-100)
    r.run(2500)
    return Run(hit, r.first_seen, passed, r.state == State.RUN and at - r.travel > 150)


def score(name: str, cases: list[Case]) -> Score:
    jobs = list(product((True, False), cases))
    with ProcessPoolExecutor() as pool:
        runs = dict(zip(jobs, pool.map(one, jobs, chunksize=8), strict=True))
    pairs = [(runs[False, c], runs[True, c].hit > 0) for c in cases]
    due = [r for r, in_the_way in pairs if in_the_way]
    spare = [r for r, in_the_way in pairs if not in_the_way]
    early = [r for r in due if r.first_seen >= IN_TIME]
    result = Score(
        early=len(early),
        early_hit=sum(r.hit > 0 for r in early),
        due=len(due),
        due_hit=sum(r.hit > 0 for r in due),
        never_seen=sum(r.hit > 0 and r.first_seen < 0 for r in due),
        spare=len(spare),
        held_up=sum(not r.passed for r in spare),
        trapped=sum(not r.escaped for r, _ in pairs),
    )
    print(f"\n{name}: {result}")
    return result


def test_he_hits_nothing_that_he_saw_in_time() -> None:
    s = score("the grid", GRID)
    assert s.early > 250 and s.early_hit == 0 and s.trapped == 0
    assert s.held_up <= s.spare / 5  # it could always do well by never moving


def test_nor_in_cases_that_did_not_help_to_choose_the_numbers() -> None:
    s = score("other cases, 15 mm of noise", UNSEEN)
    assert s.early > 250 and s.early_hit <= 3 and s.trapped == 0
    assert s.held_up <= s.spare / 4  # more of these pass close by than in the grid


def test_slipping_wheels_cost_little() -> None:
    for name, left, right, most in (
        ("both wheels turn 10% too far", 0.1, 0.1, 0),
        ("both 10% too little", -0.1, -0.1, 8),
        ("left only, 10% too far", 0.1, 0, 0),
        ("left only, 25% too far", 0.25, 0, 8),
    ):
        knobs = (("slip_left", left), ("slip_right", right))
        s = score(f"slip, {name}", [replace(c, knobs=knobs) for c in GRID])
        assert s.early_hit <= most and s.trapped == 0


def random_case(seed: int) -> Case:
    r = random.Random(seed)
    knobs: list[tuple[str, float]] = [
        ("seed", seed + 1),
        ("post_h", r.choice((90, 120, 200, 300, 450, 700))),
        ("depth_noise", r.choice((0, 5, 10, 15))),
    ]
    if r.random() < 0.4:
        knobs.append(("post_fades", r.choice((150, 200, 250, 300))))
    if r.random() < 0.3:
        knobs += [
            (f"slip_{side}", r.uniform(-0.05, 0.05)) for side in ("left", "right")
        ]
    width = r.choice((12, 16, 20, 30, 45, 60, 100))
    bend = r.choice((0, 0, 1000, -1000, 600, -600, 2000, -2000))
    return Case(width, r.randint(-235, 235), bend, tuple(knobs))


def at_random(seed: int) -> tuple[bool, bool, bool]:
    """Whether it was seen in time, was ever remembered, and was hit."""
    case, noted = random_case(seed), False
    r = place(case).cruise(*wheels(case.bend), ms=700)
    for _ in range(350):
        r.run(20)
        noted = noted or r.remembered > 0
        if r.travel > AHEAD + case.width + 60 or r.state != State.RUN:
            break
    return r.first_seen >= IN_TIME, noted, r.hit > 0


def test_nothing_that_he_remembers_is_hit_in_a_random_mix() -> None:
    """Thin and wide, low and tall, bad echoes, noise and slip, all together."""
    with ProcessPoolExecutor() as pool:
        runs = list(pool.map(at_random, range(4000), chunksize=16))
    early = [(noted, hit) for in_time, noted, hit in runs if in_time]
    missed = sum(hit for _, hit in early)
    forgotten = sum(noted and hit for noted, hit in early)
    print(
        f"\nrandom: hit {missed} of {len(early)} seen in time, {forgotten} of which"
        " he had remembered"
    )
    assert len(early) > 3000 and forgotten == 0 and missed < len(early) / 50


def low_thing(case: Case) -> float | None:
    """How far short of it he stops, if he saw it in time."""
    r = Robot(post_on=1, post_x=1000, post_y=case.side, post_w=case.width)
    for name, value in case.knobs:
        r.set(name, value)
    r.cruise(1000, ms=9000)
    gap = 1000 - case.width / 2 - FRONT - r.x
    return gap if r.first_seen >= IN_TIME else None


def test_walls_behind_and_bad_echoes_do_not_make_him_forget() -> None:
    """Low things, because a tall one is also remembered by its upper part."""
    cases = [
        Case(w, side, 0, (("post_h", high), *knobs))
        for w, side, high, knobs in product(
            (20, 45, 60),
            range(0, 240, 20),
            (100, 150, 250),
            (
                (("wall_on", 1), ("wall_x", 1070)),
                (("wall_on", 1), ("wall_x", 1100)),
                (("post_fades", 200),),
                (("post_fades", 300),),
            ),
        )
    ]
    with ProcessPoolExecutor() as pool:
        gaps = [g for g in pool.map(low_thing, cases, chunksize=8) if g is not None]
    print(f"\nlow, {len(gaps)} seen in time: stops {min(gaps):.0f} mm short at least")
    assert len(gaps) > 200 and min(gaps) > 20


def taken_away(side: int) -> float:
    """He's held up by a post, which then goes. How far must he back up? 0: he sees that
    it has gone."""
    r = place(Case(60, side, 0)).cruise(1000, ms=8000)
    assert r.hit == 0 and r.speed < 5
    r.set("post_on", 0)
    at = r.travel
    r.run(3000)
    if r.travel - at > 200:
        return 0
    at = r.travel
    r.drive(-100)
    assert r.run(20000, lambda r: r.remembered == 0) is not None
    back = at - r.travel
    r.drive(1000)
    at = r.travel
    r.run(back * 6 + 4000)
    assert r.travel - at > back + 200
    return back


def test_backing_away_shows_him_that_something_has_gone() -> None:
    sides = (0, 40, 80, 120, 160, 200, 240)
    with ProcessPoolExecutor() as pool:
        back = dict(zip(sides, pool.map(taken_away, sides), strict=True))
    print(
        "\ntaken away, by its side: "
        + ", ".join(f"{s}: {b:.0f}" for s, b in back.items())
    )
    assert back[0] == 0 and max(back.values()) < 600


def edge(angle: int) -> tuple[float, float]:
    a = math.radians(angle)
    r = Robot(edge_on=1, edge_nx=math.cos(a), edge_ny=math.sin(a), edge_d=1300)
    r.cruise(1000, ms=0).run_to_stop(30000, step=1)
    speed = r.speed
    r.run(600)
    return speed, r.overrun


def test_edges_are_still_seen_on_both_sides() -> None:
    angles = (0, 15, -15, 30, -30, 45, -45, 60, -60)
    with ProcessPoolExecutor() as pool:
        found = dict(zip(angles, pool.map(edge, angles), strict=True))
    print(
        "\nedges: "
        + ", ".join(f"{a}: {s:.0f} mm/s, {o:.0f}" for a, (s, o) in found.items())
    )
    assert all(s <= 155 and o < -20 for s, o in found.values())
