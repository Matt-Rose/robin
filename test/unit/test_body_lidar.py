"""The lidar's conversation, with a pretend one that follows the maker's protocol."""

import math
import random

import pytest
from room_sim import PLACE, ROOM, Pose, PretendLidar, ray

from robin.body import lidar
from robin.body.lidar import STRUTS, Lidar, hidden, wrap
from robin.body.shape import LIDAR
from robin.body.wire import HIMSELF, NOTHING, Slice

STILL: Pose = (300, 200, 0.4)


class Table:
    """The two of them on a table, joined by two wires."""

    def __init__(self, pose: Pose = STILL, front: float = 0, **knobs: float) -> None:
        self.ms = 0
        self.at = pose
        self.turns = 0.0  # radians a second
        self.its = PretendLidar(lambda: self.at, front=front)
        for name, value in knobs.items():
            setattr(self.its, name, value)
        self.ours = Lidar(lambda: self.ms / 1000, front)
        self.wanted = False
        self.pulled = False
        self.found: list[Slice] = []
        self.poses: list[Pose] = [pose]

    def run(self, ms: int) -> list[Slice]:
        """What was found meanwhile."""
        self.found = []
        for _ in range(ms):
            self.ms += 1
            x, y, heading = self.at
            self.at = x, y, heading + self.turns / 1000
            self.poses.append(self.at)
            self.its.step()
            if self.ms % 19 == 0:
                came = self.its.read()
                say, slices = self.ours.tick(b"" if self.pulled else came, self.wanted)
                if not self.pulled:
                    self.its.write(say)
                self.found += slices
        return self.found

    def pose(self, at: float) -> Pose:
        return self.poses[min(max(round(at * 1000), 0), len(self.poses) - 1)]


def scanning(pose: Pose = STILL, front: float = 0, **knobs: float) -> Table:
    t = Table(pose, front, **knobs)
    t.wanted = True
    t.run(4000)
    return t


def worst(t: Table) -> float:
    """mm between the farthest-out point and its wall, by the pose at its own time."""
    found = 0.0
    for s in t.found:
        for i, mm in enumerate(s.mm):
            if mm in (NOTHING, HIMSELF):
                continue
            x, y, heading = t.pose(s.at + i * s.each)
            x += PLACE[0] * math.cos(heading)
            y += PLACE[0] * math.sin(heading)
            angle = heading + math.radians(s.start + i * s.step)
            px, py = x + mm * math.cos(angle), y + mm * math.sin(angle)
            found = max(found, min(distance(w, px, py) for w in ROOM))
    return found


def distance(wall: tuple[float, float, float, float], x: float, y: float) -> float:
    x1, y1, x2, y2 = wall
    dx, dy = x2 - x1, y2 - y1
    share = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - x1 - share * dx, y - y1 - share * dy)


@pytest.mark.parametrize("front", [0, 90, 211.5])
def test_the_room_has_its_real_shape_whichever_way_the_lidar_points(
    front: float,
) -> None:
    t = scanning(front=front)
    slices = t.run(1000)
    assert 120 <= len(slices) <= 126
    assert worst(t) < 40


def test_it_has_it_while_he_spins_too_because_each_reading_has_its_own_time() -> None:
    t = scanning()
    t.turns = 1.5
    t.run(3000)
    assert worst(t) < 60


def test_times_are_true_to_a_few_ms_and_even() -> None:
    t = scanning()
    slices = t.run(1000)
    steps = [b.at - a.at for a, b in zip(slices, slices[1:], strict=False)]
    assert all(0.006 < s < 0.010 for s in steps)
    # The last came no earlier than its last reading.
    last = slices[-1]
    assert 0 < t.ms / 1000 - (last.at + 39 * last.each) < 0.04


def test_what_his_struts_hide_is_him_and_nothing_else_is() -> None:
    t = scanning()
    t.run(1000)
    his: list[float] = []
    for s in t.found:
        for i, mm in enumerate(s.mm):
            assert mm != 95, "a strut was taken for a wall"
            bearing = wrap(s.start + i * s.step)
            assert hidden(bearing) == (mm == HIMSELF)
            his += [bearing] * (mm == HIMSELF)
    for a, b in STRUTS:
        assert any(a < wrap(h) < b or a < wrap(h) + 360 < b for h in his)
    assert len(his) / (40 * len(t.found)) == pytest.approx(34 / 360, abs=0.02)


def test_nothing_that_came_back_is_told_apart_from_him() -> None:
    t = scanning(glass=0.3)
    t.run(500)
    every = [mm for s in t.found for mm in s.mm]
    assert 0.2 < every.count(NOTHING) / len(every) < 0.35


