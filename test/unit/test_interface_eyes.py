"""What his video shows of who is around him: robin.interface.eyes and glance."""

import math

import cv2
import numpy as np
import pytest
from interface_lens import LENSES, SIZE
from PIL import Image

from robin.between import Seen
from robin.body.gate import Picture
from robin.body.wire import Eye, Pose
from robin.interface.around import STILL
from robin.interface.eyes import EVERY, Eyes
from robin.interface.faces import SMALLEST, Look
from robin.interface.faces_models import Box, Found
from robin.interface.glance import GRID, Glance, Greys, Looking

R = np.random.default_rng(1)
LOOK = Look(np.eye(512, dtype=np.float32)[0], 20)


# ---- one look ----


def room(seed: int = 1, wide: int = 960) -> Greys:
    """Something to look at, with no edges in it: greys, as a camera has them."""
    r = np.random.default_rng(seed)
    rough = r.integers(60, 200, (wide * 9 // 16 // 30 + 2, wide // 30 + 2))
    smooth = cv2.resize(rough.astype(np.float32), (wide, wide * 9 // 16))
    return smooth.astype(np.float32)


def jpeg(greys: Greys, light: float = 1) -> bytes:
    noisy = greys * light + R.normal(0, 4, greys.shape)
    return cv2.imencode(".jpg", np.clip(noisy, 0, 255).astype(np.uint8))[1].tobytes()


def look(*pictures: bytes) -> Glance:
    looking = Looking(lambda _: [])
    for x in pictures[:-1]:
        looking(x)
    glance = looking(pictures[-1])
    assert glance
    return glance


def television(shows: int) -> Greys:
    greys = room()
    greys[60:240, 300:620] = room(shows, 320)[:180]
    return greys


@pytest.mark.parametrize("light", [1, 0.4])
def test_nothing_has_changed(light: float) -> None:
    glance = look(jpeg(room(), light), jpeg(room(), light))
    assert glance.changed is None and glance.shifted < 5
    assert look(jpeg(room())).changed is None  # the first one


def test_a_cut_on_a_television_is_a_rectangle() -> None:
    dark, bright = television(5) * 1, television(6) * 1
    dark[60:240, 300:620] *= 0.4
    glance = look(jpeg(dark), jpeg(bright))
    assert glance.changed and glance.shifted == 0
    b, square = glance.changed, 960 / GRID[0]
    assert (b.left, b.top) == pytest.approx((300, 60), abs=1.5 * square)
    assert (b.width, b.height) == pytest.approx((320, 180), abs=2.5 * square)


def test_somebody_who_moves_isnt_a_rectangle() -> None:
    def person(x: int) -> bytes:
        greys = room() * 1
        cv2.ellipse(greys, (x, 260), (45, 60), 0, 0, 360, 240, -1)
        cv2.ellipse(greys, (x, 480), (120, 160), 0, 0, 360, 20, -1)
        return jpeg(greys)

    for step in (20, 60, 150):
        glance = look(person(400), person(400 + step))
        assert glance.changed is None and glance.shifted == 0


def test_a_lamp_isnt_one_either() -> None:
    glance = look(jpeg(room()), jpeg(room() * 1.5))
    assert glance.changed is None and glance.shifted < 5


def test_when_hes_moved_all_of_it_shifts() -> None:
    wide = room(wide=1280)
    at, then = wide[:540, 100:1060], wide[:540, 145:1105]
    assert look(jpeg(at), jpeg(then)).shifted == pytest.approx(45, abs=8)
    assert look(jpeg(room(1)), jpeg(255 - room(1))).shifted == math.inf


def test_a_picture_that_cant_be_read_is_none() -> None:
    looking = Looking(lambda _: [])
    assert looking(b"not a picture") is None
    assert looking(jpeg(room())) is not None


def test_faces_are_only_found() -> None:
    box = Box(1, 2, 3, 4)
    glance = Looking(lambda _: [Found(0.9, box, np.zeros((5, 2)))])(jpeg(room()))
    assert glance and glance.faces == (box,)


def test_numbers_are_made_of_a_face_only_if_theyre_wanted_and_its_big_enough() -> None:
    made: list[Box] = []

    def know(_: Image.Image, face: Found) -> Look:
        made.append(face.box)
        return LOOK

    near, far = Box(1, 2, SMALLEST, 50), Box(90, 2, SMALLEST - 1, 50)
    both = [Found(0.9, x, np.zeros((5, 2))) for x in (near, far)]
    looking = Looking(lambda _: both, know)
    glance = looking(jpeg(room()))
    assert glance and not glance.looks and not made
    glance = looking(jpeg(room()), True)
    assert glance and glance.looks == (LOOK, None) and made == [near]


# ---- from a picture to a direction ----


class Watching:
    def __init__(self, eye: Eye = Eye.RIGHT) -> None:
        self.moved = 0
        self.eyes = Eyes(LENSES, self._moved)
        self.eye, self.at = eye, 100.0
        self.pose()

    def _moved(self) -> None:
        self.moved += 1

    def pose(self, turn: float = 0, joint: str = "holding") -> None:
        joints = joint, "holding", "holding"
        self.eyes.hear(Pose(self.at, (0, 0, turn), joints, True, False))

    def sees(
        self,
        *faces: Box,
        seconds: float = EVERY,
        changed: Box | None = None,
        shifted: float = 0,
        size: tuple[int, int] = SIZE,
    ) -> None:
        for _ in range(round(seconds / EVERY)):
            self.at += EVERY
            self.eyes.came(Picture(b"", self.at, self.eye))
            one = self.eyes.next()
            assert one
            self.eyes.saw(one, Glance(size, faces, changed, shifted))

    def there(self, direction: float) -> frozenset[Seen] | None:
        return self.eyes.seen(direction, self.at - 1, self.at)


SOMEBODY = frozenset({Seen.SOMEBODY})
MIDDLE = Box(930, 480, 100, 100)
LEFT = Box(280, 480, 80, 80)  # some 45 degrees


@pytest.mark.parametrize("eye", Eye)
def test_a_face_in_the_middle_is_straight_ahead(eye: Eye) -> None:
    w = Watching(eye)
    w.sees(MIDDLE)
    assert w.there(0) == SOMEBODY and w.there(45) is None and w.there(-45) is None


def test_each_look_stays_with_its_own_face() -> None:
    w = Watching()
    w.at += EVERY
    w.eyes.came(Picture(b"", w.at, w.eye))
    one = w.eyes.next()
    assert one
    w.eyes.saw(one, Glance(SIZE, (MIDDLE, LEFT), None, 0, (None, LOOK)))
    ahead, left = sorted(w.eyes.people(w.at, w.at), key=lambda x: x.left)
    assert abs(ahead.left) < 5 and not ahead.looks
    assert left.left > 40 and left.looks == (LOOK,)


def test_a_face_at_the_side_is_to_his_left() -> None:
    w = Watching()
    w.sees(LEFT)
    assert w.there(45) == SOMEBODY and w.there(0) is None and w.there(-45) is None


def test_his_heads_turn_is_added() -> None:
    w = Watching()
    w.pose(turn=60)
    w.at += 1
    w.sees(MIDDLE)
    assert w.there(60) == SOMEBODY and w.there(0) is None


def test_while_his_head_moves_he_cant_say_where_anything_is() -> None:
    w = Watching()
    for turn in (10, 20, 30, 40):
        w.at += EVERY
        w.eyes.came(Picture(b"", w.at - 0.05, w.eye))
        w.pose(turn=turn)
        one = w.eyes.next()
        assert one
        w.eyes.saw(one, Glance(SIZE, (MIDDLE,), None, 0))
    assert all(w.there(x) is None for x in range(-60, 90, 10))


def test_nor_with_a_joint_that_doesnt_answer() -> None:
    w = Watching()
    w.pose(joint="fault")
    w.at += 1
    w.sees(MIDDLE)
    assert w.there(0) is None


def test_nor_with_an_eye_that_was_never_measured() -> None:
    eyes = Eyes({}, lambda: None)
    eyes.hear(Pose(0, (0, 0, 0), ("holding", "holding", "holding"), True, False))
    eyes.came(Picture(b"", 1, Eye.RIGHT))
    assert eyes.next() is None  # it's not even looked at
    w = Watching()
    w.sees(MIDDLE, size=(1280, 720))
    assert w.there(0) is None


def test_a_painting_stays_one_when_he_turns_his_head() -> None:
    w = Watching()
    w.sees(MIDDLE, seconds=STILL + 2)
    assert w.there(0) == {Seen.PICTURE}
    w.pose(turn=45)
    w.at += 1
    w.sees(Box(1601, 480, 90, 100), seconds=5)  # about where it is in the picture then
    assert Seen.PICTURE in (w.there(0) or ())


def test_when_somebody_moves_him_he_forgets_the_room() -> None:
    w = Watching()
    w.sees(MIDDLE, seconds=2)
    w.sees(MIDDLE, shifted=5)
    assert w.there(0) == SOMEBODY and not w.moved
    w.sees(MIDDLE, shifted=60)
    assert w.there(0) is None and w.moved == 1


def test_when_his_own_head_turns_nobody_has_moved_him() -> None:
    w = Watching()
    w.sees(MIDDLE, seconds=2)
    w.pose(turn=20)
    w.at += 1
    w.sees(MIDDLE, shifted=300)
    assert not w.moved and w.there(20) == SOMEBODY


def test_a_television_by_its_cuts() -> None:
    w = Watching()
    screen = Box(900, 400, 300, 170)
    for _ in range(4):
        w.sees(seconds=4)
        w.sees(changed=screen)
    assert w.there(0) == {Seen.SCREEN} and w.there(60) is None


def test_he_looks_only_at_the_newest_and_not_too_often() -> None:
    eyes = Eyes(LENSES, lambda: None)
    for i in range(3):
        eyes.came(Picture(bytes([i]), i / 10, Eye.RIGHT))
    one = eyes.next()
    assert one and one.jpeg == b"\x02"
    eyes.came(Picture(b"", 0.3, Eye.RIGHT))
    assert eyes.next() is None
    eyes.came(Picture(b"", 0.2 + EVERY, Eye.RIGHT))
    assert eyes.next()
    eyes.came(Picture(b"", 0.1, Eye.RIGHT))  # the Pi has started again
    assert eyes.next()
