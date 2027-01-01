"""What his mind may ask of his wheels, and all that ends a trip."""

import math
from collections.abc import Mapping
from dataclasses import replace
from typing import cast

import pytest
from interface_legs import NEAR, PLACES, Rolls, Straight, Walk, aimed

from robin.between import Ahead, Going, Search, Trying, Why
from robin.body.shape import BUMPER, OUTLINE
from robin.body.wire import LOW, Allow, Clear, Drive, Eyes, InFront
from robin.interface.legs import (
    CLOSE,
    CREEPS,
    GLANCE,
    KEEPS,
    KEEPS_STILLS,
    LATE,
    LOST,
    OLD,
    ONCE_MORE,
    SEARCH,
    SILENT,
    STARTS,
    TIGHT,
    TRIES,
    WONT_GO,
)
from robin.interface.maps import Mark, Stands
from robin.interface.room import HARDLY, WEDGED, WRIGGLES
from robin.interface.spot import SHORT
from robin.interface.worst import BACK, LATELY
from robin.safety_link import Column, Place as Spot


def drives(w: Walk) -> list[Drive]:
    return [m for _, m in w.body.said if isinstance(m, Drive)]


def last(w: Walk, what: str) -> list[float]:
    """What the finder was told of it, most lately."""
    return cast(list[float], [t[what] for t in w.finder.told if what in t][-1])


def test_he_goes_where_hes_sent() -> None:
    w = Walk()
    assert list(w.legs.places()) == sorted(PLACES)
    assert w.legs.cant() is None
    assert w.legs.go("the window") is None
    assert w.ended() is None
    assert w.off("the window") < 0.2
    # First that he's really on the way, and then that he's there.
    place = "the window"
    assert w.went == [Going(place, False, None), Going(place, True, None)]
    assert w.stands_still()


def test_then_he_goes_somewhere_else_with_the_same_finder() -> None:
    w = Walk()
    for place in "the window", "the plant":
        assert w.legs.go(place) is None
        assert w.ended() is None and w.off(place) < 0.2
    assert len(w.finders) == 1


def test_he_never_moves_without_having_been_sent() -> None:
    w = Walk()
    assert w.stands_still(30)
    assert not drives(w) and not w.finders


def test_he_opens_an_eye_first() -> None:
    w = Walk()
    w.legs.go("the window")
    w.run(0.2)
    assert any(isinstance(m, Eyes) for _, m in w.body.said)
    w.ended()


def test_there_is_no_such_place_and_its_name_is_in_no_error() -> None:
    w = Walk()
    with pytest.raises(KeyError) as e:
        w.legs.go("the secret room")
    assert "secret" not in str(e.value)


def test_what_he_sees_says_where_he_is_though_the_finder_is_a_little_out() -> None:
    """ROS 2 often is, by 4 to 7 cm. He'd mark one chair in many places."""
    w = Walk()
    w.set_off()
    w.finder.off = 0.07
    w.run(1)
    w.legs.stop()
    assert w.floor and (s := w.floor.stands)
    assert math.hypot(s.x - w.body.x, s.y - w.body.y) < 0.03


def test_the_finder_is_told_exactly_where_he_is() -> None:
    """It plans by that, and not by its own place for him. Else its walls are smeared,
    and a gap that he fits through closes."""
    w = Walk()
    w.set_off()
    w.finder.off = 0.07
    w.run(1)
    _, x, y, turned = last(w, "fix")
    _, own_x, own_y, *_ = last(w, "odom")
    c, s = math.cos(turned), math.sin(turned)
    on_map = x + own_x * c - own_y * s, y + own_x * s + own_y * c
    assert math.dist(on_map, (w.body.x, w.body.y)) < 0.03


# ---- why he can't go ----


def test_no_map() -> None:
    w = Walk()
    assert w.floor
    w.floor = replace(w.floor, places={})
    assert w.legs.cant() is w.legs.go("the window") is Why.NO_MAP
    w.floor = None
    assert w.legs.cant() is w.legs.go("the window") is Why.NO_MAP
    assert not w.legs.places()


def test_a_map_that_cant_be_read_is_none() -> None:
    w = Walk()
    w.unreadable = True
    assert w.legs.cant() is Why.NO_MAP and w.crashes


def test_nobody_knows_where_he_is() -> None:
    w = Walk(stands=None)
    assert w.legs.cant() is w.legs.go("the window") is Why.LOST


@pytest.mark.parametrize(
    ("waits", "why"),
    [
        ("no adult has allowed it", Why.NOT_ALLOWED),
        (LOW, Why.BATTERY),
        ("the safety controller doesn't answer", Why.BROKEN),
        ("an update is going in", Why.BROKEN),
    ],
)
def test_his_body_wont_have_it(waits: str, why: Why) -> None:
    w = Walk()
    w.body.waits = waits
    w.run(0.1)
    assert w.legs.cant() is w.legs.go("the window") is why
    w.body.waits = None
    w.run(0.1)
    w.set_off()
    w.body.waits = waits
    assert w.ended(1) is why
    w.body.waits = None
    assert w.stands_still()


def test_no_body() -> None:
    w = Walk()
    w.legs.here(None)
    assert w.legs.cant() is w.legs.go("the window") is Why.CUT_OFF


# ---- what stops him ----


@pytest.mark.parametrize("why", [Why.TOLD, Why.CALLED, Why.PAGE])
def test_somebody_stops_him(why: Why) -> None:
    w = Walk()
    w.set_off()
    if why is Why.TOLD:
        w.legs.stop()
    else:
        w.legs.stopped(why)
    at, last = w.body.said[-1]
    assert (
        at == w.body.t
        and last == Drive(w.body.wheels().at, 0, 0)
        or (isinstance(last, Drive) and not last.speed and not last.turn)
    )
    assert w.went[-1] == Going("the window", False, why)
    assert w.stands_still(10)
    assert w.finder.told[-1] != {"goal": [*PLACES["the window"]]}
    w.set_off()  # and only another go begins again
    assert w.ended() is None


