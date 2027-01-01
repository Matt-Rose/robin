"""Who is it, by voice and by face together? robin.interface.together."""

from itertools import product

import pytest

from robin.interface.together import (
    BY_FACE,
    CHILD_LIKELY,
    FACE_MIDDLE,
    LIKELY,
    MIDDLE,
    MOST,
    NOBODY,
    SURE,
    TOGETHER,
    Face,
    Likes,
    Who,
    judge,
)

ANA, BEN = "Ana", "Ben"


def face(likes: Likes, clear: bool = True) -> Face:
    return Face(likes, clear)


def test_the_more_its_like_theirs_the_surer_he_is() -> None:
    each = [judge({ANA: x, BEN: 0}, None) for x in (0.45, 0.5, 0.55, 0.6)]
    assert {x.person for x in each} == {ANA}
    sure = [x.sure for x in each]
    assert sure == sorted(sure) and sure[0] < 0.8 < sure[1] < 0.95 < sure[-1]


@pytest.mark.parametrize("much", [0.0, 0.2, 0.3, 0.35, MIDDLE])
def test_a_child_whom_he_never_learnt_isnt_an_adult(much: float) -> None:
    """Half of the children were less than 0.2 like one of two adults, and 97 in 100
    less than 0.35. It isn't enough that they're less like the other adult."""
    assert judge({ANA: much, BEN: -0.1}, None) == NOBODY
    assert judge(None, face({ANA: much, BEN: -0.1})) == NOBODY


def test_hes_never_certain() -> None:
    assert judge({ANA: 1}, None).sure == pytest.approx(MOST)
    assert judge({ANA: 1}, face({ANA: 1})) == Who(ANA, TOGETHER, True)
    assert MOST < TOGETHER < 1


@pytest.mark.parametrize("heard", [None, {}, {BEN: 0.0}, {ANA: MIDDLE + 0.03}])
def test_a_face_that_the_voice_doesnt_bear_out_isnt_enough_for_bedtime(
    heard: Likes | None,
) -> None:
    """A photo that's held up would do, and 0.95 opens it."""
    who = judge(heard, face({ANA: 1}))
    assert who == Who(ANA, BY_FACE) and BY_FACE < 0.95


def test_as_much_like_one_as_like_the_other_he_cant_say() -> None:
    both = {ANA: 0.6, BEN: 0.58}
    assert judge(both, None) == judge(None, face(both)) == NOBODY


def test_with_nobody_learnt_or_nothing_to_go_by_he_knows_nobody() -> None:
    assert judge(None, None) == judge({}, face({})) == NOBODY


def test_two_that_arent_sure_are_surer_together() -> None:
    heard, seen = {ANA: 0.45}, {ANA: 0.47}
    alone = [judge(heard, None).sure, judge(None, face(seen)).sure]
    assert max(alone) < judge(heard, face(seen)).sure


def test_a_voice_that_isnt_theirs_takes_back_what_the_face_gave() -> None:
    seen = face({ANA: 0.55})
    assert judge(None, seen).person == ANA
    assert judge({ANA: 0.1}, seen) == NOBODY


def test_if_they_say_two_people_he_doesnt_know() -> None:
    """Neither outvotes the other, however sure it is."""
    heard, seen = {ANA: 0.9, BEN: MIDDLE}, {ANA: FACE_MIDDLE, BEN: 0.47}
    assert judge(heard, None).person == ANA and judge(None, face(seen)).person == BEN
    assert judge(heard, face(seen)) == NOBODY


def test_a_child_who_was_only_learnt_by_face_is_known_by_it() -> None:
    """What an adult's voice is like says nothing about somebody who isn't in it."""
    who = judge({ANA: 0.0}, face({ANA: 0.0, BEN: 0.6}))
    assert who.person == BEN and not who.both


def test_a_poor_look_speaks_against_nobody() -> None:
    heard, seen = {ANA: 0.55}, {ANA: 0.1}
    assert judge(heard, face(seen)) == NOBODY
    assert judge(heard, face(seen, clear=False)) == judge(heard, None)
    assert judge(heard, face({ANA: 0.55}, clear=False)).both


@pytest.mark.parametrize("much", [0.43, 0.45, 0.5, 0.55])
def test_a_friend_who_sounds_a_little_like_a_child_isnt_them(much: float) -> None:
    """As much alike as that, an adult is probably who it sounds like."""
    assert judge({ANA: much}, None).person == ANA
    assert judge({ANA: much}, None, {ANA}) == NOBODY
    assert judge({ANA: 0.65}, None, {ANA}).sure >= CHILD_LIKELY


def test_a_child_has_to_be_surer_only_if_theres_no_face_that_says_so() -> None:
    """By that they're known as well as anybody, and their voice takes no name away."""
    seen = face({ANA: 0.45})
    assert judge(None, seen, {ANA}) == judge(None, seen) != NOBODY
    assert judge({BEN: 0.0}, seen, {ANA}) == judge({BEN: 0.0}, seen)
    with_voice = judge({ANA: 0.5}, seen, {ANA})
    assert with_voice.person == ANA and with_voice.sure > judge(None, seen).sure
    assert judge({ANA: 0.5}, face({ANA: 0.38}), {ANA}) == NOBODY


def test_one_childs_voice_doesnt_change_what_an_adults_is_worth() -> None:
    who = judge({ANA: 0.5, BEN: 0.1}, None, {BEN})
    assert who == judge({ANA: 0.5, BEN: 0.1}, None)


def test_both_is_only_if_each_by_itself_is_sure_that_its_them() -> None:
    steps = [x / 50 for x in range(51)]
    for heard, seen in product(steps, steps):
        alone = judge({ANA: heard}, None), judge(None, face({ANA: seen}))
        who = judge({ANA: heard}, face({ANA: seen}))
        assert who.both == all(x.person == ANA and x.sure >= SURE for x in alone)
        assert who.person is None or who.sure >= LIKELY


@pytest.mark.parametrize("much", [0.5, 0.8, 1.0])
def test_one_of_them_alone_is_never_both(much: float) -> None:
    assert not judge({ANA: much}, None).both
    assert not judge(None, face({ANA: much})).both
    assert not judge({ANA: much}, face({BEN: 0.1})).both


def test_who_it_is_isnt_shown_by_mistake() -> None:
    assert ANA not in repr(Who(ANA, 0.9)) + repr(face({ANA: 0.5}))
