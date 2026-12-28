"""What the depth sensors see, shown to the Pi while he's parked. A person holds a hand
in each corner, to find out which sensor is which and which way up (work order 61)."""

import itertools

import pytest
from safety_sim import Robot, cfg

from robin.safety_link import (
    Grid,
    Hazard,
    Limit,
    Link,
    Part,
    Picture,
    State,
    decode,
    encode,
)

UP, DOWN = Part.DEPTH_UP, Part.DEPTH_DOWN
KNOB = {UP: "up", DOWN: "down"}
CORNERS = [(0, 0), (0, 1), (1, 0), (1, 1)]  # row, column. 0, 0 is top left
HAND = 150


def turned(grid: Grid, how: int) -> Grid:
    """What config.hpp would make of it, turned this way."""
    out = [[0] * 8 for _ in range(8)]
    for i, j in itertools.product(range(8), repeat=2):
        row, col = (j, i) if how & 1 else (i, j)
        out[7 - row if how & 2 else row][7 - col if how & 4 else col] = grid[i][j]
    return tuple(tuple(row) for row in out)


def corner_of(grid: Grid) -> tuple[int, int] | None:
    """The one that has the hand in it, and nowhere else."""
    near = {(i, j) for i in range(8) for j in range(8) if grid[i][j] == HAND}
    for row, col in CORNERS:
        rows, cols = (range(5 * at, 5 * at + 3) for at in (row, col))
        if near == set(itertools.product(rows, cols)):
            return row, col
    return None


def hold(r: Robot, part: Part, corner: tuple[int, int]) -> Picture:
    """What the Pi is shown while a hand's there."""
    r.set("hand_on", part)
    r.set("hand_row", corner[0])
    r.set("hand_col", corner[1])
    r.show_depth = True
    r.run(400)
    return r.pi.depth[part]


def rows_sent(r: Robot, ms: int) -> int:
    """Rows of a depth picture sent in this time, whatever the Pi makes of them."""
    sent = 0
    r.pi_alive = False
    for t in range(0, ms, 20):
        del t
        r.feed(r.pi.command(int(r.left), int(r.right), r.enable, show_depth=True))
        r.step(20)
        data = r.read()
        r.pi.feed(data)
        sent += sum((decode(p) or b"\0")[0] == 3 for p in data.split(b"\0") if p)
    r.pi_alive = True
    return sent


@pytest.mark.parametrize("part", [UP, DOWN])
@pytest.mark.parametrize("how", range(8))
def test_a_hand_shows_in_its_corner_however_the_sensor_is_mounted(
    how: int, part: Part
) -> None:
    r = Robot(**{f"mount_{KNOB[part]}": how, f"cfg_turn_{KNOB[part]}": how})
    other = DOWN if part is UP else UP
    for corner in CORNERS:
        shown = hold(r, part, corner)
        assert corner_of(shown.used) == corner
        assert turned(shown.given, how) == shown.used
        assert corner_of(r.pi.depth[other].used) is None, "and not on the other sensor"


@pytest.mark.parametrize("how", range(8))
def test_it_tells_how_the_sensor_is_really_mounted(how: int) -> None:
    """With config.hpp not yet knowing."""
    r = Robot(mount_down=how)
    seen = {corner: hold(r, DOWN, corner) for corner in CORNERS}
    fits = [
        guess
        for guess in range(8)
        if all(corner_of(turned(p.given, guess)) == c for c, p in seen.items())
    ]
    assert fits == [how]
    for corner, p in seen.items():  # which is why the instructions ask for all four
        one = [g for g in range(8) if corner_of(turned(p.given, g)) == corner]
        assert len(one) == 2 and how in one
    wrong = [c for c, p in seen.items() if corner_of(p.used) != c]
    assert bool(wrong) == (how != 0), "what he uses is wrong until it's set"