@pytest.mark.parametrize(
    ("because", "why"),
    [("stop button", Why.BUTTON), ("drop fl outer", Why.STOPPED)],
)
def test_his_body_stops_him(because: str, why: Why) -> None:
    w = Walk()
    w.set_off()
    w.body.stop, w.body.because = 7, (because,)
    assert w.ended(1) is why
    assert w.legs.cant() is why and w.legs.stop_number == 7
    assert not w.legs.clear(6) and not w.legs.clear(0)
    assert w.legs.clear(7)
    assert w.stands_still(5)  # that a stop is over never moves him
    assert w.legs.cant() is None


def test_a_stop_while_he_stands_is_told_too() -> None:
    w = Walk()
    w.legs.stopped(Why.PAGE)
    assert w.went == [Going("", False, Why.PAGE)]
    w.legs.stopped(Why.CALLED)  # the mind hears that as Woken
    assert len(w.went) == 1


def test_an_adult_says_that_he_may_not() -> None:
    w = Walk()
    w.set_off()
    assert w.legs.allow(False)
    assert w.went[-1].why is Why.PAGE
    w.run(0.1)
    assert w.legs.cant() is Why.NOT_ALLOWED
    assert w.legs.allow(True)
    assert w.stands_still()
    w.legs.here(None)
    assert not w.legs.allow(True) and not w.legs.clear(1)


def test_nothing_but_the_two_gives_allow_or_clear() -> None:
    w = Walk()
    w.set_off()
    w.body.stop, w.body.because = 7, ("bump left",)
    w.run(5)
    w.legs.go("the window")
    w.run(5)
    assert not any(isinstance(m, Allow | Clear) for _, m in w.body.said)


def test_he_goes_quiet() -> None:
    """The Wi-Fi stands still. No part of him is broken."""
    w = Walk()
    w.set_off()
    w.body.quiet = True
    assert w.ended(2) is Why.CUT_OFF
    w.body.quiet = False
    assert w.stands_still()


def test_his_eyes_never_light_up() -> None:
    w = Walk()
    w.body.eyes_work = False
    assert w.legs.go("the window") is None
    assert w.ended(15) is Why.BROKEN


def test_another_body_ends_it() -> None:
    w = Walk()
    w.set_off()
    w.legs.here(None)
    assert w.went[-1].why is Why.CUT_OFF
    assert w.finder.closed


# ---- the finder ----


def test_the_finder_dies() -> None:
    w = Walk()
    w.set_off()
    w.finder.alive = False
    assert w.ended(0.1) is Why.BROKEN
    assert w.stands_still()
    w.set_off()  # with another
    assert w.ended() is None and len(w.finders) == 2


def test_the_finder_cant_be_started() -> None:
    w = Walk()

    def broken(_: object) -> Straight:
        raise FileNotFoundError("ros2")

    w.make = broken
    assert w.legs.go("the window") is Why.BROKEN
    assert w.crashes and not w.legs.going


def test_after_a_long_rest_the_new_finder_is_told_where_he_is() -> None:
    """He knows it himself all the while, and that isn't enough."""
    w = Walk()
    w.legs.go("the window")
    assert w.run(STARTS, lambda: any(g.there for g in w.went))
    w.run(KEEPS + 5)
    assert w.finders[0].closed
    w.legs.go("the plant")
    assert w.run(STARTS, lambda: sum(g.there for g in w.went) == 2)
    assert len(w.finders) == 2


class Hangs(Straight):
    """One of its programs hangs as it starts, and the others wait for it."""

    READY = math.inf


def test_a_finder_that_hangs_as_it_starts_is_started_afresh() -> None:
    w = Walk()
    w.make = lambda _: (Straight if w.finders else Hangs)(w.body)
    w.legs.go("the window")
    assert w.run(STARTS, lambda: any(g.there for g in w.went))
    assert len(w.finders) == 2 and w.finders[0].closed


def test_if_it_never_starts_he_doesnt_say_that_hes_lost() -> None:
    w = Walk()
    w.make = lambda _: Hangs(w.body)
    w.legs.go("the window")
    w.run(STARTS + 1)
    assert [g.why for g in w.went if g.why] == [Why.BROKEN]
    assert len(w.finders) == 2 and w.finders[1].closed
    w.make = lambda _: Straight(w.body)
    w.legs.go("the window")  # and the next trip has a new one
    assert w.run(STARTS, lambda: any(g.there for g in w.went))


def test_a_finder_that_goes_deaf_on_the_way_is_started_afresh() -> None:
    w = Walk()
    w.set_off()
    w.run(1)
    w.finder.news.append({"deaf": "behavior_server"})
    assert w.run(STARTS, lambda: any(g.there for g in w.went))
    assert len(w.finders) == 2 and w.finders[0].closed
    assert len(w.went) == 2  # he only said once that he was on his way


def test_even_late_on_a_long_trip() -> None:
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.1  # something keeps him
    w.run(STARTS + 10)
    w.finder.news.append({"deaf": "amcl"})
    assert w.run(STARTS, lambda: any(g.there for g in w.went))


def test_a_second_deaf_one_ends_the_trip() -> None:
    w = Walk()
    w.set_off()
    for _ in range(2):
        w.finder.news.append({"deaf": "amcl"})
        w.run(0.5)
    assert w.ended() is Why.BROKEN and w.finder.closed


