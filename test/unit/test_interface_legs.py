"""What his mind may ask of his wheels, and all that ends a trip."""

import math
from dataclasses import replace

import pytest
from interface_legs import PLACES, Straight, Walk

from robin.between import Going, Why
from robin.body.wire import LOW, Allow, Clear, Drive, Eyes
from robin.interface.legs import LOST, SEARCH
from robin.interface.maps import Mark, Stands


def drives(w: Walk) -> list[Drive]:
    return [m for _, m in w.body.said if isinstance(m, Drive)]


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
    assert w.legs.cant() is w.legs.go("the window") is Why.BROKEN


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
    w = Walk()
    w.set_off()
    w.body.quiet = True
    assert w.ended(2) is Why.BROKEN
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
    assert w.went[-1].why is Why.BROKEN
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


def test_it_says_that_hes_there_and_he_isnt() -> None:
    w = Walk()
    w.make = lambda _: _with(Straight(w.body), lies=True)
    w.legs.go("the window")
    assert w.ended() is Why.IN_THE_WAY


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
