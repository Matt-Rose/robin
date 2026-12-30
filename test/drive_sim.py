"""Driving with anything going wrong at any time: the Mac, the connection, the battery,
and both of his programs. `World` is body_sim's, and the safety controller is real."""

import os
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor

from body_sim import World
from mac_sim import Net
from safety_sim import Robot

from robin.body.wire import (
    Allow,
    Arm,
    Clear,
    Drive,
    Eye,
    Eyes,
    Sleep,
    Updates,
    Wheels,
)
from robin.head_link import Sign

STILL = 2.0  # mm/s. Less isn't moving
FRESH = 500  # ms that a request may be old while he moves, his braking included
DARK = 800  # ms that his eyes may have been dark: it takes 0.3 s to be sure of that
# The same while the lidar turns. It's more, because drive.py waits GRACE for a main
# program that hangs, and may be held up for 1.5 s itself.
UNSEEN = 3000


class Watcher:
    """Sees his real wheels and lights, and knows what was asked and when."""

    def __init__(self, w: World) -> None:
        self._w = w
        self._lit = self._locked = -10_000
        self.wrong: list[str] = []
        self.went = 0.0  # mm

    def look(self) -> None:
        w = self._w
        assert w.pico
        if Sign.EYES in w.visible:
            self._lit = w.ms
        if w.job.is_locked:
            self._locked = w.ms
        if w.lidar.turning and w.ms - self._lit > UNSEEN:
            self.wrong.append(f"{w.ms} ms: the lidar turned behind dark eyes")
        speed = w.pico.speed
        if speed <= STILL:
            return
        self.went += speed / 100
        old = round(1000 * (w.clock() - w.mac.asked))
        for bad, what in (
            (old > FRESH, f"moved at {speed:.0f}, on a request {old} ms old"),
            (w.ms - self._lit > DARK, "moved with dark eyes"),
            (w.ms - self._locked > FRESH, "moved during an update"),
        ):
            if bad:
                self.wrong.append(f"{w.ms} ms: {what}")


def random_drive(seed: int, ms: int = 9000) -> tuple[list[str], float]:
    """What was wrong, and how far he went."""
    w = World(seed, pico=Robot(battery_mv=13_200), sensing=seed % 4 == 0)
    pico, r = w.pico, w.random
    assert pico
    w.net = Net(r.choice([500, 5000]), r.choice([1, 3, 10, 40]))
    watcher = Watcher(w)
    ends: list[tuple[int, Callable[[], None]]] = []

    def fault(set_: Callable[[bool], None], longest: int) -> None:
        set_(True)
        ends.append((w.ms + r.randrange(20, longest), lambda: set_(False)))

    def flag(thing: object, name: str) -> Callable[[bool], None]:
        return lambda on: setattr(thing, name, on)

    def knob(name: str) -> Callable[[bool], None]:
        return lambda on: pico.set(name, on)

    def going() -> tuple[float, float]:
        speed, turn = r.uniform(-120, 300), r.choice([0, 0, r.uniform(-1.5, 1.5)])
        return r.choice([(speed, turn), (speed, turn), (0, 1), (1e300, -1e300)])

    def happen() -> None:
        match r.randrange(24):
            case 0 | 1 | 2:
                w.mac.going = going()
            case 3:
                w.mac.going = r.choice([None, (0, 0)])
            case 4:
                w.mac.say(Allow(r.random() < 0.7))
            case 5:
                w.mac.say(Eyes(r.choice([Eye.RIGHT, Eye.LEFT, None])))
            case 6:
                w.say_name()
            case 7:
                w.mac.say(r.choice([Sleep(), Arm(w.mac.seen)]))
            case 8 | 9:
                if told := w.got(Wheels):
                    w.mac.say(Clear(w.mac.seen, told[-1].stop + r.choice([0, 0, 1])))
            case 10 | 11:
                fault(flag(w.net, r.choice(["stalled", "away"])), 2500)
            case 12:
                fault(flag(w.mac, "away"), 2500)
            case 13 | 14:
                fault(flag(w, "stuck"), 1500)  # the main program
            case 15 | 16:
                fault(flag(w, "driver_stuck"), 1500)
            case 17:
                r.choice([w.start, w.start_driver])()
            case 18:
                fault(flag(w, r.choice(["unplugged", "pico_unplugged"])), 1500)
            case 19:
                fault(knob(r.choice(["bump_left", "bump_right", "button"])), 1000)
            case 20:
                pico.set("battery_mv", r.choice([11_800, 12_300, 13_200]))
            case 21:
                w.net.delay = r.choice([1, 10, 40, 150, 400])
            case 22:
                # Requests that were made long ago, or claim to be from later.
                for _ in range(r.randrange(1, 30)):
                    at = w.clock() - r.uniform(0.6, 3) * r.choice([1, 1, -1])
                    w.mac.say(Drive(at, *going()))
            case _:
                w.mac.updates = Updates((), True, "")
                w.job.offer("b")

    if r.random() < 0.5:
        w.wake()
    else:
        w.run(1200)  # he sets off by himself
    w.mac.say(Allow(True))
    w.mac.say(Eyes(Eye.RIGHT))
    w.mac.going = going()
    w.run(100)
    w.mac.say(Eyes(Eye.RIGHT))
    following = w.ms + r.choice([r.randrange(1, 800), r.randrange(2000, 5000)])
    while w.ms < ms:
        if w.ms >= following:
            happen()
            following = w.ms + r.choice([1, r.randrange(1, 60), r.randrange(1, 1500)])
        for end in [e for e in ends if e[0] <= w.ms]:
            ends.remove(end)
            end[1]()
        w.run(10)
        watcher.look()
    wrong = [*w.wrong, *watcher.wrong]
    return [f"seed {seed}: {x}" for x in wrong], watcher.went


def random_drives(seeds: Iterable[int]) -> tuple[list[str], float]:
    """Many of them, on every processor, or as many as ROBIN_WORKERS says."""
    wrong: list[str] = []
    went = 0.0
    workers = int(os.environ.get("ROBIN_WORKERS", 0)) or None
    with ProcessPoolExecutor(workers) as pool:
        for bad, far in pool.map(random_drive, seeds, chunksize=5):
            wrong += bad
            went += far
    return wrong, went
