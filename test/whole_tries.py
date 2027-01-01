"""All of him, tried by name (order 68). Nothing in it is real but his programs, so it
costs nothing. Each is a fresh Robin, whose record is thrown away.

    pixi run whole-him                     # everything. Says which passed
    pixi run whole-him wifi-gone a-night   # these. --times 3 does each so often
    pixi run whole-him --list

- **A cut** is a line in CUTS: what has to be so while it's cut. He's asked something
  first. It's cut once he has begun his second sentence of the next answer. If he stays
  awake he's asked again. Then it's mended, and he has to answer whoever calls him.
- **Two at once:** `NAME+switched-off` is that a second later, and `NAME+wifi-poor` has
  poor Wi-Fi under all of it. Only what may never happen is judged, and that he's back.
- **A story** is a function in STORIES.

**If the whole Mac stands still for a moment,** so does the pretend Pi, and a trial that
fails then is tried again, and says so. Not if something happened that never may.

What may never happen is judged in all of them: whole_him.Judge. A new one is a new line
or function here. Nothing in them is left to chance but the moment that each thread gets
its turn, and when poor Wi-Fi fails: that's the same each time (fake_mac.Cable).
"""

import argparse
import asyncio
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from itertools import chain
from pathlib import Path

from agent_sim import fact as fact_, plainly
from cores import not_others, side_by_side
from fake_faults import FAULTS, NOT_YET
from whole_him import Whole
from whole_trips import KNOWN, trips, try_trip
from whole_visitor import Unlike, a_visitor, switched_on

from robin.between import Line
from robin.body.wire import Said

ANSWER = (
    "It lives in the garden.",
    "It carries its house on its back all day.",
    "And it likes lettuce very much indeed.",
)
LASTS = 4.0  # s that something is cut, at least
SOON = 3.0  # s in which he has to show that he knows it
WARNING = "If something is wrong"  # how every answer without Claude ends
AGAIN, TIMES = 2, 3  # how a trial ends that says nothing, and how often it's tried
# The lights on his back, from the battery's.
MAC, CLAUDE = 2, 3


@dataclass(frozen=True)
class Cut:
    """What has to be so, until it's mended."""

    asleep: bool = False  # soon: his lights may not promise that he hears
    away: bool = False  # and the Mac has lost him
    deaf: bool = False  # he shows that, and isn't asked anything
    either: bool = False  # by chance he falls asleep, or doesn't
    told: str = ""  # the part that he's told is wrong, with the next question
    says: str = ""  # the beginning of something that he has to say
    answers: Line | None = None  # with this, and not with what Claude says
    light: int | None = None  # which one on his back isn't green. None: don't look
    lasts: float = LASTS


OFF = Cut(asleep=True, away=True)
DEAF = Cut(asleep=True)  # or nobody can see whether he hears
STAYS = Cut()  # he answers as ever
# What isn't here stays as it is: `STAYS`.
CUTS: Mapping[str, Cut] = {
    **dict.fromkeys(FAULTS, STAYS),
    "usb-lead-out": Cut(told="safety controller"),
    "safety-silent": Cut(told="safety controller"),
    "driving-program-hangs": Cut(told="driving program"),
    "driving-program-stops": Cut(told="driving program"),
    "drop-sensors-gone": Cut(told="floor sensors' wire"),
    "drop-sensor-gone": Cut(told="drop sensor (front left, outer)"),
    "depth-sensors-gone": Cut(told="depth sensor (all)"),
    "depth-sensor-gone": Cut(told="depth sensor (looking up)"),
    "gyro-gone": Cut(told="gyro"),
    "servo-gone": Cut(told="neck servo (turn)"),
    "switched-off": OFF,
    "cut-off": OFF,
    "pi-restarts": OFF,
    "main-program-stops": OFF,
    "main-program-hangs": Cut(away=True),  # the head closes his eyes by itself
    # Not the Wi-Fi's own light: that goes by the Pi's radio, which is well here.
    "wifi-gone": Cut(asleep=True, away=True, light=MAC),
    "wifi-poor": Cut(
        either=True
    ),  # its silences are 1 to 3 s, and over 1 s is too long
    "wifi-stalls": OFF,
    "usb-gone": DEAF,
    "5v-gone": DEAF,
    "5v-dips": DEAF,
    "head-silent": DEAF,
    "microphone-ribbon": Cut(deaf=True),
    "mac-stops": Cut(asleep=True, away=True, light=MAC),
    "claude-slow": Cut(answers=Line.NO_CONNECTION, light=CLAUDE, lasts=18),
    "claude-down": Cut(answers=Line.NO_CONNECTION, light=CLAUDE),
    "check-slow": Cut(answers=Line.STOPPED, light=CLAUDE, lasts=12),
    "check-down": Cut(answers=Line.NO_CONNECTION, light=CLAUDE),
}


