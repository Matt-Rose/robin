"""How far out is his lidar? What was put into a pretend one has to come out again."""

import json
import math
import random
import subprocess
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import pytest
from room import Leg, Room, Wall
from test_body_wired import House

from robin.body.lidar import EACH, hidden, wrap
from robin.body.shape import FRONT, LIDAR
from robin.body.wall import FINE, LEG, Judged, Unfit, judge, leg, told, told_leg
from robin.body.wall_look import look, once
from robin.body.wire import HIMSELF, NOTHING, Slice
from robin.braking_run import NotReady

lidar_wall = pytest.importorskip("lidar_wall")

type Out = Callable[[float], float]  # mm further at that many degrees
STEP = 0.72  # degrees between two readings


def turns(
    far: float = 1000,
    count: int = 60,
    spread: float = 5,
    out: Out = lambda _: 0,
    together: float = 0,
    missing: float = 0,
    stray: float = 0,
    askew: float = 0,
    leg: tuple[float, float] | None = None,
    moves: float = 0,
) -> list[Slice]:
    """In front of an endless wall. `leg`: degrees wide, and mm in front of it."""
    rng = random.Random(1)
    found: list[Slice] = []
    angle, now, last = 100.0, 10.0, 0.0
    total = round(count * 360 / STEP / 40)
    for i in range(total):
        start, mm = angle, list[int]()
        for _ in range(40):
            slant = wrap(angle - askew)
            fresh = rng.gauss(0, spread)
            last = together * last + math.sqrt(1 - together**2) * fresh
            if hidden(angle):
                mm.append(HIMSELF)
            elif abs(slant) > 85 or rng.random() < missing:
                mm.append(NOTHING)
            else:
                true = (far + moves * (i > total / 2)) / math.cos(math.radians(slant))
                if leg and abs(angle) < leg[0] / 2:
                    true -= leg[1]
                if rng.random() < stray:
                    true += 400
                mm.append(round(true + out(angle) + last))
            angle = wrap(angle - STEP + 0.0007)  # its turns never quite fit
        found.append(Slice(now, EACH, start, -STEP, tuple(mm)))
        now += 40 * EACH
    return found


def wide(j: Judged) -> list[float]:
    return [b.spread for b in j.bands.values()]


@pytest.mark.parametrize("spread", [2, 5, 15])
def test_the_spread_that_went_in_comes_out(spread: float) -> None:
    j = judge(turns(500, spread=spread), 500, 1800)
    assert list(j.bands) == ["straight on", "at 45 degrees", "at 70 degrees"]
    assert wide(j) == pytest.approx([spread] * 3, rel=0.12)
    straight = j.bands["straight on"]
    assert straight.bent < spread
    assert abs(straight.together) < 0.1
    assert straight.missing == straight.stray == 0
    assert j.turns == pytest.approx(60, abs=1)


def test_its_limits_are_the_interfaces() -> None:
    words = [
        told(judge(turns(spread=s, count=40), 1000, 1200), 1000)[-1] for s in (4, 7, 12)
    ]
    assert [w.split()[0] for w in words] == ["Fine.", "Unsure:", "Too"]
    assert all("guess" in w for w in words)


def test_a_wall_that_looks_bent_isnt_a_spread() -> None:
    j = judge(turns(out=lambda a: 12 * math.cos(math.radians(9 * a))), 1000, 1200)
    straight = j.bands["straight on"]
    assert straight.bent == pytest.approx(12, abs=4)
    assert straight.spread == pytest.approx(5, rel=0.15)


def test_neighbours_that_are_out_together_are_told_from_single_ones() -> None:
    alone, both = (judge(turns(spread=14, together=t), 1000, 1200) for t in (0, 0.8))
    assert abs(alone.bands["straight on"].together) < 0.1
    assert both.bands["straight on"].together == pytest.approx(0.8, abs=0.1)
    assert both.legs > 3 * alone.legs, "the same spread, and many more false legs"


def test_what_is_missing_and_what_is_far_off_dont_count_as_spread() -> None:
    j = judge(turns(missing=0.1, stray=0.05), 1000, 1200)
    straight = j.bands["straight on"]
    assert straight.missing == pytest.approx(0.1, abs=0.02)
    assert straight.stray == pytest.approx(0.045, abs=0.02)
    assert straight.spread == pytest.approx(5, rel=0.1)


def test_an_error_thats_the_same_everywhere_is_said_by_itself() -> None:
    j = judge(turns(1020), 1000, 1200)
    assert j.wall.mm == pytest.approx(1020, abs=2)
    assert j.spread < 1.2 * FINE and not j.legs
    assert "+20 mm" in told(j, 1000)[0]


