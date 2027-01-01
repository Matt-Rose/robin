"""Who and what is around him: robin.interface.around. Each test is a scene."""

from collections.abc import Callable
from itertools import count

import numpy as np
import pytest

from robin.between import Seen
from robin.interface.around import (
    ALIVE,
    CUTS,
    DARK,
    GONE,
    LOOKS,
    STILL,
    Area,
    Around,
    Face,
)
from robin.interface.faces import Look

EVERY = 0.25  # s between two looks
TV = Area(left=40, right=15, top=20, bottom=5)
PAINTED = Face(-50, 15, 4)


def child(at: float) -> Face:
    """Somebody who sits as still as they can."""
    return Face(-10 + 0.3 * (int(at) % 5), 5, 4)


class Scene:
    def __init__(self) -> None:
        self.around, self.at = Around(), 100.0

    def go(
        self,
        seconds: float,
        faces: Callable[[float], list[Face]],
        cuts: float = 0,
        turned: bool = False,
    ) -> None:
        """`cuts`: s between two on the television."""
        for i in count(1):
            if i * EVERY > seconds:
                return
            self.at += EVERY
            cut = TV if cuts and i % round(cuts / EVERY) == 0 else None
            self.around.saw(self.at, faces(self.at), cut, turned)

    def there(self, direction: float | None) -> frozenset[Seen] | None:
        """Somebody has just spoken for 2 s."""
        return self.around.seen(direction, self.at - 2, self.at)


@pytest.fixture
def scene() -> Scene:
    return Scene()


SOMEBODY = frozenset({Seen.SOMEBODY})
PICTURE = frozenset({Seen.PICTURE})
SCREEN = frozenset({Seen.SCREEN})


def shown(at: float) -> Face:
    """A face on the television: another one after each cut, 4 s apart."""
    shot = int((at - 100) / 4)
    return Face(20 + 7 * (shot % 3), 10 + 3 * (shot % 2), 3 + shot % 4)


# ---- people and pictures ----


def test_a_face_is_somebody_where_the_voice_is_from(scene: Scene) -> None:
    scene.go(3, lambda at: [child(at)])
    assert scene.there(-15) == SOMEBODY
    assert scene.there(60) is None  # and never that nobody's there


def test_without_a_direction_he_cant_tell(scene: Scene) -> None:
    scene.go(3, lambda at: [child(at)])
    assert scene.there(None) is None


def test_a_painting_is_a_picture_once_he_has_watched_it(scene: Scene) -> None:
    scene.go(STILL - 2, lambda at: [PAINTED])
    assert scene.there(-50) == SOMEBODY  # he'd better answer it once
    scene.go(5, lambda at: [PAINTED])
    assert scene.there(-50) == PICTURE
    scene.go(60, lambda at: [])  # he looks elsewhere, and it still hangs there
    assert scene.there(-50) == PICTURE


def test_a_child_who_sits_still_is_never_a_picture(scene: Scene) -> None:
    scene.go(300, lambda at: [child(at)])
    assert scene.there(-10) == SOMEBODY
    scene.go(300, lambda at: [child(0)])  # asleep, or as good as
    assert scene.there(-10) == SOMEBODY


def test_somebody_who_moves_nearer_and_not_aside_has_moved(scene: Scene) -> None:
    scene.go(60, lambda at: [Face(0, 0, 4 + ALIVE * 5 * (at > 130))])
    assert scene.there(0) == SOMEBODY


def test_somebody_beside_a_painting(scene: Scene) -> None:
    scene.go(60, lambda at: [PAINTED, Face(-38 + at % 3, 10, 5)])
    assert scene.there(-45) == SOMEBODY | PICTURE


def test_when_his_head_has_turned_a_painting_hasnt_moved(scene: Scene) -> None:
    scene.go(STILL + 2, lambda at: [PAINTED])
    out = Face(PAINTED.left + 2, PAINTED.up, PAINTED.wide)
    scene.go(EVERY, lambda at: [out], turned=True)
    scene.go(5, lambda at: [out])
    assert scene.there(-50) == PICTURE


def test_somebody_who_has_left_isnt_there(scene: Scene) -> None:
    scene.go(5, lambda at: [child(at)])
    scene.go(1, lambda at: [])  # he may have missed them once
    assert scene.there(-10) == SOMEBODY
    scene.go(3, lambda at: [])  # that was before the words began
    assert scene.there(-10) is None
    scene.go(GONE, lambda at: [])
    assert scene.there(-10) is None