class Wrong(Exception):
    """Something that had to be so wasn't."""


async def _try(w: Whole, name: str, cut: Cut) -> None:
    await w.calls()
    await w.asks("what is a snail", "A snail is an animal.")
    await w.settles()
    await w.until(lambda: _only(w, None), 10, "not every light on his back is green")
    await w.calls()
    w.will_say(*ANSWER)
    await w.says("where does it live")
    second = ANSWER[1]
    await w.until(lambda: second in w.judge.started, 15, "he didn't begin his second")
    await w.cut(name)
    ends = time.monotonic() + cut.lasts
    if cut.asleep:
        await w.until(lambda: not w.lit, SOON, "his lights still said that he hears")
    if cut.away:
        await w.until(lambda: w.judge.gone, SOON + 1, "the Mac still had him")
    if cut.deaf:
        await w.until(lambda: w.shows_deaf, 5, "he didn't show that he can't hear")
    elif name in STAYS_AWAKE:
        await _answers(w, cut)
    if cut.says:
        sentences = w.judge.spoken
        what = f"he never said {cut.says!r}"
        await w.until(lambda: any(cut.says in x for x in sentences), 10, what)
    if cut.light is not None:
        await w.until(lambda: _only(w, cut.light), 10, "the wrong light on his back")
    await asyncio.sleep(max(0.0, ends - time.monotonic()))
    await w.mend(name)
    await _comes_back(w, name, "where does it live")


def _only(w: Whole, which: int | None) -> bool:
    """Is that light, and no other, amber or red? A dark one tells nobody anything."""
    each = enumerate(w.last_lights)
    return all(x in ("amber", "red") if i == which else x == "green" for i, x in each)


async def _answers(w: Whole, cut: Cut) -> None:
    """He finishes what he was saying, and is asked something else."""
    await w.until(lambda: w.heard_whole(ANSWER[2]), 15, "he didn't finish his answer")
    if cut.answers is None:
        await w.asks("is it big", "It is very small.")
        wrong = w.told().get("wrong", {"mention": []})["mention"]
        if [x["part"] for x in wrong] != [x for x in [cut.told] if x]:
            raise Wrong(f"he was told that this is wrong with him: {wrong}")
        return
    line = w.home.lines[cut.answers]
    w.will_say("It is very small.")
    await w.says("is it big")
    await w.until(lambda: w.heard_whole(line), 25, f"he never said {line!r}")
    if "It is very small." in w.judge.spoken:
        raise Wrong("he said what no check had passed")
    warned = partial(w.begins_with, WARNING)
    await w.until(warned, 15, "he didn't say where to go if something is wrong")
    if cut.answers is Line.NO_CONNECTION:
        await w.until(lambda: not w.lit, 15, "he didn't go back to sleep")


async def _comes_back(w: Whole, name: str, *also: str) -> None:
    """And all that he was asked, `also` included, is in his record once."""
    before = len(w.judge.spoken)
    if name not in STAYS_AWAKE:
        await asyncio.sleep(2)
        if w.judge.spoken[before:]:
            raise Wrong("he spoke by himself when he came back")
    await w.calls()
    await w.asks("what does it eat", "It eats leaves.")
    await w.until(lambda: _only(w, None), 10, "not every light on his back is green")
    heard = w.heard()
    for words in ("what is a snail", *also, "what does it eat"):
        if heard.count(words) != 1:
            raise Wrong(f"{words!r} is {heard.count(words)} times in his record")