def turns(how: int) -> dict[str, float]:
    """Both sensors turned on their boards, and config.hpp knowing it."""
    return {f"{k}_{s}": how for k in ("mount", "cfg_turn") for s in ("up", "down")}


def drive_at_a_post(how: int) -> list[tuple[float, ...]]:
    """He slows for it as it leaves his view, it goes, and he backs up to look."""
    r = Robot(post_on=1, post_x=700, post_y=150, **turns(how)).start()
    seen: list[tuple[float, ...]] = []
    for speed, ms in [(250, 4000), (-100, 6000), (250, 3000)]:
        if speed < 0:
            r.set("post_on", 0)
        r.drive(speed)
        for _ in range(ms // 100):
            r.run(100)
            seen.append((r.status.clearance_mm, r.status.limits, r.x))
    assert r.remembered == 0 and Limit.REMEMBERED in {s[1] for s in seen}
    return seen


@pytest.mark.parametrize("how", range(1, 8))
def test_he_acts_on_the_picture_that_is_shown_as_used(how: int) -> None:
    """Turned on its board and in config.hpp alike, nothing about his driving changes,
    nor about what he remembers and forgets."""
    assert drive_at_a_post(how) == drive_at_a_post(0)


@pytest.mark.parametrize("how", [0, 5])
def test_a_thin_shiny_post_isnt_forgotten_however_its_mounted(how: int) -> None:
    """Close to, its echo can't be trusted, and the zones round it see past it."""
    post = {"post_on": 1, "post_x": 700, "post_y": 60, "post_w": 20, "post_fades": 450}
    r = Robot(**post, **turns(how)).start()
    r.drive(250)
    r.run(4000)
    r.drive(-100)
    r.run(4000)
    r.drive(250)
    r.run(3000)
    assert r.speed < 0.1 and Limit.REMEMBERED in r.status.limits and r.hit == 0


def test_nothing_is_sent_unless_the_pi_asks() -> None:
    r = Robot()
    r.run(1000)
    assert r.pi.depth == {}


def test_nothing_is_sent_unless_hes_parked() -> None:
    r = Robot()
    r.run(400)
    assert rows_sent(r, 200) > 0
    r.enable = True
    r.run(20)
    assert r.state == State.ARMING and rows_sent(r, 200) == 0
    r.run(3000, lambda r: r.state == State.RUN)
    r.drive(200)
    assert rows_sent(r, 1000) == 0 and r.state == State.RUN and r.speed > 190
    r.set("bump_left", 1)
    r.run_to_stop()
    assert rows_sent(r, 500) == 0
    r.set("bump_left", 0)
    r.run(500)
    assert r.clear() and r.state == State.PARKED
    assert rows_sent(r, 200) > 0


def test_asking_changes_nothing_about_how_he_drives() -> None:
    def drive(ask: bool) -> list[tuple[object, ...]]:
        r = Robot(wall_on=1, wall_x=900).start()
        r.show_depth = ask
        r.drive(250)
        seen: list[tuple[object, ...]] = []
        for _ in range(200):
            r.run(20)
            seen.append((r.status, r.x, r.wheels))
        return seen

    assert drive(True) == drive(False)


def test_it_stops_when_the_pi_goes_quiet() -> None:
    r = Robot()
    r.run(400)
    r.show_depth = True
    r.run(400)
    r.pi_alive = False
    r.run(int(cfg("link_timeout")) + 200)
    last = dict(r.pi.depth)
    r.run(1000)
    assert r.pi.depth == last


def test_the_status_keeps_coming_meanwhile() -> None:
    r = Robot()
    r.show_depth = True
    r.run(1000)
    before = r.status.seq
    r.run(1000)
    assert r.status.seq - before == 50


@pytest.mark.parametrize("cut", range(5, 200, 15))
def test_half_a_picture_isnt_finished_later(cut: int) -> None:
    """Cut off by arming, or by not asking: the next one starts afresh."""
    r = Robot()
    r.pi_alive = False
    r.run(400)
    r.feed(r.pi.command(enable=False, show_depth=True))
    r.step(cut)
    r.feed(r.pi.command(enable=False))
    r.step(200)
    r.pi.feed(r.read())
    r.pi.depth.clear()
    r.set("hand_on", UP)
    r.step(300)
    for _ in range(40):
        r.feed(r.pi.command(enable=False, show_depth=True))
        r.step(5)
        r.pi.feed(r.read())
        if UP in r.pi.depth:
            assert corner_of(r.pi.depth[UP].used) == (0, 0)
    assert UP in r.pi.depth


def test_a_picture_is_all_of_one_moment() -> None:
    r = Robot(depth_noise=20)
    r.show_depth = True
    for _ in range(100):
        r.run(20)
        for shown in r.pi.depth.values():
            assert shown.given == shown.used


def test_both_sensors_are_shown_in_turn() -> None:
    r = Robot()
    r.show_depth = True
    r.run(500)
    numbers: dict[Part, list[int]] = {UP: [], DOWN: []}
    for _ in range(100):
        r.run(20)
        for part, seen in numbers.items():
            if not seen or seen[-1] != r.pi.depth[part].number:
                seen.append(r.pi.depth[part].number)
    assert all(len(seen) > 12 for seen in numbers.values()), "6 a second at least"


@pytest.mark.parametrize("dead", [UP, DOWN])
def test_a_dead_sensor_isnt_shown_and_the_other_is(dead: Part) -> None:
    r = Robot()
    r.run(400)
    r.set("dead_depth", dead - UP)
    r.run(1000)  # its last picture was never shown, and is old by now
    r.show_depth = True
    r.run(500)
    assert list(r.pi.depth) == [UP if dead is DOWN else DOWN]


def test_no_echo_and_an_untrusted_one_are_told_apart() -> None:
    r = Robot(hand_mm=Picture.UNSURE)
    used = hold(r, UP, (0, 0)).used
    assert used[0][0] == Picture.UNSURE
    assert used[0][7] == Picture.NO_ECHO, "looking up, at nothing"


def test_a_picture_with_a_lost_row_is_dropped() -> None:
    r = Robot()
    r.pi_alive = False
    r.run(300)
    data = b""
    for _ in range(30):
        r.feed(r.pi.command(enable=False, show_depth=True))
        r.step(20)
        data += r.read()
    packets = [p for p in data.split(b"\0") if p]
    rows = [p for p in packets if (decode(p) or b"\0")[0] == 3]
    whole = rows[: len(rows) // 8 * 8]
    for lost in range(8):
        r.pi.depth.clear()
        r.pi.feed(b"".join(p + b"\0" for i, p in enumerate(whole) if i % 8 != lost))
        assert r.pi.depth == {}
    for part_way in range(1, 8):  # the start of one picture, then the end of the next
        r.pi.feed(
            b"".join(p + b"\0" for p in whole[:part_way] + whole[8 + part_way : 16])
        )
        assert r.pi.depth == {}
    newer = [bytearray(decode(p) or b"") for p in whole]
    for row in newer:
        row[1] += 1  # a version that this doesn't know
    r.pi.feed(b"".join(encode(bytes(row)) for row in newer))
    assert r.pi.depth == {}
    r.pi.feed(b"".join(p + b"\0" for p in whole))
    assert set(r.pi.depth) == {UP, DOWN}


def test_the_links_own_way_of_asking() -> None:
    robot = Robot()

    class Port:
        def read(self, size: int, /) -> bytes:
            return robot.read()

        def write(self, data: bytes, /) -> None:
            robot.feed(data)

    link = Link(Port(), lambda: robot.t / 1000, lambda s: robot.step(round(s * 1000)))
    for _ in range(40):
        link.look()
        robot.step(20)
    assert set(link.depth) == {UP, DOWN}
    assert link.status and link.status.state == State.PARKED
    assert link.status.hazards == Hazard(0)
