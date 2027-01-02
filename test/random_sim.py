"""Anything, at any time: messages, names and faults at random moments, often two at
almost the same one, because that's where the mistakes are. drive_sim.py does the same
for driving."""

import os
import random
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor

from body_sim import World
from mac_sim import Net

from robin.body.voice import MOST
from robin.body.wire import (
    VOICE_RATE,
    Blinks,
    Eye,
    EyeLook,
    Eyes,
    FromMac,
    Hush,
    Look,
    Move,
    Movement,
    Rest,
    Sleep,
    Speak,
    SpeakEnd,
    Still,
    Updates,
    Voice,
)


def any_look(r: random.Random) -> Look:
    """Mostly sensible, and sometimes far beyond what a look may be."""

    def number(low: float, high: float) -> float:
        if r.random() < 0.05:
            return r.choice([-1e300, -1, 0, 7, 1e300])
        return r.choice([low, high, r.uniform(low, high), r.uniform(low, high)])

    def colour() -> tuple[int, int, int]:
        top = r.choice([0, 4, 60, 255, 255, 1000])
        if r.random() < 0.02:
            top = 10**400
        return r.randint(0, top), r.randint(0, top), r.randint(0, top)

    def eye() -> EyeLook:
        lids = number(0, 1), number(0, 1)
        return EyeLook(
            colour(), number(0, 1), *lids, number(-1, 1), number(-1, 1), number(0, 1)
        )

    blinks = Blinks(
        r.choice([0, 0.1, 1, 3]),
        number(0, 1),
        r.choice([0.04, 0.2, 1]),
        r.choice([None, None, *Eye]),
    )
    mouth = (colour(), colour(), colour(), colour(), colour(), colour())
    return Look(
        eye(),
        eye(),
        r.choice(list(Movement)),
        number(0, 2),
        r.choice([0, 0.3, 1]),
        blinks,
        r.choice([None, mouth]),
        (number(-30, 30), number(-30, 30)),
    )


def any_move(r: random.Random) -> Move:
    angle = r.uniform(-40, 40), r.uniform(-25, 25), r.uniform(-130, 130)
    speed = r.uniform(5, 90)
    if r.random() < 0.05:
        speed = r.choice([-1e307, -1, 0, 1e307])
        angle = angle[0], r.choice([-1e307, 1e307]), angle[2]
    return Move(angle, (speed, speed, speed))


def any_voice(r: random.Random) -> list[FromMac]:
    """Something to say, or part of it, or what makes no sense."""
    piece = Voice(r.randbytes(2 * r.choice([1, 480, 960, 960, 5000])))
    whole = [piece] * r.randrange(0, 60)
    if r.random() < 0.05:
        whole = [Voice(bytes(60_000))] * round(MOST * VOICE_RATE / 30_000 + 1)
    answers = r.choice([None, r.uniform(0, 9), -1e300])
    speak = Speak(r.randrange(100), answers, r.random() < 0.3)
    parts: list[FromMac] = [speak, *whole, SpeakEnd()]
    return parts if r.random() < 0.7 else r.choice([parts[1:], parts[:-1], [Hush()]])


def random_run(seed: int, ms: int = 6000) -> tuple[list[str], Counter[int]]:
    """Messages, faults and names at random moments. What was wrong, and what left."""
    w = World(seed)
    r = w.random
    w.net = Net(r.choice([100, 500, 5000]), r.choice([1, 3, 10, 40]))
    ends: list[tuple[int, str]] = []  # when each fault is over

    def fault(name: str, longest: int) -> None:
        ends.append((w.ms + r.randrange(20, longest), name))
        begin(name)

    def begin(name: str) -> None:
        change(name, True)

    def change(name: str, on: bool) -> None:
        if name in ("cut_to_board", "cut_to_pi", "board_dead"):
            w.head.set(name, on)
        elif name in ("lose", "garble"):
            w.head.set(name, on * r.choice([0.02, 0.2, 0.6]))
        elif name in ("unplugged", "stuck"):
            setattr(w, name, on)
        elif name == "microphones":
            w.microphones.here = not on
        elif name == "camera":
            w.cameras.gone = {r.choice(list(Eye))} if on else set()
        elif name == "mac":
            w.mac.away = on
        else:
            setattr(w.net, name, on)

    def happen() -> None:
        match r.randrange(28):
            case 0 | 1 | 2 | 3:
                w.say_name(r.uniform(0.05, 0.6))
            case 4 | 5 | 6:
                w.mac.say(Eyes(r.choice([Eye.RIGHT, Eye.LEFT, None])))
            case 7 | 8 | 9:
                w.mac.say(Still(r.choice(list(Eye))))
            case 10:
                w.mac.say(r.choice([Sleep(), Rest()]))
            case 11:
                w.start()
            case 12:
                fault(r.choice(["stalled", "away", "mac"]), 2500)
            case 13 | 14 | 15:
                fault(r.choice(["cut_to_board", "cut_to_pi", "unplugged"]), 1500)
            case 16:
                fault(r.choice(["lose", "garble"]), 1500)
            case 17:
                fault("stuck", 1500)
            case 18:
                fault(r.choice(["microphones", "camera"]), 1000)
            case 19 | 20:
                w.mac.say(any_look(r))
            case 21 | 22:
                w.mac.say(any_move(r))
            case 23 | 24:
                for m in any_voice(r):
                    w.mac.say(m)
            case 25:
                w.mac.updates = Updates((), True, "")
                w.job.offer("b", r.choice(["libc6", "robin"]))
            case 26:
                if w.job.began:
                    w.job.finish()
            case _:
                w.net.up = r.choice([5, 100, 500, 5000])

    w.run(r.randrange(200, 600))
    w.say_name(r.uniform(0.05, 0.6))
    looking = w.ms + 700  # by now he's awake, if nothing has gone wrong yet
    following = w.ms + r.choice([r.randrange(1, 800), r.randrange(800, 2000)])
    while w.ms < ms:
        if w.ms == looking:
            w.mac.say(Eyes(r.choice(list(Eye))))
            if r.random() < 0.5:
                w.mac.say(Still(r.choice(list(Eye))))
        if w.ms == following:
            happen()
            # Often two at almost the same moment: that's where the mistakes are.
            following = w.ms + r.choice([1, r.randrange(1, 60), r.randrange(1, 800)])
        for end, name in ends:
            if end == w.ms:
                change(name, False)
        w.step()
    return [f"seed {seed}: {x}" for x in w.wrong], w.left


def random_runs(seeds: Iterable[int]) -> tuple[list[str], Counter[int]]:
    """Many of them, on every processor, or as many as ROBIN_WORKERS says."""
    wrong: list[str] = []
    left: Counter[int] = Counter()
    workers = int(os.environ.get("ROBIN_WORKERS", 0)) or None
    with ProcessPoolExecutor(workers) as pool:
        for bad, sent in pool.map(random_run, seeds, chunksize=5):
            wrong += bad
            left += sent
    return wrong, left