def test_one_that_goes_deaf_while_he_rests_isnt_kept() -> None:
    w = Walk()
    w.legs.go("the window")
    assert w.run(STARTS, lambda: any(g.there for g in w.went))
    w.finder.news.append({"deaf": "amcl"})
    w.run(1)
    assert w.finder.closed


def test_the_finder_goes_quiet() -> None:
    w = Walk()
    w.set_off()
    w.finder.mute = True
    w.run(0.4)
    assert w.stands_still(5)


def test_the_finder_forgets_a_trip_thats_over() -> None:
    w = Walk()
    w.set_off()
    w.legs.stop()
    assert w.finder.told[-1] == {"cancel": True}


def test_it_gives_up() -> None:
    w = Walk()
    w.make = lambda _: _with(Straight(w.body), gives_up=True)
    w.legs.go("the window")
    assert w.ended() is Why.IN_THE_WAY


def drops(w: Walk, n: int, says: str = "there") -> None:
    def one(_: object) -> Straight:
        s = Straight(w.body)
        s.drops, s.says = n, says
        return s

    w.make = one


@pytest.mark.parametrize("says", ["there", "gave up", "refused"])
def test_a_goal_that_it_drops_for_no_good_reason_is_given_again(says: str) -> None:
    """Over poor Wi-Fi ROS 2 said that he was there, and he hadn't left. He told them
    that something was in the way, in an empty hall."""
    w = Walk()
    drops(w, 3, says)
    w.legs.go("the window")
    assert w.ended() is None
    goals = [t for t in w.finder.told if "goal" in t]
    assert len(goals) == 4


def test_it_isnt_asked_again_at_once() -> None:
    w = Walk()
    drops(w, 1000)
    w.legs.go("the window")
    assert w.run(20, lambda: any("goal" in t for t in w.finder.told))
    w.run(5 * ONCE_MORE)
    assert 4 <= len(told(w, "goal")) <= 6


@pytest.mark.parametrize("late", [False, True])
def test_if_it_never_stops_he_says_why_and_not_that_somethings_there(
    late: bool,
) -> None:
    w = Walk()
    drops(w, 1000)
    w.legs.go("the window")
    assert w.run(20, lambda: any("goal" in t for t in w.finder.told))
    if late:
        w.body.quiet = True
        w.run(0.1)
        old = w.body.wheels()
        w.body.quiet = False
        w.run(2 * LATE)
        w.legs.hear(old)
    assert w.run(WONT_GO + 5, lambda: not w.legs.going)
    assert w.went[-1].why is (Why.CUT_OFF if late else Why.BROKEN)
    # Only if it was the finder's own doing does the next trip have a new one.
    assert w.finder.closed is not late


@pytest.mark.parametrize(
    "why", [Why.TOLD, Why.CALLED, Why.PAGE, Why.STOPPED, Why.BATTERY, Why.CUT_OFF]
)
def test_whoever_stops_him_meanwhile_has_stopped_him(why: Why) -> None:
    """It may not be given the goal again after that."""
    w = Walk()
    drops(w, 2)
    w.legs.go("the window")
    assert w.run(20, lambda: any("goal" in t for t in w.finder.told))
    w.run(0.3)  # so it has been dropped, and waits to be given again
    match why:
        case Why.PAGE:
            w.legs.allow(False)
        case Why.STOPPED:
            w.body.stop, w.body.because = 7, ("bumper",)
        case Why.BATTERY:
            w.body.waits = LOW
        case Why.CUT_OFF:
            w.legs.here(None)
        case _:
            w.legs.stopped(why)
    w.run(0.2)
    assert not w.legs.going and w.went[-1].why is why
    w.body.stop, w.body.waits, w.body.allowed = 0, None, True
    w.run(5 * ONCE_MORE)
    assert len(told(w, "goal")) == 1 and not w.body.moving


def test_even_late_on_a_long_trip_it_gets_the_goal_again() -> None:
    """He had gone as near to a table as he may, and was to go on, along it."""
    w = Walk()
    w.set_off()
    assert w.run(20, lambda: w.off("the window") < 0.5)
    b = w.body
    c, s = math.cos(b.heading), math.sin(b.heading)
    b.legs = [(b.x + 0.8 * c - y * s, b.y + 0.8 * s + y * c) for y in (-0.4, 0.4)]
    w.finder.asks = 0.0, 0.0
    w.run(STARTS + 10)
    w.finder.drops = 2
    w.finder.news.append({"done": "there"})
    w.run(3 * ONCE_MORE)
    assert len(told(w, "goal")) == 4 and w.legs.going


def test_an_hour_ago_isnt_why() -> None:
    """Only what it has dropped lately counts, on a trip that went on well since."""
    w = Walk()
    drops(w, 1)
    w.set_off()
    w.finder.asks = 0.0, 0.1  # something keeps him
    w.run(3 * WONT_GO)
    w.finder.news.append({"done": "there"})
    w.run(0.2)
    assert w.legs.going


def test_it_says_that_hes_there_and_he_isnt() -> None:
    w = Walk()
    w.make = lambda _: _with(Straight(w.body), lies=True)
    w.legs.go("the window")
    assert w.ended() is Why.BROKEN


def test_it_asks_for_nonsense() -> None:
    w = Walk()
    w.set_off()
    for wild in (math.nan, 0.0), (9.0, 50.0), (-9.0, -50.0):
        w.finder.news.append({"go": [*wild]})
        w.run(0.05)
    assert all(abs(d.speed) <= 250 and abs(d.turn) <= 0.9 for d in drives(w))


def test_it_doesnt_run_for_ever() -> None:
    w = Walk()
    w.set_off()
    w.ended()
    w.run(590)
    assert not w.finder.closed
    w.run(20)
    assert w.finder.closed


# ---- where he is ----


