"""Remembering obstacles that the depth sensors can no longer see.

Why, and what it costs: safety-controller/forward-depth.md. The whole grid of posts and
paths is test/integration/test_safety_obstacle_memory.py.
"""

import math

import pytest
from safety_sim import Memory, Robot, cfg

from robin.safety_link import Limit, State

CLEAR = 4000
FRONT, HALF, TRACK = 88.0, 236.5, 407.0

# ---------------------------------------------------------------- the robot


def held_by_post(side: float, **knobs: float) -> Robot:
    """Straight at a post, until he's standing still short of it."""
    r = Robot(post_on=1, post_x=1000, post_y=side, **knobs).cruise(1000, ms=8000)
    assert r.state == State.RUN and r.speed < 5 and r.hit == 0
    return r


@pytest.mark.parametrize("side", [90, 120, 160, 200, 230, -90, -160, -230])
def test_stops_short_of_a_post_that_has_left_the_view(side: int) -> None:
    r = held_by_post(side)
    assert 20 < 1000 - 30 - FRONT - r.x < 90


def test_the_pi_is_told_whether_he_can_still_see_what_holds_him() -> None:
    held = held_by_post(200).status.limits
    assert Limit.REMEMBERED in held and Limit.OBSTACLE not in held
    assert Limit.REMEMBERED not in held_by_post(0).status.limits
    assert Limit.OBSTACLE in held_by_post(0).status.limits


@pytest.mark.parametrize("side", [200, -200])
def test_the_bumpers_end_does_not_swing_into_what_he_remembers(side: int) -> None:
    r = held_by_post(side)
    toward = (
        1 if side < 0 else -1
    )  # this way round, the end nearer the post goes forwards
    before = r.heading
    r.drive(-200 * toward, 200 * toward)
    r.run(3000)
    assert r.hit == 0 and abs(r.heading - before) < 0.2 and r.state == State.RUN
    r.drive(-100)
    r.run(3000)
    r.drive(-200 * toward, 200 * toward)
    r.run(1500)
    assert r.hit == 0 and abs(r.heading - before) > 0.5


@pytest.mark.parametrize("bend", [1, -1])
def test_a_curve_does_not_sweep_into_a_post_he_has_seen(bend: int) -> None:
    r = Robot(post_on=1, post_x=650, post_y=bend * 60)
    r.cruise(700 if bend > 0 else 1000, 1000 if bend > 0 else 700, ms=8000)
    assert r.first_seen > 200 and r.hit == 0 and r.state == State.RUN


def test_turning_beside_what_he_can_see_is_not_called_remembered() -> None:
    r = Robot(post_on=1, post_x=980, post_y=-40, post_w=20).cruise(1000, ms=8000)
    r.drive(-200, 200)
    r.run(2000)
    assert 0.3 < r.heading < 0.5 and r.speed < 5
    assert Limit.OBSTACLE in r.status.limits
    assert Limit.REMEMBERED not in r.status.limits


def test_knows_which_side_it_is_on_after_turning() -> None:
    r = Robot(post_on=1, post_x=380, post_y=0).cruise(0, ms=300)
    r.drive(-200, 200)
    assert r.run(3000, lambda r: r.heading > 0.6)  # it's out of view now, on his right
    r.drive(0)
    r.run(500)
    r.drive(1000, 600)
    r.run(5000)
    assert r.hit == 0 and r.state == State.RUN


def test_the_latest_picture_still_stops_him_without_the_memory() -> None:
    r = held_by_post(0, cfg_remember_within=0)
    assert r.remembered == 0


def test_goes_on_by_himself_when_he_sees_that_it_has_gone() -> None:
    r = held_by_post(0, post_h=250)
    at = r.x
    r.set("post_on", 0)
    r.run(3000)
    assert r.x > at + 200


def test_something_tall_needs_a_short_look_from_further_back() -> None:
    """Its upper part has left the top of the view. It might be a table."""
    r = held_by_post(0)
    at = r.x
    r.set("post_on", 0)
    r.run(1000)
    assert r.remembered > 0
    r.drive(-100)
    assert r.run(3000, lambda r: r.remembered == 0) and at - r.x < 60


def test_one_picture_without_it_does_not_mean_that_it_has_gone() -> None:
    r = held_by_post(0, post_h=250)
    r.set("post_on", 0)
    r.run(100)  # one or two from each sensor
    assert r.remembered > 0
    r.run(400)
    assert r.remembered == 0


def test_the_same_picture_is_not_counted_twice() -> None:
    period = 200
    r = held_by_post(0, post_h=90, depth_period=period)  # one sensor looks too high
    r.set("post_on", 0)
    took = r.run(2000, lambda r: r.remembered == 0)
    assert took is not None and took > 2 * period + 20


def test_backs_away_to_see_that_something_at_the_side_has_gone() -> None:
    r = held_by_post(200)
    at = r.x
    r.set("post_on", 0)
    r.run(2000)
    assert r.x < at + 5 and Limit.REMEMBERED in r.status.limits
    r.drive(-100)
    r.run(7000)
    assert r.state == State.RUN and r.remembered == 0
    r.drive(1000)
    r.run(5000)
    assert r.x > at + 200


