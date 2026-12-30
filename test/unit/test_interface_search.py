"""What the mind is told while he sees no way: robin.interface.search."""

from robin.between import Ahead, Search, Trying
from robin.interface.search import AGAIN, HOLDS, Looking


def test_he_isnt_looking_for_one_until_he_has_failed_twice_running() -> None:
    x = Looking()
    assert x.news(0) == (False, None)
    x.no_way(1)
    assert x.news(1) == (False, None)  # somebody stands in the doorway
    x.way(2, doubted=False)
    x.no_way(9)
    assert x.news(9) == (False, None)
    x.no_way(13)
    assert x.news(13) == (True, Search(Trying.WAITS, 4, None))
    x.no_way(14)
    assert x.news(14) == (False, None)


def test_each_new_thing_that_he_tries_is_told_once() -> None:
    x = Looking()
    x.no_way(0)
    x.no_way(4)
    x.news(4)
    x.tries(Trying.MOVES)
    assert x.news(5) == (True, Search(Trying.MOVES, 5, None))
    assert x.news(6) == (False, None)
    x.way(20, doubted=True)
    assert x.news(20) == (True, Search(Trying.LOOKS, 20, None))
    x.way(21, doubted=True)
    assert x.news(21) == (False, None)


def test_a_way_only_through_somewhere_doubtful_is_a_search_too() -> None:
    x = Looking()
    x.no_way(3)
    x.way(7, doubted=True)
    assert x.news(7) == (True, Search(Trying.LOOKS, 4, None))


def test_by_turns_the_same_two_things_arent_told_each_time() -> None:
    x = Looking()
    x.no_way(0)
    x.no_way(0)
    told: list[int] = []
    for t in range(0, 61, 4):
        x.tries(Trying.MOVES if t % 8 else Trying.WAITS)
        if x.news(t)[0]:
            told.append(t)
    assert told == [0, 4, 32, 36]  # and that he's still at it, now and then
    assert 24 < AGAIN <= 32


def test_whats_ahead_is_told_once_he_sees_it() -> None:
    x = Looking()
    x.no_way(0)
    x.no_way(1)
    assert x.news(1) == (True, Search(Trying.WAITS, 1, None))
    x.stands(Ahead.LOW)
    assert x.news(2) == (True, Search(Trying.WAITS, 2, Ahead.LOW))
    x.stands(Ahead.SOMETHING)  # he turns, and sees something else, and nothing
    assert x.news(3) == (False, None)
    x.stands(None)
    assert x.news(4) == (False, None)
    x.tries(Trying.MOVES)
    assert x.news(5) == (True, Search(Trying.MOVES, 5, None))


def test_there_is_a_way_again_once_it_holds() -> None:
    x = Looking()
    x.no_way(0)
    x.no_way(1)
    x.news(1)
    x.way(2, doubted=False)
    assert x.news(2.1) == (False, None)
    x.no_way(3)
    x.way(4, doubted=False)
    assert x.news(4 + HOLDS - 0.1) == (False, None)
    assert x.news(4 + HOLDS) == (True, None)
    assert x.news(99) == (False, None)
    x.no_way(100)
    x.no_way(104)
    assert x.news(104) == (True, Search(Trying.WAITS, 4, None))