def test_what_the_wall_is_too_short_for_isnt_measured() -> None:
    j = judge(turns(1000), 1000, 1300)
    assert list(j.bands) == ["straight on", "at 45 degrees"]
    assert any("70 degrees: not measured" in x for x in told(j, 1000))
    assert list(judge(turns(4000), 4000, 1000).bands) == ["straight on"]


def test_beyond_the_end_of_the_wall_nothing_counts() -> None:
    def corner(angle: float) -> float:
        return -300 if abs(math.tan(math.radians(angle))) > 0.6 else 0

    j = judge(turns(out=corner), 1000, 600)
    assert j.bands["straight on"].stray == 0 and not j.legs
    with pytest.raises(Unfit, match="one plain wall"):
        judge(turns(out=corner), 1000, 1500)


@pytest.mark.parametrize(
    ("found", "words"),
    [
        (turns(moves=30), "moved"),
        (turns(1300), "1300 mm from his lidar, and not 1000"),
        (turns(askew=14), "14 degrees to his left"),
        (turns(askew=-14), "14 degrees to his right"),
        (turns(missing=1), "too little"),
        ([], "said nothing"),
    ],
)
def test_what_says_nothing_about_his_lidar_isnt_judged(
    found: list[Slice], words: str
) -> None:
    with pytest.raises(Unfit, match=words):
        judge(found, 1000, 1200)


def test_a_leg_is_seen_or_it_isnt() -> None:
    s = leg(turns(leg=(2.2, 70)), 1000, 1200)
    assert s.seen == s.turns and s.readings == 3
    assert s.out == pytest.approx(70, abs=3)
    assert "in 100% of them" in told_leg(s)[0]
    assert leg(turns(), 1000, 1200).seen == 0
    assert leg(turns(leg=(2.2, LEG - 10)), 1000, 1200).seen < 5


# ---- the Pi's half ----

FAR = 1000


def in_front_of_a_wall(**more: Leg) -> House:
    x = LIDAR[0] + FAR
    room = Room(wall=[Wall(x, -2000, x, 2000)], **{k: [v] for k, v in more.items()})
    house = House(around=True)
    house.lidar.room = room
    return house


def test_the_whole_way_from_his_lidar() -> None:
    house = in_front_of_a_wall()
    text = look(house, 4)
    assert not house.lidar.turning, "it has stopped"
    assert house.robot.travel == 0
    j = judge(lidar_wall.slices(text), FAR, 1800)
    assert j.turns == pytest.approx(40, abs=2)
    assert j.wall.mm == pytest.approx(FAR, abs=2)
    assert j.bands["straight on"].spread == pytest.approx(5, rel=0.15)


def test_without_his_eyes_nothing_is_recorded() -> None:
    house = House(around=True, head=False)
    with pytest.raises(NotReady, match="eyes"):
        look(house, 1)
    assert 0x82 not in house.lidar.commands


def test_when_the_mac_goes_the_lidar_still_stops() -> None:
    house = in_front_of_a_wall()
    plain = house.sleep

    def watched(seconds: float) -> None:
        plain(seconds)
        if 0x82 in house.lidar.commands and house.clock() > 8:
            raise NotReady("nobody is there any more")

    house._sleep = once(watched, plain)  # type: ignore[reportPrivateUsage]
    with pytest.raises(NotReady, match="nobody"):
        look(house, 30)
    assert 0x82 in house.lidar.commands, "it did turn"
    assert not house.lidar.turning and not house.lidar.speed


# ---- the Mac's half ----


def test_every_place_is_asked_for_and_kept_and_a_bad_one_asked_for_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert FRONT - LIDAR[0] == lidar_wall.AHEAD
    thin = (2.2, 70.0)
    given = [
        turns(500, 40),
        turns(1000, 40, moves=40),  # he was moved
        turns(1000, 40),
        turns(2000, 40),
        None,  # he didn't answer
        turns(4000, 40),
        turns(1000, 40, leg=thin),
    ]
    answers = ["", "", "", "", "", "", "", "s"]

    def run(command: str) -> subprocess.CompletedProcess[str]:
        assert "wall_look" in command
        found = given.pop(0)
        if found is None:
            return subprocess.CompletedProcess(command, 1, "", "his lidar is silent")
        out = "".join(json.dumps(asdict(s)) + "\n" for s in found)
        return subprocess.CompletedProcess(command, 0, out, "")

    def ask(_: str) -> str:
        return answers.pop(0)

    assert lidar_wall.session(run, ask, tmp_path, 1800) == 5
    assert not given and not answers
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "leg-plain-01.jsonl",
        "wall-1000-01.jsonl",
        "wall-2000-01.jsonl",
        "wall-4000-01.jsonl",
        "wall-500-01.jsonl",
    ]
    said = capsys.readouterr().out
    assert "He was moved" in said and "his lidar is silent" in said
    assert f"bumper {500 - lidar_wall.AHEAD} mm" in said