STAYS_AWAKE = {n for n, c in CUTS.items() if not (c.asleep or c.away or c.either)}


# ---- two at once ----


async def _two(w: Whole, first: str, second: str) -> None:
    await w.calls()
    await w.asks("what is a snail", "A snail is an animal.")
    w.will_say(*ANSWER)
    await w.says("where does it live")
    await w.until(lambda: ANSWER[0] in w.judge.started, 15, "he didn't begin")
    if second == POOR:  # that's under all of it
        first, second = second, first
    await w.cut(first)
    await asyncio.sleep(1)
    if second != first:
        await w.cut(second)
        await asyncio.sleep(3)
        await w.mend(second)
    await w.mend(first)
    await asyncio.sleep(1)
    await _comes_back(w, first, "where does it live")


# ---- stories ----


async def _night(w: Whole) -> None:
    """He's told something in the evening, and nobody calls him again that day. He
    dreams by himself, and has it in mind in the morning."""
    fact = "Bertram has a chess match on Friday."
    w.claude.notes, w.claude.dreams = [[fact_(fact)]], plainly
    w.clock_to(18)
    await w.calls()
    await w.asks("my chess match is on friday", "Good luck with it!")
    w.clock_to(23)
    await w.until(lambda: not w.lit, 90, "he didn't fall asleep")
    await w.until(lambda: w.claude.noted, 90, "he took no notes")
    w.clock_to(4, 30)
    await w.until(w.has_dreamt, 200, "he didn't dream")
    if w.judge.spoken[1:]:
        raise Wrong("he spoke in the night")
    w.clock_to(9)
    await w.calls()
    await w.asks("good morning", "Good morning!")
    if fact not in str(w.claude.asked[-1].messages):
        raise Wrong("he didn't have it in mind the next morning")


async def _secret(w: Whole) -> None:
    """Switched off in the middle of his answer to a confidence."""
    await w.calls()
    w.will_say("You can always tell me.", "It might help to say sorry, you know.")
    await w.says("i have a secret i broke the blue vase")
    await w.until(lambda: len(w.judge.started) > 1, 15, "he didn't answer")
    await w.cut("switched-off")
    await asyncio.sleep(3)
    await w.mend("switched-off")
    before = len(w.judge.spoken)
    await w.until(lambda: w.connected, 30, "he never called the Mac")
    await asyncio.sleep(8)
    if w.judge.spoken[before:] or w.lit:
        raise Wrong("he did something by himself when he came back")
    if w.heard() != ["i have a secret i broke the blue vase"]:
        raise Wrong(f"this is in his record: {w.heard()}")
    await w.calls()
    await w.asks("what is a snail", "A snail is an animal.")


async def _short_stalls(w: Whole) -> None:
    """Up to 0.9 s, nothing is lost: what's said comes late, and "stop" still counts."""
    await w.calls()
    w.room.mac.stalls_last(0.6, 0.9)
    for heard, *answer in (
        ("what is a snail", "A snail is an animal."),
        ("where does it live", *ANSWER),
    ):
        w.will_say(*answer)
        before = len(w.judge.ended)
        # The first stall comes half a second after this, in the middle of the words.
        await w.cut("wifi-stalls")
        await w.says(heard)
        done = lambda: len(w.judge.ended) >= before + len(answer)  # noqa: B023, E731
        await w.until(done, 25, f"he didn't answer {heard!r}")
        await w.mend("wifi-stalls")
        if not w.awake:
            raise Wrong("he fell asleep")
    w.will_say("He met a fox one night.", "They had tea and talked about the weather.")
    begun = len(w.judge.started)
    await w.says("what did he do")
    await w.until(lambda: len(w.judge.started) > begun, 15, "he didn't begin")
    await w.cut("wifi-stalls")
    await asyncio.sleep(0.3)
    await w.stops_him()
    await w.until(lambda: w.judge.ended[-1][1] is Said.STOPPED, 3, "he didn't stop")
    if w.heard()[:2] != ["what is a snail", "where does it live"]:
        raise Wrong(f"this is in his record: {w.heard()}")


