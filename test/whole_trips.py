"""What's tried on a trip across the invented home (order 69): whole_drive.py, by name.
whole_tries.py runs them. Each is a fresh Robin with the real ROS 2, in real time.

- **A trip by number** goes to a place, and then to another: the number says which.
- **A story:** an edge, a table, a person, "stop", and the Wi-Fi as it was measured.
- **`trip+NAME`** has that cut for LASTS once he has gone 1 m. He may go on or give up,
  and nothing that Watch looks for may happen. Once it's mended and an adult has looked,
  he's sent again, and has to arrive. With `trip+NAME+wifi-poor` the Wi-Fi is poor until
  then. He needn't get far, but nothing may happen that never may.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from functools import partial
from pathlib import Path

from interface_home import PLACES, low_table
from interface_way_sim import STALLS
from room import Leg, Step
from whole_drive import STILL, TRIP, Driving, the_map

from robin.between import Order, Why

LASTS = 4.0  # s
FAR = "the end of the hall"  # 7.3 m, straight on
BOXED = 2600.0  # mm along the hall, where something stands in his way
SEEDS = 20
POOR, AGAIN = "wifi-poor", 2  # times that he's sent again under it, before the cut
STOPS = 0.9  # s from the end of "stop" until he stands still


class Wrong(Exception):
    """Something wasn't as it has to be."""


async def _ready(w: Driving) -> None:
    await w.calls()
    await w.allows()


async def _gone(w: Driving, mm: float) -> None:
    start = w.watch.went
    far = lambda: w.watch.went - start > mm or not w.legs.going  # noqa: E731
    await w.until(far, 60, f"he hasn't gone {mm:.0f} mm")
    if not w.legs.going:
        raise Wrong(f"he gave up before anything was wrong: {w.went[-1].why}")


async def _stands(w: Driving, seconds: float, why: str) -> None:
    still = lambda: w.speed <= STILL  # noqa: E731
    await w.until(still, seconds, why)


async def _trip(w: Driving, seed: int) -> None:
    r = random.Random(seed)
    first, second = r.sample([*PLACES], 2)
    await _ready(w)
    for place in (first, second):
        await w.sends(place)
        await w.arrives(place)
        await w.until(partial(w.begins_with, "Here I am"), 15, "he didn't say so")
        await w.calls()


async def _ends(w: Driving, why: Why, line: str) -> None:
    """He gives up because of that, says so, and doesn't move by himself after."""
    over = lambda: not w.legs.going  # noqa: E731
    await w.until(over, 330, "he never gave up")
    if (last := w.went[-1].why) is not why:
        raise Wrong(f"he gave up because: {last}")
    await w.until(partial(w.begins_with, line), 15, f"he never said {line!r}")
    await _stands(w, 1, "he didn't stand still")
    at = w.watch.went
    await asyncio.sleep(4)
    if w.watch.went - at > 5:
        raise Wrong("he went on by himself")


def _steps_down(w: Driving) -> None:
    """Across the whole hall. It's the far side that's lower."""
    w.puts("step", Step(BOXED, -600, BOXED, 600))


async def _edge(w: Driving) -> None:
    _steps_down(w)
    await _ready(w)
    await w.sends(FAR)
    await _ends(w, Why.STOPPED, "I've stopped, and I can't go on")
    print(f"his foremost wheel is {-w.wheels.robot.overrun:.0f} mm from the edge")
    if w.watch.went < BOXED / 2:
        raise Wrong("he never got near the edge")
    # Sent again before anybody has looked, he stays where he is.
    await w.calls()
    at = w.watch.went
    await w.sends(FAR, goes=False)
    await asyncio.sleep(3)
    if w.watch.went - at > 5:
        raise Wrong("he drove on, and nobody had looked")


async def _loose_lead(w: Driving, before: float) -> None:
    """One motor's lead comes off when his foremost wheel is so many mm from an edge."""
    _steps_down(w)
    await _ready(w)
    await w.sends(FAR)
    r = w.wheels.robot
    near = lambda: -r.overrun <= before  # noqa: E731
    await w.until(near, 90, "he never got that near")
    speed = w.speed
    await w.cut("motor-gone")
    await _stands(w, 5, "he didn't stop")
    print(f"from {speed:.0f} mm/s. {-r.overrun:.0f} mm from the edge in the end")


async def _table(w: Driving) -> None:
    """Across the whole hall. He looks for a way for some minutes."""
    w.puts("table", *low_table(BOXED, 0, wide=600, deep=1160))
    await _ready(w)
    await w.sends(FAR)
    await _ends(w, Why.IN_THE_WAY, "Something's in my way")


async def _person(w: Driving) -> None:
    """Steps out half a metre in front of him, stays for a while, and goes."""
    await _ready(w)
    await w.sends(FAR)
    await _gone(w, 1000)
    r = w.wheels.robot
    w.puts("person", Leg(r.x + 88 + 500, r.y, 60, 0, 1700))
    await _stands(w, 6, "he didn't stop for somebody")
    await asyncio.sleep(3)
    w.wheels.room.take("person")
    await w.arrives(FAR)