def test_it_turns_only_while_its_wanted() -> None:
    t = Table()
    t.run(3000)
    assert not t.its.turning and not t.ours.turning and not t.ours.fault
    assert 0x82 not in t.its.commands
    t.wanted = True
    assert t.run(4000) and t.its.turning and t.ours.turning
    t.wanted = False
    t.run(100)
    assert not t.its.turning
    assert t.ours.turning, "it still coasts"
    t.run(1500)
    assert not t.ours.turning and not t.ours.fault
    t.wanted = True
    assert t.run(4000)


def test_one_that_still_turned_from_before_is_stopped() -> None:
    """As after a crash of the program."""
    t = Table()
    t.its.write(lidar.scan(1))
    t.its.step()
    assert t.its.turning
    t.run(40)
    assert not t.its.turning


def test_a_damaged_or_lost_byte_costs_readings_and_never_makes_a_wrong_one() -> None:
    t = scanning()
    whole = len(t.run(1000))
    for knob in ("damaged", "lost"):
        t = scanning()
        setattr(t.its, knob, 0.001)
        assert whole / 2 < len(t.run(5000)) / 5 < whole
        assert worst(t) < 40
        assert not t.ours.fault


def test_nonsense_never_makes_a_reading_or_stops_the_program() -> None:
    r = random.Random(3)
    t = scanning()
    for _ in range(2000):
        t.ms += 19
        assert not t.ours.tick(r.randbytes(r.randrange(300)), r.random() < 0.9)[1]


@pytest.mark.parametrize(
    ("knob", "fault"),
    [
        ("stalled", "no readings"),
        ("dumb", "silent"),
        ("broken", "error"),
    ],
)
def test_what_goes_wrong_is_noticed_and_mends(knob: str, fault: str) -> None:
    t = scanning()
    setattr(t.its, knob, True)
    if knob == "broken":
        t.its.turning = False  # it stops by itself
    t.run(9000)
    assert t.ours.fault == fault
    t.run(2000)
    assert not t.found, "it stands still, and yet it reads"
    setattr(t.its, knob, False)
    t.run(15_000)
    assert t.found and not t.ours.fault


def test_a_lead_pulled_out_is_noticed_and_works_again_when_its_back() -> None:
    t = scanning()
    t.pulled = True
    faults: set[str] = set()
    for tick in range(700):
        t.pulled = tick < 250
        t.run(20)
        faults.add(t.ours.fault)
        assert tick != 249 or t.ours.fault == "silent"
        assert tick > 249 or t.ours.turning, "it never heard that it should stop"
    assert faults == {"", "silent"}, "one lead is one fault"
    assert t.run(1000) and not t.ours.fault and worst(t) < 40


def test_one_that_wont_listen_is_known_to_turn_still() -> None:
    t = scanning()
    t.its.deaf, t.wanted = True, False
    for _ in range(50):
        t.run(100)
        assert t.ours.turning
    assert t.ours.fault == "silent"


def test_so_is_one_that_turned_before_the_program_started() -> None:
    t = scanning()
    t.its.deaf, t.wanted = True, False
    t.ours = Lidar(lambda: t.ms / 1000)
    t.run(3000)
    for _ in range(50):
        t.run(100)
        assert t.its.turning and t.ours.turning


@pytest.mark.parametrize("knob", ["forgets", "mumbles"])
def test_a_single_answer_lost_is_no_fault(knob: str) -> None:
    t = Table()
    t.run(3000)
    setattr(t.its, knob, 1)
    t.wanted = knob == "mumbles"
    for _ in range(60):
        t.run(100)
        assert not t.ours.fault
    assert not getattr(t.its, knob)
    assert bool(t.found) == t.wanted


@pytest.mark.parametrize("many", [4, 7])
def test_after_a_gap_the_times_are_no_worse_than_at_the_start(many: int) -> None:
    """One look out, at most: 20 ms, which is 100 mm at the far wall."""
    t = scanning()
    t.turns = 2.0
    t.run(500)
    for _ in range(5):
        t.its.drops = many
        t.run(150)
        assert t.found and worst(t) < 120


def test_another_make_with_no_dense_mode_isnt_believed() -> None:
    t = Table(plain=True)
    t.wanted = True
    t.run(6000)
    assert t.ours.fault == "no readings" and not t.its.turning


def test_the_command_that_systemd_runs_stops_it() -> None:
    t = scanning()
    lidar.stop(t.its)
    assert not t.its.turning and t.its.commands[-2:] == [0x25, 0x25]


def test_his_shape_and_the_simulators_agree_about_where_it_is() -> None:
    assert LIDAR[:2] == PLACE
    assert ray([(1000, -9, 1000, 9)], 0, 0, 0) == 1000