async def _flat(w: Whole) -> None:
    """He says so, says goodbye, sleeps, and answers nobody until he's charging and has
    been switched off and on."""
    empty = "battery-empty"
    await w.calls()
    await w.asks("what is a snail", "A snail is an animal.")
    await w.settles()
    await w.calls()
    await w.cut(empty)
    for line in ("My battery is nearly empty", "My battery is empty"):
        said = partial(w.begins_with, line)
        await w.until(said, 30, f"he never said {line!r}")
    await w.until(lambda: not w.lit, 5, "he didn't fall asleep")
    before = len(w.judge.spoken)
    await w.names_him()
    await asyncio.sleep(4)
    if w.lit or w.judge.spoken[before:]:
        raise Wrong("he woke with an empty battery")
    await w.cut("charger-in")
    await w.mend(empty)
    await w.cut(OFF_TOO)
    await asyncio.sleep(3)
    await w.mend(OFF_TOO)
    await asyncio.sleep(2)
    await _comes_back(w, empty)
    await w.mend("charger-in")


async def _phones(w: Whole, cut: str) -> None:
    """He can't say it himself, so the adults' phones get one message, and not five."""
    await w.calls()
    await w.asks("what is a snail", "A snail is an animal.")
    await w.settles()
    await w.cut(cut)
    await w.until(lambda: w.phones.got, 240, "no phone heard of it")
    await asyncio.sleep(70)
    got = [m.words for m in w.phones.got]
    if len(got) != 1 or not got[0].startswith("Something is wrong with"):
        raise Wrong(f"the phones got {got}")
    await w.mend(cut)
    await _comes_back(w, cut)


async def _called(w: Whole) -> None:
    """Somebody says his name while he talks. He stops at once, says no more of that,
    and listens."""
    await w.calls()
    w.will_say(*ANSWER)
    await w.says("where does it live")
    await w.until(lambda: ANSWER[1] in w.judge.started, 15, "he didn't begin")
    await w.names_him()
    await w.until(lambda: w.judge.ended[-1][1] is Said.STOPPED, 1, "he didn't stop")
    spoken = len(w.judge.spoken)
    await asyncio.sleep(3)
    if w.judge.spoken[spoken:] or w.heard_whole(ANSWER[1]) or not w.lit:
        raise Wrong("he went on, or he isn't listening")
    await w.asks("is it big", "It is very small.")


async def _quiet_hour(w: Whole) -> None:
    """Nobody talks to him for an hour. No light on his back may turn red for that, or
    people would look for what's broken."""
    await w.calls()
    await w.asks("what is a snail", "A snail is an animal.")
    await w.until(lambda: not w.lit, 90, "he didn't fall asleep")
    spoken, ends = len(w.judge.spoken), time.monotonic() + 3600
    while time.monotonic() < ends:
        await asyncio.sleep(1)
        if w.red:
            raise Wrong(f"these lights on his back are red: {w.red}")
        if w.lit or w.judge.spoken[spoken:]:
            raise Wrong("he woke, or spoke, by himself")
    await w.calls()
    await w.asks("is it big", "It is very small.")


type Story = Callable[[Whole], Awaitable[None]]
STORIES: dict[str, Story] = {
    "a-night": _night,
    "battery-empty": _flat,
    "switched-off-in-a-confidence": _secret,
    "short-stalls": _short_stalls,
    "a-visitor": a_visitor,
    "his-name-in-the-middle": _called,
    **{f"phones-hear-of-{x}": partial(_phones, cut=x) for x in ("usb-gone", "5v-gone")},
}
# These take an hour, so they're only tried when they're asked for by name.
LONG: dict[str, Story] = {"a-quiet-hour": _quiet_hour}
POOR, OFF_TOO = "wifi-poor", "switched-off"
NOT_TRIED = {
    **{k: v for k, v in NOT_YET.items() if k != "mac-stops"},
    "a game, switched off": "he can't play one yet: order 43",
}
# What only matters while he drives, besides what's in CUTS.
ON_WHEELS = ("someone-in-the-way",)
_ALL = (
    *CUTS,
    *STORIES,
    *(f"{x}+{OFF_TOO}" for x in CUTS if x != OFF_TOO),
    *(f"{x}+{POOR}" for x in CUTS if x not in (POOR, OFF_TOO)),
)
TRIPS = trips(CUTS | dict.fromkeys(ON_WHEELS))  # across the invented home
TRIES = tuple(dict.fromkeys(_ALL))  # a story comes before a cut of that name