def test_he_was_told_wrongly_where_he_is() -> None:
    w = Walk(stands=Stands(1.5, 1.0, 2.0))
    w.legs.go("the window")
    assert w.ended(SEARCH + 5) is Why.LOST
    assert math.hypot(w.body.x, w.body.y) < 0.01  # he only looked round
    assert w.went == [Going("the window", False, Why.LOST)]
    # Then an adult shows him.
    assert w.floor
    w.floor = replace(w.floor, stands=Stands(0, 0, 0.4))
    w.legs.go("the window")
    assert w.ended() is None


def test_a_finder_thats_sure_and_wrong_doesnt_move_him() -> None:
    w = Walk()

    def wrong(_: object) -> Straight:
        s = Straight(w.body)
        s.off = 0.8
        return s

    w.make = wrong
    w.legs.go("the window")
    assert w.ended(SEARCH + 5) is Why.LOST
    assert math.hypot(w.body.x, w.body.y) < 0.01
    assert not any("goal" in told for told in w.finder.told)


def test_he_loses_his_way_in_the_middle() -> None:
    w = Walk()
    w.set_off()
    w.finder.off = 0.6
    w.run(3)
    x, y = w.body.x, w.body.y
    assert w.ended(LOST + 2) is Why.LOST
    assert math.hypot(w.body.x - x, w.body.y - y) < 0.01


def test_somebody_close_by_hides_a_little() -> None:
    w = Walk()
    w.set_off()
    w.body.hidden = 0.3
    w.run(1)
    assert w.legs.going
    w.body.hidden = 0
    assert w.ended() is None


def test_a_bed_beside_him_that_isnt_on_the_map_doesnt_make_him_lost() -> None:
    w = Walk()
    w.set_off()
    w.body.hidden = 0.4
    assert w.ended() is None


def test_he_doesnt_forget_where_he_is_when_nothing_fits() -> None:
    """His wheels still say how he has moved. From where the trip began, he'd never
    find himself again."""
    w = Walk()
    assert w.floor and (began := w.floor.stands)
    w.set_off()
    w.run(4)
    w.body.hidden = 0.9
    assert w.ended(LOST + 2) is Why.LOST
    assert w.floor and (s := w.floor.stands)
    assert math.hypot(s.x - w.body.x, s.y - w.body.y) < 0.1
    assert math.hypot(s.x - began.x, s.y - began.y) > 0.6
    w.body.hidden = 0
    w.legs.go("the window")
    assert w.ended() is None


def test_where_he_is_is_kept_for_the_next_time() -> None:
    w = Walk()
    w.set_off()
    w.ended()
    assert w.floor and w.floor.stands
    s = w.floor.stands
    assert math.hypot(s.x - w.body.x, s.y - w.body.y) < 0.1


# ---- where he may not go ----


def test_a_marked_place_is_never_entered() -> None:
    w = Walk()
    assert w.floor
    stairs = Mark(((1.0, -0.6), (1.4, -0.6), (1.4, 0.85), (1.0, 0.85)))
    w.floor = replace(w.floor, marks=(stairs,))
    w.legs.go("the window")
    nearest = math.inf

    def there() -> bool:
        nonlocal nearest
        nearest = min(nearest, stairs.near(w.body.x, w.body.y))
        return not w.legs.going

    assert w.run(60, there)
    assert w.went[-1].why is Why.IN_THE_WAY
    assert w.stands_still()
    assert nearest > 0.2365  # half of his bumper


def test_new_marks_count_from_the_next_trip() -> None:
    w = Walk()
    w.set_off("the plant")
    w.ended()
    assert w.floor
    w.floor = replace(w.floor, marks=(Mark(((1.0, -0.6), (1.4, -0.6), (1.2, 0.8))),))
    w.legs.go("the window")
    assert len(w.finders) == 2 and w.finders[0].closed


def test_nothing_of_the_home_is_in_a_repr() -> None:
    w = Walk()
    w.set_off()
    w.ended()
    shown = repr((w.floor, Mark(((1.25, 2.5), (3.5, 4.5), (5, 6))), w.legs))
    assert not any(x in shown for x in ("window", "plant", "1.25", "1.9", "a-floor"))


def _with(s: Straight, **what: bool) -> Straight:
    for k, v in what.items():
        setattr(s, k, v)
    return s


# ---- what his lidar can't judge (worst.py) ----


def told(w: Walk, what: str) -> list[object]:
    return [t[what] for t in w.finder.told if what in t]


def beside(w: Walk) -> InFront:
    """Something right ahead that only a depth sensor sees."""
    column = Column(Spot(300, 0, 400), None)
    return InFront(w.body.t, True, (column,) * 8)


def test_the_finder_hears_what_the_lidar_saw_and_what_to_make_of_it() -> None:
    w = Walk()
    w.set_off()
    assert told(w, "cut") == told(w, "scan")
    for _ in range(20):
        w.legs.hear(beside(w))
        w.run(0.1)
    scan, cut = told(w, "scan")[-1], told(w, "cut")[-1]
    assert scan != cut


def test_until_he_knows_where_he_is_he_judges_nothing() -> None:
    w = Walk(Stands(1.5, 1.0, 2.0))
    w.body.legs = [(1.45, 0.75), (1.45, -0.15)]
    w.legs.go("the window")
    for _ in range(30):
        w.legs.hear(beside(w))
        w.run(0.1)
    assert told(w, "cut") and told(w, "cut") == told(w, "scan")


