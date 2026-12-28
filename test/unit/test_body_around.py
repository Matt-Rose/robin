"""What he senses around him, all the way to the Mac: the lidar, the gyro and his wheels
in a made-up room, with both of his programs."""

import math
from dataclasses import replace
from pathlib import Path

import pytest
from body_sim import Net, World
from room_sim import ROOM
from safety_sim import Robot

from robin.body.around import Fitted, fitted
from robin.body.drive import IDLE
from robin.body.faults import CANNOT, SEEN
from robin.body.shape import LIDAR, TRACK
from robin.body.wire import (
    HIMSELF,
    NOTHING,
    Allow,
    Arm,
    Drive,
    Eye,
    EyeLook,
    Eyes,
    Gyro,
    Look,
    Sleep,
    Slice,
    Sound,
    Trouble,
    Wheels,
)
from robin.head_link import Sign


def willing() -> World:
    w = World(pico=Robot(battery_mv=13_200), sensing=True)
    w.wake()
    w.mac.say(Allow(True))
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(1500)
    return w


def sensing() -> World:
    w = willing()
    w.mac.say(Arm(w.mac.seen))
    w.run(5000)
    assert w.got(Slice)
    return w


def off(x: float, y: float) -> float:
    """mm from the nearest wall."""
    found = math.inf
    for x1, y1, x2, y2 in ROOM:
        dx, dy = x2 - x1, y2 - y1
        share = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        found = min(found, math.hypot(x - x1 - share * dx, y - y1 - share * dy))
    return found