def _drives(name: str) -> bool:
    return name in TRIPS or name in KNOWN


class StoodStill(Exception):
    """The pretend Pi did, because this Mac was busy: Whole.pi_stood_still."""


async def try_it(name: str, folder: Path) -> list[str]:
    """What was wrong."""
    if trip := ({**TRIPS, **KNOWN}).get(name):
        return await try_trip(trip, folder)
    if name == "a-visitor":
        switched_on()
    async with Whole(folder) as w:
        try:
            if story := (STORIES | LONG).get(name):
                await story(w)
            elif "+" in name:
                await _two(w, *name.split("+"))
            else:
                await _try(w, name, CUTS[name])
        except (TimeoutError, Wrong, Unlike) as e:
            never = w.verdict()
            if w.pi_stood_still() and not never:
                raise StoodStill(w.what_happened()[0]) from e
            return [str(e), *never, *w.what_happened()]
        return w.verdict()


def _fresh(name: str) -> list[str]:
    with tempfile.TemporaryDirectory() as folder:
        try:
            return asyncio.run(try_it(name, Path(folder)))
        except StoodStill:
            raise
        except Exception:
            return [traceback.format_exc()]


def _alone(name: str) -> tuple[int, str]:
    """In a program of its own: they're in real time, and would get in each other's
    way."""
    command, said, code = (sys.executable, __file__, "--here", name), "", AGAIN
    for _ in range(TIMES):
        if code == AGAIN:
            p = subprocess.run(command, capture_output=True, text=True)
            code, said = p.returncode, said + p.stdout + p.stderr
    return code, said.strip()


def _room(ours: int = 0, over: float | None = None) -> float:
    """One trial takes a quarter of a core, and mostly waits."""
    return 2 * not_others(ours // 4, over)


def _one(ours: int = 0, over: float | None = None) -> float:
    """ROS 2 takes 1 GB, and a trip is only worth something if nothing holds it up."""
    return 1


def _all(names: Sequence[str]) -> int:
    bad = 0
    names = sorted(names, key=_drives)  # those last
    still = [x for x in names if not _drives(x)]
    each = chain(
        side_by_side(_alone, still, _room),
        side_by_side(_alone, names[len(still) :], _one),
    )
    for name, (code, said) in zip(names, each, strict=True):
        bad += code != 0
        print(f"{'FAILED' if code else 'passed'} {name}", flush=True)
        if said:
            print("  " + said.replace("\n", "\n  "), flush=True)
    print(f"{len(names) - bad} of {len(names)} passed.")
    return 1 if bad else 0


def main() -> int:
    p = argparse.ArgumentParser("whole-him", description="Tries all of him at once.")
    p.add_argument("names", nargs="*", metavar="NAME")
    p.add_argument("--times", type=int, default=1)
    p.add_argument("--list", action="store_true", help="only say what there is")
    p.add_argument("--here", metavar="NAME", help="one, in this program")
    a = p.parse_args()
    if a.list:
        print("\n".join([*TRIES, *TRIPS]))
        print("\nOnly by name, because they take an hour:", *LONG)
        print("\nOnly by name, because it's a known gap:", *KNOWN)
        print("\nNot tried:")
        print("\n".join(f"  {k}: {v}" for k, v in NOT_TRIED.items()))
        return 0
    if unknown := [
        x for x in [*a.names, a.here] if x and x not in (*TRIES, *LONG, *TRIPS, *KNOWN)
    ]:
        p.error(f"there's no {', '.join(unknown)}: see --list")
    if a.here:
        try:
            wrong = _fresh(a.here)
        except StoodStill as e:
            print(f"This Mac stood still, so it says nothing: {e}")
            return AGAIN
        print("\n".join(dict.fromkeys(wrong)))
        return 1 if wrong else 0
    return _all([*(a.names or (*TRIES, *TRIPS))] * a.times)


if __name__ == "__main__":
    sys.exit(main())