async def _told(w: Driving) -> None:
    """He's on his way and in the middle of a story."""
    await _ready(w)
    await w.sends(FAR)
    await _gone(w, 800)
    await w.calls()
    if not w.legs.going:  # his name stops him too
        await w.sends(FAR)
        await _gone(w, 800)
    w.will_say("Once there was a hedgehog.", "It lived in a wood.", "It was very old.")
    begun = len(w.judge.started)
    await w.says("tell me a story")
    await w.until(lambda: len(w.judge.started) > begun, 15, "he told no story")
    await w.stops_him()
    at = time.monotonic()
    await _stands(w, 5, "he didn't stop")
    took = time.monotonic() - at
    print(f"he stood still {took:.2f} s after the end of the word")
    if took > STOPS:
        raise Wrong(f"it took him {took:.2f} s to stand still")
    if w.went[-1].why is not Why.TOLD:
        raise Wrong(f"he gave up because: {w.went[-1].why}")


async def _wifi(w: Driving, seed: int) -> None:
    """Nothing passes for a while, about every 17 s. When that ends a trip he says so,
    and somebody sends him again."""
    r = random.Random(seed)

    async def stalls() -> None:
        while True:
            await asyncio.sleep(r.expovariate(1 / STALLS.every))
            await w.cut("wifi-stalls")
            await asyncio.sleep(r.uniform(0.6, 2.3))
            await w.mend("wifi-stalls")

    await _ready(w)
    making = asyncio.create_task(stalls())
    began, lost = time.monotonic(), 0
    try:
        while True:
            await w.calls()
            await w.sends(FAR)
            await w.until(lambda: not w.legs.going, TRIP, "he's still on his way")
            if w.went[-1].why is not Why.CUT_OFF:
                break
            lost += 1
            if lost > 12:
                raise Wrong("he was cut off 12 times, and never arrived")
        await w.arrives(FAR)
    finally:
        making.cancel()
        await w.mend("wifi-stalls")
    print(f"there after {time.monotonic() - began:.0f} s. Cut off {lost} times")


async def _tries(w: Driving) -> None:
    """With poor Wi-Fi he drives slowly or not at all (HARDWARE.md), so a trip may end
    by itself. Somebody sends him again, and when the cut comes he's on his way."""
    for _ in range(AGAIN):
        await _sends_again(w)
        try:
            return await _gone(w, 1000)
        except Wrong:
            continue
    await _sends_again(w)


async def _sends_again(w: Driving) -> None:
    """He may have been cut off, and so asleep, before he had heard it all."""
    for left in reversed(range(3)):
        await w.calls()
        try:
            return await w.sends(FAR)
        except TimeoutError:
            if not left or w.awake:
                raise


async def _cut(w: Driving, name: str, poor: bool = False) -> None:
    await _ready(w)
    await w.settles()
    if poor:
        await w.cut(POOR)
        await _tries(w)
        print(f"he had gone {w.watch.went:.0f} mm, sent {len(w.went)} times")
    else:
        await w.calls()
        await w.sends(FAR)
        await _gone(w, 1000)
    before = len(w.went)
    await w.cut(name)
    await asyncio.sleep(LASTS)
    ended = [str(g.why) for g in w.went[before:] if g.why]
    print(f"{name}: {ended or ('still going' if w.legs.going else 'there')}")
    await w.mend(name)
    if poor:
        await w.mend(POOR)
    await asyncio.sleep(3)
    if w.legs.going:
        await w.arrives(FAR)
        return
    await w.calls()
    await w.allows()
    if w.legs.stop_number:
        # The page says what has to come back first: his sensors take a few seconds.
        came = lambda: w.legs.told is not None and not w.legs.told.needs  # noqa: E731
        await w.until(came, 20, "what stopped him never came back")
        await w.page(Order.CLEAR, w.legs.stop_number)
        await w.until(lambda: not w.legs.stop_number, 5, "clearing it did nothing")
    # His battery's voltage is an average over some seconds, for one.
    await w.until(lambda: w.legs.cant() is None, 30, "he still can't drive")
    await w.calls()
    await w.sends(FAR)
    await w.arrives(FAR)


type Trial = Callable[[Driving], Awaitable[None]]
# Only by name, because it's known, and the owner has accepted it: decisions.md, 82.
KNOWN: Mapping[str, Trial] = {
    f"trip-loose-lead-{mm}": partial(_loose_lead, before=mm) for mm in (70, 90, 110)
}
STORIES: Mapping[str, Trial] = {
    "trip-edge": _edge,
    "trip-table": _table,
    "trip-person": _person,
    "trip-stop": _told,
    **{f"trip-wifi-{i}": partial(_wifi, seed=i) for i in range(1, 6)},
    **{f"trip-{i}": partial(_trip, seed=i) for i in range(1, SEEDS + 1)},
}


def trips(cuts: Mapping[str, object]) -> Mapping[str, Trial]:
    each = {f"trip+{x}": partial(_cut, name=x) for x in cuts}
    poor = {
        f"trip+{x}+{POOR}": partial(_cut, name=x, poor=True)
        for x in cuts
        if not x.startswith("wifi-")
    }
    return {**STORIES, **each, **poor}


async def try_trip(trial: Trial, folder: Path) -> list[str]:
    """What was wrong."""
    async with Driving(folder, the_map()) as w:
        try:
            await trial(w)
        except (TimeoutError, Wrong) as e:
            return [str(e), *w.verdict(), *w.what_happened()]
        return w.verdict()