def test_nobody_knows_what_a_face_did_while_he_didnt_look(scene: Scene) -> None:
    for _ in range(12):
        scene.at += 4
        scene.go(EVERY, lambda at: [PAINTED])
    assert scene.there(-50) == SOMEBODY


def test_moved_or_asleep_he_knows_nothing(scene: Scene) -> None:
    scene.go(60, lambda at: [PAINTED, child(at)], cuts=4)
    scene.around.forget()
    assert scene.there(-50) is None and scene.there(25) is None


# ---- screens ----


def test_a_television_is_a_screen_and_so_are_its_faces(scene: Scene) -> None:
    scene.go(60, lambda at: [shown(at)], cuts=4)
    assert scene.there(30) == SCREEN
    assert scene.there(-40) is None


def test_it_takes_a_few_cuts(scene: Scene) -> None:
    assert CUTS == 3
    scene.go(8, lambda at: [], cuts=4)
    assert scene.there(30) is None
    scene.go(4, lambda at: [], cuts=4)
    assert scene.there(30) == SCREEN


def test_a_screen_that_shows_one_picture_isnt_known(scene: Scene) -> None:
    """It's switched off, or paused, so nobody in there speaks."""
    scene.go(60, lambda at: [Face(25, 10, 5)])
    assert scene.there(25) == PICTURE


def test_changes_all_over_the_place_are_no_screen(scene: Scene) -> None:
    for i in range(40):
        scene.at += 4
        aside = 13 * i % 104  # it's back where it was after 32 s
        changed = Area(50 - aside, 25 - aside, 20, 5)
        scene.around.saw(scene.at, [], changed, False)
        assert scene.there(30) is None


def test_when_his_head_turns_nothing_has_changed(scene: Scene) -> None:
    scene.go(60, lambda at: [], cuts=4, turned=True)
    assert scene.there(30) is None


def test_one_thats_switched_off_is_no_screen_in_the_end(scene: Scene) -> None:
    scene.go(20, lambda at: [], cuts=4)
    scene.go(DARK + 5, lambda at: [])
    assert scene.there(30) is None


def test_somebody_beside_the_television(scene: Scene) -> None:
    scene.go(60, lambda at: [shown(at), Face(8 + 0.2 * (at % 5), 0, 5)], cuts=4)
    assert scene.there(15) == SOMEBODY | SCREEN


def test_somebody_who_stands_in_front_of_it(scene: Scene) -> None:
    """From before he knew that it's a screen, or he'd have to walk there."""
    scene.go(60, lambda at: [Face(28 + 0.3 * (int(at) % 5), 12, 6)], cuts=4)
    assert scene.there(28) == SOMEBODY | SCREEN


def test_somebody_who_walks_in_front_of_it(scene: Scene) -> None:
    scene.go(40, lambda at: [], cuts=4)
    began = scene.at
    # In a hurry, and in the middle of it there's a cut.
    scene.go(4.25, lambda at: [Face(-24 + 14 * (at - began), 12, 6)], cuts=4)
    assert scene.there(34) == SOMEBODY | SCREEN


# ---- who they are is for company.py, which needs their looks ----


def looks_like(who: int, left: float = -10) -> Face:
    return Face(left, 5, 4, Look(np.eye(512, dtype=np.float32)[who], 20))


def test_somebody_is_there_with_the_last_few_looks_at_them() -> None:
    around = Around()
    for i in range(LOOKS + 3):
        around.saw(100 + i * EVERY, [looks_like(1)], None, False)
    last = 100 + (LOOKS + 2) * EVERY
    [one] = around.people(last, last)
    assert one.left == -10 and len(one.looks) == LOOKS
    assert not around.people(last + 1, last + 2) and not around.people(0, 99)


def test_two_who_cross_arent_one_person() -> None:
    around = Around()
    for i, who in enumerate([1, 1, 2]):
        around.saw(100 + i * EVERY, [looks_like(who)], None, False)
    [one] = around.people(100, 101)
    assert [int(x.numbers.argmax()) for x in one.looks] == [2]


def test_a_painting_is_nobody_and_neither_is_a_face_on_the_television() -> None:
    s = Scene()
    s.go(STILL + 2, lambda _: [PAINTED])
    assert not s.around.people(s.at - 1, s.at)
    s = Scene()
    s.go(60, lambda at: [shown(at)], cuts=4)
    assert not s.around.people(s.at - 1, s.at)