@pytest.mark.parametrize("tries", [TRIES - 1, TRIES])
def test_if_theres_no_other_way_he_goes_and_looks(tries: int) -> None:
    w = Walk()
    w.body.legs = [(1.45, 0.75), (1.45, -0.15)]
    w.set_off()

    def doubted() -> bool:
        w.run(0.25)
        return told(w, "cut")[-1] != told(w, "scan")[-1]

    assert doubted()
    w.finder.news.append({"tries": tries})
    assert doubted() is (tries < TRIES)
    w.legs.stop()
    w.legs.go("the window")  # and on the next trip he's as careful as before
    w.run(1)
    assert doubted()


def test_only_much_later_may_the_way_lead_right_along_a_table() -> None:
    w = Walk()
    w.set_off()
    b = w.body
    c, s = math.cos(b.heading), math.sin(b.heading)
    b.legs = [(b.x + 0.8 * c - y * s, b.y + 0.8 * s + y * c) for y in (-0.4, 0.4)]
    ahead = list[float]()
    for tries in TIGHT - 1, TIGHT:
        w.run(0.4)
        w.finder.news.append({"tries": tries})
        w.run(0.2)
        far = cast(list[list[float]], told(w, "cut")[-1])[1]
        ahead.append(far[len(far) // 2])
    assert ahead[1] - ahead[0] > 0.05  # though he has come nearer meanwhile


@pytest.mark.parametrize("learns", [False, True])
def test_if_he_was_still_finding_out_the_finder_is_asked_once_more(
    learns: bool,
) -> None:
    w = Walk()
    w.set_off()
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    x, y = w.body.x + 0.6 * c, w.body.y + 0.6 * s
    w.body.legs = [(x - a * s, y + a * c) for a in (-0.3, 0.3)]
    w.finder.asks = 0.0, 0.0
    w.run(1)
    w.finder.news.append({"tries": TRIES})
    for i in range(30 * learns):
        w.legs.hear(open_floor(w, i % 2 == 0))
        w.run(0.03)
    w.finder.asks, w.finder.gives_up = None, True
    assert w.ended(5) is Why.IN_THE_WAY
    assert len(told(w, "goal")) == 1 + learns


@pytest.mark.parametrize("table", [False, True])
def test_the_top_of_a_table_beside_the_place_doesnt_keep_him_from_it(
    table: bool,
) -> None:
    """The finder led him as near as it may, and said that he's there. He was 35 cm
    off, and took that for no way."""
    w = Walk()
    w.set_off()
    assert w.run(20, lambda: w.off("the window") < 0.5)
    b = w.body
    if table:
        c, s = math.cos(b.heading), math.sin(b.heading)
        b.legs = [(b.x + 0.8 * c - y * s, b.y + 0.8 * s + y * c) for y in (-0.4, 0.4)]
    w.run(0.4)
    w.finder.news.append({"done": "there"})
    w.run(0.2)
    assert len(told(w, "goal")) == 1 + table
    assert w.legs.going is table
    if table:
        w.finder.news.append({"done": "there"})  # and that was as near as he gets
        w.ended(1)
    assert w.went[-1].why is Why.IN_THE_WAY


def searches(w: Walk) -> list[Search | None]:
    """What was told of the search, after he had set off."""
    return [g.search for g in w.went[1:]]


def none(w: Walk, *more: Mapping[str, object]) -> None:
    """The finder has looked twice, and there was no way."""
    w.finder.asks = 0.0, 0.0
    w.finder.news += [{"no way": True}, {"no way": True}, *more]
    w.run(0.3)


def test_with_no_way_he_says_what_he_tries_and_when_there_is_one_again() -> None:
    w = Walk()
    w.set_off()
    none(w, {"doing": "wait"})
    [waits] = searches(w)
    assert waits and waits.trying is Trying.WAITS and waits.ahead is None
    w.run(3)
    w.finder.news.append({"doing": "move"})
    w.run(0.3)
    moves = searches(w)[-1]
    assert moves and moves.trying is Trying.MOVES
    assert moves.seconds == pytest.approx(3.3, abs=0.3)
    for _ in range(3):
        w.finder.news.append({"way": [[w.body.x, w.body.y], [1.9, 0.3]]})
        w.run(1)
    assert len(w.went) == 4
    assert w.went[-1] == Going("the window", False, None)


def test_the_last_of_a_trip_says_nothing_of_a_search() -> None:
    w = Walk()
    w.set_off()
    none(w)
    w.legs.stop()
    assert w.went[-1] == Going("the window", False, Why.TOLD)
    w.legs.go("the window")  # and the next one has nothing of it either
    w.run(3)
    assert w.went[-1] == Going("the window", False, None)


def test_a_way_between_two_legs_that_nobody_has_looked_under_is_a_search() -> None:
    w = Walk()
    w.body.legs = [(1.45, 0.75), (1.45, -0.15)]
    w.set_off()
    w.finder.asks = 0.0, 0.0
    beside = [[w.body.x, w.body.y], [1.0, 0.3]]
    w.finder.news.append({"way": beside})
    w.run(0.3)
    assert searches(w) == []
    w.finder.news.append({"way": [*beside, [1.45, 0.3], [1.9, 0.3]]})
    w.run(0.3)
    [looks] = searches(w)
    assert looks and looks.trying is Trying.LOOKS


@pytest.mark.parametrize("ahead", Ahead)
def test_whats_ahead_is_low_if_his_lidar_doesnt_see_it(ahead: Ahead) -> None:
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    if ahead is Ahead.SOMETHING:
        far = BUMPER / 1000 + 0.25
        c, s = math.cos(w.body.heading), math.sin(w.body.heading)
        w.body.legs = [(w.body.x + far * c, w.body.y + far * s)]
    else:
        for _ in range(5):
            w.legs.hear(beside(w))
            w.run(0.1)
    w.run(0.3)
    none(w)
    [found] = searches(w)
    assert found and found.ahead is ahead


def test_a_wall_across_the_room_isnt_just_ahead_of_him() -> None:
    w = Walk()
    w.set_off()
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    w.body.legs = [(w.body.x + 0.9 * c, w.body.y + 0.9 * s)]
    w.run(0.3)
    none(w)
    [found] = searches(w)
    assert found and found.ahead is None


def test_nothing_is_ahead_of_him_if_he_sees_nothing_or_it_was_long_ago() -> None:
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    for _ in range(5):
        w.legs.hear(beside(w))
        w.run(0.1)
    w.run(LATELY + 1)
    none(w)
    [found] = searches(w)
    assert found and found.ahead is None


def test_as_near_as_he_can_get_is_there_if_its_near_enough() -> None:
    """Something stands on the very place, so the finder has no way to it."""
    w = Walk()
    w.set_off()
    x, y = PLACES["the window"]
    assert w.run(60, lambda: math.dist((w.body.x, w.body.y), (x, y)) < CLOSE - 0.05)
    w.finder.gives_up = True
    assert w.ended(2) is None


def test_where_his_body_wont_go_is_shut() -> None:
    w = Walk()
    w.set_off()
    before = len(told(w, "cut"))
    w.body.held = 250
    w.run(1.5)
    cut, scan = told(w, "cut")[before:], told(w, "scan")[before:]
    assert cut[0] == scan[0] and cut[-1] != scan[-1]


def test_when_it_stops_fitting_the_finder_is_told_where_he_really_is() -> None:
    w = Walk()
    w.set_off()
    w.finder.told.clear()
    w.finder.off = 0.3
    assert w.run(4, lambda: bool(told(w, "here")))
    [first] = told(w, "here")
    assert isinstance(first, list)
    [at, x, y, heading, sure] = cast(list[float], first)
    assert (x, y) == pytest.approx((w.body.x, w.body.y), abs=0.08) and sure < 0.1
    assert at <= w.body.t and heading == pytest.approx(w.body.heading, abs=0.15)


def tail_room(w: Walk, side: int) -> None:
    """Something thin stands close to his tail, on that side of it."""
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    back, left = -0.3, side * 0.12
    w.body.legs = [
        (w.body.x + back * c - left * s, w.body.y + back * s + left * c),
    ]


def test_looking_round_he_doesnt_swing_his_tail_into_anything() -> None:
    """The finder wants nothing, so after a while he'd look to each side by himself."""
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    w.run(1)
    tail_room(w, -1)
    w.body.said.clear()
    began = w.body.heading
    w.run(GLANCE + 3)
    assert HARDLY in {d.turn for d in drives(w)}  # and his lidar goes on
    assert w.body.heading < began + 0.01


def test_nor_does_the_finder_take_him_where_the_lidar_sees_something() -> None:
    w = Walk()
    w.set_off()
    w.finder.asks = -0.1, 0.0
    w.run(0.5)
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    behind = OUTLINE[-1][0] / 1000 + 0.15
    x, y = w.body.x, w.body.y
    w.body.legs = [(x - behind * c, y - behind * s)]
    w.run(5)
    assert 0.05 < math.dist((x, y), (w.body.x, w.body.y)) < 0.15
    # Asked for nothing at all, his lidar would stop, and he'd be blind.
    drive = w.body.said[-1][1]
    assert isinstance(drive, Drive) and drive.speed == 0 < drive.turn < 0.01


def test_while_he_looks_for_himself_the_finders_idea_may_wander_off() -> None:
    """He has only turned round. So he looks near where he last stood as well."""
    w = Walk()
    w.make = lambda _: Lost(w.body)
    w.legs.go("the window")
    assert w.run(SEARCH, lambda: any(not g.why for g in w.went))


class Lost(Straight):
    """At first it's taken in by furniture, and it only believes what's very sure."""

    def __init__(self, body: Rolls) -> None:
        super().__init__(body)
        self.off = 0.9

    def tell(self, what: Mapping[str, object]) -> None:
        super().tell(what)
        match what:
            case {"here": [_, x, y, _, 0.05]}:
                x, y = cast(tuple[float, float], (x, y))
                self.off = 0.9 * (math.hypot(x - self._body.x, y - self._body.y) > 0.1)
            case _:
                pass


def test_with_no_room_to_turn_he_creeps_on_until_there_is() -> None:
    """The frame of the door that he came through is close to his tail. Before, he stood
    there and wanted to turn until the trip was given up."""
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    w.run(1)
    tail_room(w, -1)
    began = w.body.heading
    w.body.said.clear()
    w.finder.asks = 0.0, 0.5
    w.run(6)
    assert w.body.heading > began + 0.4
    assert all(abs(d.speed) <= 1000 * CREEPS for d in drives(w))


@pytest.mark.parametrize("behind", [False, True])
def test_wedged_he_does_whatever_there_is_room_for(behind: bool) -> None:
    """A bed was close to his tail. He was asked for nothing but what he had no room
    for, and stood there until he gave up, though the other way was free."""
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    w.run(1)
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    x, y = w.body.x, w.body.y
    front, back = BUMPER / 1000 + 0.012, -0.365
    # Beside the middle, where the safety controller has nothing to say about it.
    spots = [(front, 0.2), (front, -0.2), *([(back, 0.0)] if behind else [])]
    w.body.legs = [(x + a * c - b * s, y + a * s + b * c) for a, b in spots]
    w.run(0.5)
    w.finder.asks = 0.1, 0.0
    w.run(WEDGED - 1)
    assert math.dist((w.body.x, w.body.y), (x, y)) < 0.02
    w.run(WRIGGLES + 1)
    went = (w.body.x - x) * c + (w.body.y - y) * s
    assert abs(went) < 0.02 if behind else went < -0.08


def open_floor(w: Walk, upper: bool) -> InFront:
    """Nothing's there, as far as one of his depth sensors can see."""
    begin = 380 if upper else 120
    sides = [math.tan(math.radians(5.5 * (3.5 - i))) for i in range(8)]
    ways = [[Spot(x, round(x * t), 0) for x in (begin, 1000)] for t in sides]
    columns = tuple(Column(None, (a, b)) for a, b in ways)
    return InFront(w.body.t, upper, columns)


@pytest.mark.parametrize("dares", [False, True])
def test_with_no_way_he_turns_and_looks_at_whats_doubtful(dares: bool) -> None:
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    # A table's legs, to his left.
    w.body.legs = [
        (w.body.x + a * c - 0.6 * s, w.body.y + a * s + 0.6 * c) for a in (-0.5, 0.5)
    ]
    w.run(1)
    if dares:
        w.finder.news.append({"tries": TRIES})
    been = [w.body.heading]
    for i in range(80):
        w.legs.hear(open_floor(w, i % 2 == 0))
        w.run(0.1)
        been.append(w.body.heading)
    # Otherwise only the little look to each side.
    assert (max(been) - been[0] > 0.7) is dares  # to his left


def test_he_steps_back_from_what_doesnt_come_open() -> None:
    """Somebody has taken the table away, perhaps, and only from farther off can he see
    that."""
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    x, y = w.body.x, w.body.y
    w.body.legs = [(x + 0.65 * c - a * s, y + 0.65 * s + a * c) for a in (-0.3, 0.3)]
    w.run(1)
    w.finder.news.append({"tries": TRIES})
    back: list[float] = []
    for _ in range(130):
        w.legs.hear(InFront(w.body.t, True, (Column(None, None),) * 8))
        w.run(0.07)
        back.append((x - w.body.x) * c + (y - w.body.y) * s)
    assert BACK - 0.02 < max(back) < BACK + 0.08


def test_nor_to_where_only_his_other_senses_say_that_something_is() -> None:
    """The edge of a bed, say. His lidar looks under it, and sees its legs."""
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.0
    c, s = math.cos(w.body.heading), math.sin(w.body.heading)
    x, y = w.body.x, w.body.y
    back = OUTLINE[-1][0] / 1000 + 0.15
    w.body.legs = [(x - back * c - a * s, y - back * s + a * c) for a in (-0.5, 0.5)]
    w.run(1)
    w.finder.asks = -0.1, 0.0
    w.run(6)
    assert 0.01 < math.dist((x, y), (w.body.x, w.body.y)) < 0.15


def test_held_twice_by_the_same_thing_he_doesnt_creep_at_it_again() -> None:
    w = Walk()
    w.set_off()

    def creeps() -> bool:
        """The finder wants him to go on for a second, and then it doesn't."""
        said = len(w.body.said)
        w.finder.asks = 0.1, 0.0
        w.run(1)
        w.finder.asks = 0.0, 0.0
        w.run(1)
        drives = [m for _, m in w.body.said[said:] if isinstance(m, Drive)]
        return any(m.speed > 0 and m.turn == 0 for m in drives)

    w.body.held = 150  # any nearer, and his sides keep him from it after the first
    assert [creeps() for _ in range(5)] == [True, True, False, False, False]
    w.legs.stop()
    assert w.legs.go("the window") is None
    assert creeps(), "on the next trip he may"


def test_sent_again_he_doesnt_push_on_the_same_thing() -> None:
    w = Walk()
    w.set_off()
    w.finder.asks = 0.0, 0.5
    w.run(1)
    w.body.stop, w.body.because = 7, ("pushing",)
    w.run(0.2)
    assert w.went[-1].why is Why.STOPPED
    w.body.stop, w.body.because = 0, ()
    w.legs.clear(7)
    w.run(0.2)
    was = w.body.heading
    assert w.legs.go("the window") is None
    w.finder.asks = 0.0, 0.5
    x, y = w.body.x, w.body.y
    w.run(1)
    assert w.body.heading - was < 0.05
    assert math.dist((x, y), (w.body.x, w.body.y)) > 0.03, "he creeps out of it"
    w.finder.asks = 0.0, -0.5
    w.run(2)
    assert w.body.heading - was < -0.5


# ---- to something that he saw ----


def somebody(w: Walk, x: float = 1.7, y: float = 0.5) -> tuple[float, float]:
    """Two legs."""
    w.body.legs = [(x - 0.08, y), (x + 0.08, y)]
    return x, y


def test_he_goes_to_what_he_saw_and_stops_short_of_it() -> None:
    w = Walk()
    at = somebody(w)
    assert w.from_it(*at) > 1.7 and w.sees(*at) is None
    assert w.ended() is None
    assert 0.9 < w.from_it(*at) < 1.4
    first, last = w.went
    assert first == Going("the cat", False, None)
    assert last.there and not last.part
    b = w.body
    way = math.atan2(at[1] - b.y, at[0] - b.x) - b.heading
    assert last.left == pytest.approx(math.degrees(way), abs=5)


def test_he_goes_to_somebody_and_not_to_the_wall_beside_them() -> None:
    """It's 14 cm from them, and a little nearer, and whoever pointed was 2 degrees too
    far that way. But it's on his map, and they aren't."""
    w = Walk(Stands(-0.2, 0.6, 0))
    w.body.x, w.body.y, w.body.heading = -0.2, 0.6, 0
    w.run(0.2)
    at = somebody(w, 2.3, 0.76)
    assert w.sees(*at, aside=2) is None
    assert w.ended() is None and 0.9 < w.from_it(*at) < 1.35


def test_how_far_it_is_is_worked_out_once_he_knows_where_he_is() -> None:
    """His lidar doesn't turn before, and after that he follows nobody."""
    w = Walk()
    at = somebody(w)
    assert w.sees(*at) is None
    assert w.run(20, lambda: any("goal" in t for t in w.finder.told))
    w.body.legs = []  # and they walk off
    assert w.ended() is None and w.from_it(*at) < 1.4
    assert len([t for t in w.finder.told if "goal" in t]) == 1


def test_it_is_as_far_off_as_he_finds_wherever_he_stood_when_he_looked() -> None:
    """Somebody has turned him a little since, and his gyro knows."""
    w = Walk()
    at = somebody(w)
    still = w.still()
    b = w.body
    c, s = math.cos(b.heading), math.sin(b.heading)
    dx, dy = at[0] - b.x, at[1] - b.y
    spot = aimed(dx * c + dy * s, dy * c - dx * s)
    w.body.heading += 0.6
    w.run(0.2)
    assert w.legs.go_to(still, *spot, "the cat", True) is None
    assert w.ended() is None and 0.9 < w.from_it(*at) < 1.4
    way = math.atan2(at[1] - b.y, at[0] - b.x) - b.heading
    assert w.went[-1].left == pytest.approx(math.degrees(way), abs=8)


def test_if_he_cant_tell_how_far_he_goes_part_of_the_way() -> None:
    w = Walk(stands=Stands(-1, 0, 0.5))
    w.body.x = -1
    at = 1.8, 0.3  # something low, and his lidar only sees the wall behind it
    was = w.from_it(*at)
    assert w.sees(*at) is None and w.ended() is None
    assert w.went[-1].part and w.went[-1].left is not None
    assert SHORT < w.from_it(*at) < was - 0.3


def test_near_enough_already_he_stays_where_he_is() -> None:
    w = Walk()
    at = somebody(w, 0.9, 0.4)
    assert w.sees(*at) is None and w.ended() is None
    assert w.went[-1].there and (w.body.x, w.body.y) == (0, 0)


def test_what_isnt_on_the_floor_is_nowhere_to_go() -> None:
    w = Walk()
    assert w.legs.go_to(w.still(), 480, 20, "the lamp", True) is None
    assert w.ended() is Why.UNPLACED


def test_never_onto_a_mark_or_off_the_map() -> None:
    w = Walk()
    assert w.floor
    at = somebody(w)
    everywhere = Mark(((0.3, -1), (2.6, -1), (2.6, 1.8), (0.3, 1.8)))
    w.floor = replace(w.floor, marks=(everywhere,))
    assert w.sees(*at) is None and w.ended() is Why.MARKED
    w.floor = replace(w.floor, marks=(), grid=None)
    assert w.sees(*at) is None and w.ended() is Why.OFF_MAP
    assert w.from_it(0, 0) < 0.05


@pytest.mark.parametrize("why", [Why.NO_MAP, Why.NOT_ALLOWED, Why.LOST])
def test_he_is_refused_as_for_any_place(why: Why) -> None:
    w = Walk(stands=None if why is Why.LOST else NEAR)
    if why is Why.NO_MAP:
        w.floor = None
    w.body.allowed = why is not Why.NOT_ALLOWED
    w.run(1)
    assert w.sees(1.7, 0.5) is why and not w.legs.going


def test_he_needs_a_map_for_it_and_no_named_place() -> None:
    w = Walk()
    assert w.floor
    w.floor = replace(w.floor, places={})
    assert w.sees(*somebody(w)) is None and w.ended() is None


def test_only_the_newest_few_stills_and_none_that_is_old() -> None:
    w = Walk()
    first, *rest = [w.still() for _ in range(KEEPS_STILLS + 1)]
    assert 0 not in (first, *rest) and len({first, *rest}) == KEEPS_STILLS + 1
    with pytest.raises(KeyError):
        w.legs.go_to(first, 480, 270, "the cat", True)
    w.run(OLD + 1)
    with pytest.raises(KeyError):
        w.legs.go_to(rest[-1], 480, 270, "the cat", True)


def test_no_still_outlives_its_conversation() -> None:
    w = Walk()
    still = w.still()
    w.legs.forget_stills()
    with pytest.raises(KeyError):
        w.legs.go_to(still, 480, 270, "the cat", True)


def test_once_he_has_been_moved_no_still_says_where_anything_is() -> None:
    w = Walk()
    still = w.still()
    w.legs.was_moved()
    assert w.legs.go_to(still, 480, 270, "the cat", True) is Why.MOVED
    still, w.body.stop, w.body.because = w.still(), 3, ("lifted",)
    w.run(1)
    w.legs.clear(3)
    w.run(1)
    assert w.legs.cant() is None
    assert w.legs.go_to(still, 480, 270, "the cat", True) is Why.MOVED


def test_a_still_from_before_he_said_where_he_is_is_no_use() -> None:
    w = Walk()
    w.body.quiet = True
    w.run(SILENT + 0.5)
    assert w.still() == 0


def test_his_places_from_where_he_is() -> None:
    w = Walk(stands=Stands(0, 0, 0.5))
    near, *others = w.legs.where()
    assert (near.place, near.metres) == ("here", 0)
    assert [b.place for b in others] == ["the plant", "the window"]
    window = others[1]
    x, y = PLACES["the window"]
    assert window.metres == pytest.approx(math.hypot(x, y))
    left = math.degrees(math.atan2(y, x) - 0.5)
    assert window.left == pytest.approx(left)
    w.set_off()
    assert w.ended() is None
    assert [b.place for b in w.legs.where() if not b.metres] == ["the window"]


def test_lost_or_without_a_map_he_cant_say_where_he_is() -> None:
    assert not Walk(stands=None).legs.where()
    w = Walk()
    w.floor = None
    assert not w.legs.where()