def test_a_wide_thing_stays_wide_as_it_leaves_the_view() -> None:
    r = Robot(post_on=1, post_x=1000, post_y=280, post_w=220).cruise(1000, ms=8000)
    assert r.hit == 0 and r.state == State.RUN


def test_it_is_kept_through_a_stop() -> None:
    r = held_by_post(200)
    at = r.x
    r.set("button", 1)
    r.run(700)
    r.set("button", 0)
    r.run(500)
    assert r.clear()
    r.cruise(1000)
    assert r.x < at + 5 and r.hit == 0


@pytest.mark.parametrize("height", [100, 700])
@pytest.mark.parametrize("side", [0, 40, 150])
def test_an_echo_he_cannot_trust_is_not_open_space(side: int, height: int) -> None:
    r = Robot(post_on=1, post_x=1000, post_y=side, post_h=height, post_fades=300)
    r.cruise(1000, ms=9000)
    assert r.state == State.RUN and r.hit == 0 and r.speed < 5


@pytest.mark.parametrize("side,height", [(20, 250), (40, 100), (40, 150)])
def test_a_thin_leg_between_two_zones_is_not_forgotten(side: int, height: int) -> None:
    r = Robot(post_on=1, post_x=1000, post_y=side, post_h=height, post_fades=300)
    r.set("post_w", 20)
    r.cruise(1000, ms=9000)
    assert r.first_seen > 200 and r.hit == 0 and r.speed < 5


