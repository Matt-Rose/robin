"""What the relay's hold time does to a stop from full speed, forwards.

Prints the table in safety-controller/README.md, "What depends on the relay":

    pixi run pytest -s test/integration/test_safety_relay_hold.py
"""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import product

from safety_sim import Robot

from robin.safety_link import State

KINDS = {"any stop": "bump_left", "button": "button", "crash": "hang_main"}
# ms that the pump, and then the capacitor, go on holding the relay
DESIGN = ((13, 247), (28, 322), (42, 418))
OTHERS = tuple((40, hold) for hold in (100, 150, 200, 250, 400, 650))


@dataclass(frozen=True)
class Stop:
    travel: float  # mm, from the cause until it stood still
    opened_at: float  # mm/s, how fast it was still going when the relay opened
    held: int  # ms, from the cause to the relay opening
    still_closed: bool  # when the stop was cleared, as early as it lets the Pi


def stop(kind: str, pump: float, hold: float, phase: int, **knobs: float) -> Stop:
    r = Robot(pump_hold=pump, relay_hold=hold, **knobs).cruise(1000)
    r.run(phase, step=1)
    at, knob = r.travel, KINDS[kind]
    r.set(knob, 1)
    held = r.run(2000, lambda r: not r.contact, step=1)
    assert held is not None
    speed = r.speed
    r.run(3000)
    assert r.speed == 0
    travel = r.travel - at

    r = Robot(pump_hold=pump, relay_hold=hold, **knobs).cruise(1000)
    r.run(phase, step=1)
    r.set(knob, 1)
    r.run(100)
    if kind != "crash":  # after one, the sensors take seconds to come back
        r.set(knob, 0)
        assert r.clear()
    return Stop(travel, speed, held, kind != "crash" and bool(r.contact))


def worst(kind: str, pump: float, hold: float) -> Stop:
    stops = [stop(kind, pump, hold, phase) for phase in range(0, 20, 2)]
    return Stop(
        max(s.travel for s in stops),
        max(s.opened_at for s in stops),
        min(s.held for s in stops),
        any(s.still_closed for s in stops),
    )


def test_the_brake_finishes_with_the_relay_as_designed() -> None:
    cases = list(product(DESIGN + OTHERS, KINDS))
    with ProcessPoolExecutor() as pool:
        found = pool.map(
            worst, [k for _, k in cases], *zip(*(c for c, _ in cases), strict=True)
        )
        results = dict(zip(cases, found, strict=True))
    print("\npump + hold, ms: travel mm, speed when it opens mm/s, held ms, cleared")
    for case in DESIGN + OTHERS:
        print(f"{case[0]:3} + {case[1]:3}:", end="")
        for kind in KINDS:
            s = results[case, kind]
            closed = " CLOSED" if s.still_closed else ""
            print(
                f"  {kind} {s.travel:5.1f} {s.opened_at:5.1f} {s.held}{closed}", end=""
            )
        print()
    for case, kind in product(DESIGN, KINDS):
        s = results[case, kind]
        assert s.opened_at == 0 and not s.still_closed, (case, kind, s)


def shortest(kind: str) -> int:
    """ms from the cause to the relay opening, for the brake to finish just in time.
    The button cuts the coil itself, so then the pump adds nothing."""
    pump = 0 if kind == "button" else 13
    low, high = 0, 600  # too short, long enough
    while high - low > 1:
        hold = (low + high) // 2
        if worst(kind, 13, hold).opened_at == 0:
            high = hold
        else:
            low = hold
    return pump + high


def test_the_shortest_hold_that_will_do() -> None:
    with ProcessPoolExecutor() as pool:
        found = dict(zip(KINDS, pool.map(shortest, KINDS), strict=True))
    print(f"\nshortest hold, ms, pump included: {found}")
    assert max(found.values()) <= sum(DESIGN[0])


def test_a_stop_soon_after_arming_still_brakes_in_time() -> None:
    """The hold takes 0.5 s to build up, but by then it has hardly got going. Here the
    motors answer at once, which is the unkind case: more speed, less hold."""
    for boot, ms in product((0, 300), range(0, 700, 20)):
        r = Robot(motor_boot=boot, hold_builds=500, pump_hold=13, relay_hold=247)
        r.run(300)
        r.enable = True
        assert r.run(3000, lambda r: r.state == State.RUN, step=1)
        r.drive(1000)
        r.run(ms, step=1)
        r.set("bump_left", 1)
        assert r.run(2000, lambda r: not r.contact, step=1) is not None
        assert r.speed == 0, (boot, ms, r.speed)