def test_the_mac_can_draw_the_room_from_what_reaches_it_while_he_drives() -> None:
    """It uses nothing else: his wheels say how far, the gyro which way, and the lidar
    what's there. Each at its own time, because he moves all the while."""
    w = sensing()
    w.mac.heard.clear()
    w.run(200)
    w.mac.going = 200, 0.8
    w.run(6000)
    assert w.pico and w.pico.travel > 500
    turns = [(g.at, math.radians(g.yaw)) for g in w.got(Gyro)]
    rolled = [(m.at, sum(m.odometer) / 2) for m in w.got(Wheels)]
    start = next(yaw for at, yaw in turns if at >= rolled[0][0])
    # Where he was, step by step
    path: list[tuple[float, float, float, float]] = [(rolled[0][0], 0, 0, 0)]
    x = y = 0.0
    for (_, before), (at, after) in zip(rolled, rolled[1:], strict=False):
        yaw = min(turns, key=lambda t: abs(t[0] - at))[1] - start
        middle = (path[-1][3] + yaw) / 2 if abs(path[-1][3] - yaw) < 1 else yaw
        x += (after - before) * math.cos(middle)
        y += (after - before) * math.sin(middle)
        path.append((at, x, y, yaw))
    errors: list[float] = []
    for s in w.got(Slice)[60:]:
        for i in range(0, 40, 8):
            if s.mm[i] in (NOTHING, HIMSELF):
                continue
            at = s.at + i * s.each
            if not path[0][0] < at < path[-1][0]:
                continue
            k = next(k for k, p in enumerate(path) if p[0] >= at)
            (t0, x0, y0, _), (t1, x1, y1, _) = path[k - 1], path[k]
            part = (at - t0) / (t1 - t0)
            yaw = min(turns, key=lambda t: abs(t[0] - at))[1] - start
            px = x0 + (x1 - x0) * part + LIDAR[0] * math.cos(yaw)
            py = y0 + (y1 - y0) * part + LIDAR[0] * math.sin(yaw)
            angle = yaw + math.radians(s.start + i * s.step)
            errors.append(
                off(px + s.mm[i] * math.cos(angle), py + s.mm[i] * math.sin(angle))
            )
    errors.sort()
    assert len(errors) > 2000
    assert errors[len(errors) // 2] < 15 and errors[int(len(errors) * 0.95)] < 60
    assert not w.wrong and TRACK


def test_it_turns_from_the_first_wish_to_drive_until_he_parks() -> None:
    w = willing()
    w.run(2000)
    assert not w.lidar.turning and not w.got(Slice)
    w.mac.say(Drive(w.mac.seen, 0, 0))
    w.run(500)
    assert not w.lidar.turning, "that's no wish to move"
    w.mac.say(Arm(w.mac.seen))
    w.run(500)
    assert w.lidar.turning
    w.run(round(IDLE * 1000) - 1000)
    assert w.lidar.turning
    w.run(1000)
    assert not w.lidar.turning


def test_a_bump_doesnt_blind_him() -> None:
    w = sensing()
    w.mac.going = 100, 0
    w.run(1000)
    assert w.pico
    w.pico.set("bump_left", 1)
    w.run(300)
    w.pico.set("bump_left", 0)
    w.mac.heard.clear()
    w.run(3000)
    assert w.got(Wheels)[-1].state == "stopped" and len(w.got(Slice)) > 300


@pytest.mark.parametrize("why", ["asleep", "dark", "forbidden", "head", "main"])
def test_it_stops_as_soon_as_he_may_not_drive(why: str) -> None:
    w = sensing()
    match why:
        case "asleep":
            w.mac.say(Sleep())
        case "dark":
            w.mac.say(Eyes(None))
        case "forbidden":
            w.mac.say(Allow(False))
        case "head":
            w.unplugged = True
        case _:
            w.stuck = True
    w.run(1500)
    assert not w.lidar.turning
    assert not w.wrong
    w.mac.heard.clear()
    w.run(1000)
    assert not w.got(Slice)


def test_a_no_stops_it_sooner_than_silence_does() -> None:
    w = sensing()
    w.mac.say(Allow(False))
    w.run(400)
    assert not w.lidar.turning


def test_the_gate_asks_about_each_reading_itself() -> None:
    w = sensing()
    gate = w.body.gate
    w.driver_stuck = True  # nothing comes from there
    w.run(200)
    w.mac.heard.clear()
    now = w.clock()
    a_slice, a_gyro = Slice(now, 0.0002, 0, -0.7, (1,)), Gyro(now, *[0.0] * 6)
    gate.sense(a_slice)
    gate.sense(replace(a_slice, at=w.body.attention.since - 0.1))
    gate.sense(a_gyro)
    gate.sense(replace(a_gyro, at=w.body.attention.since - 0.1))
    w.run(50)
    assert len(w.got(Slice)) == len(w.got(Gyro)) == 1
    w.mac.say(Eyes(None))
    w.run(1000)
    gate.sense(replace(a_slice, at=w.clock()))
    gate.sense(replace(a_gyro, at=w.clock()))
    w.run(50)
    assert len(w.got(Slice)) == 1 and len(w.got(Gyro)) == 2, "only the lidar needs eyes"
    for m in (a_slice, a_gyro):
        with pytest.raises(TypeError):
            gate.tell(m)


def test_nothing_of_either_leaves_while_he_sleeps() -> None:
    w = sensing()
    w.mac.say(Sleep())
    w.run(500)
    w.mac.heard.clear()
    w.run(3000)
    assert not w.got(Slice) and not w.got(Gyro) and not w.wrong


def lids(w: World) -> int:
    """How many of the right eye's lights are open."""
    return sum(max(x) > 50 for x in w.head.lights[:8])


def test_a_sleepy_look_opens_while_the_lidar_turns() -> None:
    w = willing()
    drowsy = EyeLook(upper=0.95, soft=0.1)
    w.mac.say(Look(right=drowsy, left=drowsy, change=0))
    w.run(1500)
    assert lids(w) <= 2
    w.mac.say(Arm(w.mac.seen))
    w.run(300)
    assert w.lidar.turning and lids(w) >= 4
    w.run(5000)
    w.mac.say(Look(right=drowsy, left=drowsy, change=0))
    w.run(500)
    assert w.lidar.turning and lids(w) >= 4
    w.mac.say(Allow(False))
    w.run(3000)
    assert not w.lidar.turning and lids(w) <= 2


def test_a_look_that_changes_slowly_from_closed_eyes_doesnt_hide_it_either() -> None:
    w = willing()
    shut = EyeLook(upper=0.95, soft=0.1)
    w.mac.say(Look(right=shut, left=shut, change=0))
    w.run(500)
    w.mac.say(Look(change=5))
    w.run(500)
    assert lids(w) <= 2
    w.mac.say(Arm(w.mac.seen))
    w.run(300)
    assert w.lidar.turning and lids(w) >= 4


def test_a_slow_link_loses_readings_and_never_his_hearing() -> None:
    w = sensing()
    w.net.up = 45  # bytes a ms. His sound takes 32
    w.run(1000)
    w.mac.heard.clear()
    w.run(4000)
    heard = sum(len(s.data) for s in w.got(Sound))
    assert heard >= 0.98 * 4 * 32_000
    assert 50 < len(w.got(Slice)) < 480 and not w.wrong


def there(w: World) -> set[tuple[str, str]]:
    return {(s.part, s.what) for s in w.got(Trouble)[-1].seen if s.there}


def test_each_is_a_fault_when_its_lost_and_stops_nothing() -> None:
    w = World(pico=Robot(battery_mv=13_200), sensing=True)
    w.wake()
    w.mac.say(Allow(True))
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(17_000)
    w.say_name()
    assert there(w) == set()
    w.mac.going = 150, 0.5
    w.run(4000)
    assert w.pico
    w.lidar_unplugged = w.gyro.dumb = True
    w.run(6000)
    assert there(w) == {("lidar", "silent"), ("gyro", "silent")}
    assert w.pico.speed > 50
    w.lidar_unplugged = w.gyro.dumb = False
    w.run(14_000)
    assert there(w) == set()
    assert {"lidar", "gyro"} <= CANNOT.keys()
    assert {"no readings", "error", "silent"} <= SEEN.keys()


def test_without_the_program_that_drives_nobody_knows_how_they_are() -> None:
    w = sensing()
    w.run(12_000)
    w.driver_stuck = True
    w.run(4000)
    assert {"lidar", "gyro"} <= set(w.got(Trouble)[-1].unsure)


def test_closing_his_eyes_waits_for_what_the_lidar_said_and_no_more_follows() -> None:
    w = sensing()
    w.net = Net(delay=40)  # so something is always on its way
    w.run(300)
    assert Sign.EYES in w.body.gate.holding
    w.mac.say(Eyes(None))
    w.run(1500)
    assert Sign.EYES not in w.visible and not w.wrong
    w.mac.heard.clear()
    w.run(500)
    assert not w.got(Slice)


@pytest.mark.parametrize("line", ['lidar_front = "90"', "lidar_front = nan"])
def test_a_wrong_number_costs_him_his_lidar_and_not_his_wheels(
    line: str, tmp_path: Path
) -> None:
    file = tmp_path / "robin.toml"
    file.write_text(line + "\ngyro_left = 1\n")
    assert fitted(file) == Fitted(lidar="")
    file.write_text("gyro_left = 2\nlidar_front = 90\n")
    assert fitted(file) == Fitted(gyro="", lidar_front=90)