@pytest.mark.parametrize("speed", [30, 60, 120, 1000])
@pytest.mark.parametrize("low", [330, 370, 400, 430])
def test_a_bar_that_leaves_the_top_of_the_view_is_remembered(
    low: int, speed: int
) -> None:
    r = Robot(post_on=1, post_x=900, post_y=0, post_w=30, post_from=low)
    r.set("post_h", low + 20)
    r.cruise(speed, ms=700 + 1000 * 1000 // min(speed, 250))
    assert r.first_seen > 100
    assert 885 - FRONT - r.x > 20 and r.speed < 5


# ---------------------------------------------------------------- the memory by itself


def test_measures_to_the_bumper_along_the_path() -> None:
    assert Memory((300, 0)).room(200) == pytest.approx(300 - FRONT, abs=11)
    assert Memory().room(200) == CLEAR


def test_what_passes_beside_the_bumper_is_no_obstacle() -> None:
    assert Memory((300, HALF + 4)).room(200) < CLEAR  # nearer than 8 mm counts
    assert Memory((300, HALF + 15)).room(200) == CLEAR
    assert Memory((300, -HALF - 15)).room(200) == CLEAR


def test_a_curve_is_followed() -> None:
    ahead_left = Memory((180, 260))
    assert ahead_left.room(200) == CLEAR
    assert ahead_left.room(150, 50) < 240
    assert ahead_left.room(150, -50) == CLEAR


def test_turning_on_the_spot_sweeps_one_way_only() -> None:
    by_the_left_end = Memory((110, 215))
    assert by_the_left_end.room(0, -100) < 60
    assert by_the_left_end.room(0, 100) == CLEAR


def test_backing_straight_away_is_always_allowed() -> None:
    m = Memory((100, 230))
    m.carry(40, 40)  # so now it's behind the bumper's end, which it can't really be
    assert m.room(-100, 5) < 60
    assert m.room(-100) == CLEAR


def test_touching_he_may_leave_but_not_push() -> None:
    m = Memory((95, 0))
    m.carry(12, 12)
    assert m.room(100) == 0 and m.room(-100, 10) == CLEAR


def test_moves_as_the_wheels_turn() -> None:
    m = Memory((400, 0))
    assert m.room(200) == CLEAR  # further than he needs to stop
    m.carry(100, 100)
    assert m.room(200) == pytest.approx(300 - FRONT, abs=11)
    degree = math.pi / 180 * TRACK / 2
    for _ in range(85):
        m.carry(-degree, degree)
    assert m.room(200) == CLEAR and len(m) == 1  # on his right, not quite level
    for _ in range(10):
        m.carry(-degree, degree)
    assert len(m) == 0  # behind the axle. At exactly 90, rounding would decide


def test_a_turn_there_and_back_puts_it_where_it_was() -> None:
    m = Memory((300, 0))
    for step in (4, -4):
        for _ in range(60):
            m.carry(-step, step)
        assert len(m) == 1
        assert (m.room(200) == CLEAR) == (step > 0)
    assert m.room(200) == pytest.approx(300 - FRONT, abs=11)


def test_forgotten_once_it_is_behind_the_axle() -> None:
    m = Memory((300, 240))
    m.carry(290, 290)
    assert len(m) == 1
    m.carry(20, 20)
    assert len(m) == 0


def test_forgotten_after_a_long_way_without_a_sight_of_it() -> None:
    m, gone = Memory((400, 0)), 0
    while len(m):
        m.carry(-20 if gone % 40 else 20, -20 if gone % 40 else 20)
        gone += 20
        assert gone < 5000
    assert gone == pytest.approx(cfg("forget_after"), abs=21)


def test_a_new_sight_of_it_starts_that_again() -> None:
    m = Memory((400, 0))
    for _ in range(3):
        for _ in range(25):
            m.carry(20, 20)
            m.carry(-20, -20)
        assert len(m) == 1
        m.add(400, 0)


def test_remembers_only_what_is_near_and_ahead() -> None:
    far = FRONT + cfg("remember_within")
    assert len(Memory((far + 5, 0))) == 0 and len(Memory((far - 5, 0))) == 1
    assert len(Memory((FRONT - 5, 0))) == 0


def test_two_sights_of_one_thing_are_one_point_the_nearer() -> None:
    m = Memory((300, 0), (285, 5), (305, 0))
    assert len(m) == 1 and m.room(200) == pytest.approx(285 - FRONT, abs=11)


def full(x: float) -> Memory:
    """One in his path, and 31 that he'd pass."""
    m = Memory(*((x, 260 + 30 * i) for i in range(31)), (x, 0))
    assert len(m) == 32 and m.room(200) == pytest.approx(x - FRONT, abs=11)
    return m


def test_when_it_is_full_a_nearer_thing_takes_the_furthests_place() -> None:
    m = full(300)
    m.add(200, 0)
    assert len(m) == 32 and m.room(200) == pytest.approx(200 - FRONT, abs=11)


def test_when_it_is_full_a_further_thing_is_ignored() -> None:
    m = full(300)
    m.add(500, 0)
    assert len(m) == 32 and m.room(200) == pytest.approx(300 - FRONT, abs=11)


def test_of_two_as_near_he_reports_the_one_he_can_see() -> None:
    for x in (200, 92):  # some way off, and all but touching
        for visible in (-60, 60):  # whichever of them he notes first
            m = Memory((x, -60), (x, 60))
            m.see_nothing(sure=False)
            assert m.room_and_view(200)[1] is False
            m.add(x, visible)
            assert m.room_and_view(200)[1] is True


@pytest.mark.parametrize("ends", [(240, 258), (258, 240)])
def test_two_sights_do_not_make_a_thing_narrower(ends: tuple[int, int]) -> None:
    m = Memory((200, ends[0]), (195, ends[1]))
    assert m.room(200) < CLEAR  # the inner end, going straight on
    m = Memory((200, -ends[0]), (195, -ends[1]))
    assert m.room(200) < CLEAR


# What a new picture does to a point 250 mm ahead of the axle and 200 mm up.


def seen_at_250(z: float = 200) -> Memory:
    m = Memory()
    m.add(250, 30, z)
    return m


def still_there(m: Memory) -> bool:
    return m.room(200) == pytest.approx(250 - FRONT, abs=11)


@pytest.mark.parametrize("wall", [450, None])
def test_seen_past_three_times_it_is_gone(wall: float | None) -> None:
    m = seen_at_250()
    for look in range(3):
        assert look == 0 or still_there(m)
        if wall is None:
            m.see_nothing()
        else:
            m.see_wall(wall)
    assert not still_there(m)


def test_a_wall_close_behind_does_not_show_that_it_has_gone() -> None:
    m = seen_at_250()
    for _ in range(9):
        m.see_wall(320)
        assert still_there(m)


def test_nor_does_the_floor_close_behind() -> None:
    m, away = seen_at_250(), 278  # mm, along the way that the sensor points
    for _ in range(9):
        m.see_no_obstacle(away + 60)
    assert still_there(m)
    for _ in range(3):
        m.see_no_obstacle(away + 110)
    assert not still_there(m)


def test_something_as_near_in_the_next_zone_may_be_the_same_thing() -> None:
    without, m = Memory(), seen_at_250()  # which is in column 2
    for _ in range(9):
        without.see_wall(250, column=3)
        m.see_wall(250, column=3)
    assert len(m) == len(without) + 1
    for _ in range(3):
        m.see_wall(250, column=5)
    assert m.room(200) == without.room(200)


def test_an_echo_that_cannot_be_trusted_shows_nothing() -> None:
    m = seen_at_250()
    for _ in range(9):
        m.see_nothing(sure=False)
    assert still_there(m)


def test_each_sensor_needs_three_pictures_of_its_own() -> None:
    m = seen_at_250(z=140)  # where their views overlap
    m.see_nothing(0)
    m.see_nothing(0)
    m.see_nothing(1)
    m.see_nothing(1)
    assert still_there(m)
    m.see_nothing(1)
    assert not still_there(m)


@pytest.mark.parametrize(
    "x,y,z,sensor",
    [(250, 30, 373, 0), (250, 140, 200, 0), (250, -140, 200, 0), (100, 0, 35, 1)],
    ids=["top", "left", "right", "bottom"],
)
def test_at_the_edges_of_the_view_nothing_is_shown_to_have_gone(
    x: float, y: float, z: float, sensor: int
) -> None:
    m = Memory()
    m.add(x, y, z)
    for _ in range(9):
        m.see_nothing(sensor)
    assert m.room(200) == pytest.approx(x - FRONT, abs=11)
