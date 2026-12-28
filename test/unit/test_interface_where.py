"""Where in the room is something that one of his eyes sees?"""

from collections.abc import Sequence
from dataclasses import replace

import cv2
import numpy as np
import pytest
from interface_lens import LENSES, SIZE

from robin.body.wire import Eye, Pose, Three
from robin.interface import where
from robin.interface.lens import Array, Lens
from robin.interface.where import FACE, Direction, Head, far, look_at, place, turned

HOLDING = ("holding", "holding", "holding")
MIDDLE = (960.0, 540.0)
# No bend and nothing off the middle, so that what comes out can be said beforehand.
PLAIN = {
    eye: replace(LENSES[eye], focal=(1000, 1000), middle=MIDDLE, bend=(0,) * n)
    for eye, n in ((Eye.RIGHT, 4), (Eye.LEFT, 5))
}


def pose(at: float, *angle: float, trusted: bool = False, nod: str = "holding") -> Pose:
    up, tilt, turn = angle or (0, 0, 0)
    return Pose(at, (up, tilt, turn), (nod, "holding", "holding"), trusted, False)


def seen(
    spot: tuple[float, float] = MIDDLE,
    angle: Three = (0, 0, 0),
    eye: Eye = Eye.RIGHT,
    mm: float = 1e7,
) -> Direction:
    head = Head(PLAIN)
    head.hear(pose(0, *angle))
    found = head.where(eye, 1, SIZE, spot, mm)
    assert found
    return found


# ---- the signs, each by itself ----


@pytest.mark.parametrize("eye", Eye)
def test_straight_ahead_is_a_little_up(eye: Eye) -> None:
    d = seen(eye=eye)
    assert (d.left, d.up) == pytest.approx((0, 10), abs=0.01)
    assert d.look == pytest.approx((0, 0, 0), abs=0.01)  # he looks at it already


def test_what_is_to_the_left_in_a_picture_is_to_his_left() -> None:
    d = seen((500, 540))
    assert d.left > 20 and d.look[2] == pytest.approx(d.left)
    assert seen((1400, 540)).left < -20


def test_what_is_high_in_a_picture_is_above_him() -> None:
    assert seen((960, 300)).up > 20 and seen((960, 300)).look[0] > 10
    assert seen((960, 900)).up < 0 and seen((960, 900)).look[0] < -10


def test_his_head_turned_left_sees_what_is_on_his_left() -> None:
    d = seen(angle=(0, 0, 40))
    assert (d.left, d.up) == pytest.approx((40, 10), abs=0.01)


def test_his_head_nodded_up_sees_what_is_above() -> None:
    d = seen(angle=(20, 0, 0))
    assert (d.left, d.up) == pytest.approx((0, 30), abs=0.01)


def test_his_head_tilted_left_sees_the_left_of_the_picture_lower() -> None:
    level, tilted = seen((500, 540)), seen((500, 540), (0, 15, 0))
    assert tilted.up < level.up - 3
    assert seen((1400, 540), (0, 15, 0)).up > level.up + 3


def test_the_neck_turns_first_and_carries_the_nod_and_the_tilt() -> None:
    ahead, left, up = np.eye(3)
    how = turned((30, 0, 90))
    # Turned to the left, his nose is up from there, and not to one side.
    assert how @ ahead == pytest.approx([0, np.cos(np.pi / 6), 0.5])
    how = turned((90, 20, 0))  # he looks at the ceiling, and a tilt turns him about it
    assert how @ ahead == pytest.approx(up)
    assert (how @ left)[2] == pytest.approx(0)


@pytest.mark.parametrize("eye", Eye)
def test_a_face_to_his_left_turns_him_left_however_his_head_is(eye: Eye) -> None:
    for angle in ((15, 10, 20), (-15, -10, -30), (20, -15, 60)):
        spot = (700.0, 540.0)  # to the left of the middle
        assert seen(spot, angle, eye).look[2] > angle[2] + 3


# ---- near him ----


def test_his_eyes_are_in_front_of_what_his_head_turns_about() -> None:
    assert place(Eye.RIGHT, np.array([1.0, 0, 0]), (0, 0, 0), 0) == pytest.approx(
        [59, -24, 57]
    )
    # Turned a quarter to the left, the right eye is ahead, and in front is left.
    assert place(Eye.RIGHT, np.array([1.0, 0, 0]), (0, 0, 90), 0) == pytest.approx(
        [24, 59, 57]
    )
    assert seen(mm=500).up > seen().up + 3  # his eyes are above his neck too


def test_looking_at_it_puts_it_in_the_middle_of_his_view() -> None:
    rng = np.random.default_rng(1)
    between = np.mean([*where.EYES.values()], axis=0)
    tip = np.radians(where.TIPPED)
    for _ in range(100):
        there = np.array([rng.uniform(200, 2000), *rng.uniform(-600, 600, 2)])
        nod, tilt, turn = look_at(there)
        how = turned((nod, tilt, turn))
        way = there - how @ between
        ahead = how @ np.array([np.cos(tip), 0, np.sin(tip)])
        assert way / np.linalg.norm(way) == pytest.approx(ahead, abs=1e-6)
        assert tilt == 0


def test_a_bigger_face_is_nearer() -> None:
    lens = PLAIN[Eye.LEFT]
    for mm in (400, 1000, 3000):
        half = FACE / 2 / mm * 1000
        assert far(lens, 960 - half, 960 + half, 540) == pytest.approx(mm, rel=0.01)


# ---- with real lenses, any way that his head can be ----


def _spot(lens: Lens, there: Array) -> tuple[float, float]:
    """Where a camera sees something: right, down and ahead of it. OpenCV's own way, so
    that our way back is tried against somebody else's way there."""
    (fx, fy), (cx, cy) = lens.focal, lens.middle
    k = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
    how, none = cv2.fisheye if lens.curved else cv2, np.zeros(3)
    at = there.reshape(1, 1, 3)
    [[[x, y]]] = how.projectPoints(at, none, none, k, np.array(lens.bend, float))[
        0
    ].tolist()
    return x, y


def _in_the_room(
    eye: Eye, spot: Sequence[float], angle: Three, mm: float
) -> tuple[tuple[float, float], Array]:
    """Something that this eye sees near `spot`, worked out here from the start and with
    none of where.py's sums: where in the picture it is, and where in the room."""
    lens = LENSES[eye]
    (fx, fy), (cx, cy) = lens.focal, lens.middle
    x, y = (spot[0] - cx) / fx, (spot[1] - cy) / fy
    if lens.curved:
        r = np.hypot(x, y)
        x, y, z = np.sin(r) * x / r, np.sin(r) * y / r, np.cos(r)
    else:
        z = 1.0
    there = np.array([x, y, z]) / np.linalg.norm([x, y, z]) * mm
    nod, tilt, turn = np.radians(angle)
    a = np.array([there[2], -there[0], -there[1]])
    c, s = np.cos(np.radians(10)), np.sin(np.radians(10))
    a = np.array([c * a[0] - s * a[2], a[1], s * a[0] + c * a[2]])
    a = a + ([59, -24, 57] if eye is Eye.RIGHT else [50, 24, 55])
    c, s = np.cos(tilt), np.sin(tilt)
    a = np.array([a[0], c * a[1] + s * a[2], -s * a[1] + c * a[2]])
    c, s = np.cos(nod), np.sin(nod)
    a = np.array([c * a[0] - s * a[2], a[1], s * a[0] + c * a[2]])
    c, s = np.cos(turn), np.sin(turn)
    a = np.array([c * a[0] - s * a[1], s * a[0] + c * a[1], a[2]])
    return _spot(lens, there), a


@pytest.mark.parametrize("eye", Eye)
@pytest.mark.parametrize("wrong", [1.0, 0.8, 1.25], ids=["right", "near", "far"])
def test_anywhere_in_the_picture_and_any_way_his_head_is(
    eye: Eye, wrong: float
) -> None:
    """`wrong`: how far out the guess of how far away it is."""
    rng = np.random.default_rng(int(wrong * 100))
    worst = {"middle": 0.0, "edge": 0.0}
    for _ in range(300):
        nod, tilt, turn = (rng.uniform(-a, a) for a in (35, 20, 120))
        mm = rng.uniform(500, 4000)
        near = rng.uniform((0, 0), SIZE)
        spot, there = _in_the_room(eye, near.tolist(), (nod, tilt, turn), mm)
        if not (0 <= spot[0] <= SIZE[0] and 0 <= spot[1] <= SIZE[1]):
            continue
        head = Head(LENSES)
        head.hear(pose(0, nod, tilt, turn))
        d = head.where(eye, 1, SIZE, spot, mm * wrong)
        assert d and d.sure
        up, left = np.radians([d.up, d.left])
        way = np.array(
            [np.cos(up) * np.cos(left), np.cos(up) * np.sin(left), np.sin(up)]
        )
        off = np.degrees(np.arccos(min(way @ there / np.linalg.norm(there), 1)))
        middle = (abs(np.array(spot) / SIZE - 0.5) <= 0.25).all()
        part = "middle" if middle else "edge"
        worst[part] = max(worst[part], float(off))
    # The order allows 1 degree in the middle and 3 at the edges. With the distance
    # known, nearly none of that is ours, which leaves it for the lens and the head.
    most = (0.01, 0.01) if wrong == 1 else (2.5, 3)
    assert worst["middle"] < most[0] and worst["edge"] < most[1]


# ---- his head at the moment of the picture ----


def moving(*poses: tuple[float, float]) -> Head:
    head = Head(PLAIN)
    for at, turn in poses:
        head.hear(pose(at, 0, 0, turn))
    return head


def look(head: Head, taken: float) -> Direction:
    d = head.where(Eye.RIGHT, taken, SIZE, MIDDLE, 1e7)
    assert d
    return d


def test_a_picture_goes_with_how_his_head_was_then() -> None:
    head = moving((1.0, 0), (1.2, 2), (1.4, 4), (5.0, 60))
    # It was taken at some time from then until LATE later, so the middle of that.
    assert look(head, 1.25).left == pytest.approx(3, abs=0.01)


def test_a_picture_taken_while_his_head_moved_fast_is_unsure() -> None:
    fast = moving((1.0, 0), (1.2, 16), (1.4, 32), (1.6, 48))
    assert not look(fast, 1.2).sure
    slow = moving((1.0, 0), (1.2, 2), (1.4, 4), (1.6, 6))
    assert look(slow, 1.2).sure


def test_and_so_is_one_from_after_the_last_that_he_said() -> None:
    fast = moving((1.0, 0), (1.2, 16))
    # With SLACK, a picture from 1.2 would begin while it was seen to move.
    assert not look(fast, 1.24).sure
    assert look(fast, 1.45).sure  # by now he'd have said so, if it was still moving


def test_a_little_before_its_time_counts_too() -> None:
    head = moving((1.0, 0), (1.2, 16), (5.0, 17))  # it had only just stopped
    assert not look(head, 1.2).sure
    assert look(head, 1.25).sure


def test_until_he_says_that_it_moved_it_was_where_it_was() -> None:
    """He says nothing while his head is still, so it didn't creep there."""
    head = moving((1.0, 0), (9.0, 1), (9.2, 17))
    assert look(head, 5).left == pytest.approx(0, abs=0.01)
    assert look(head, 5).sure


def test_before_he_has_said_anything_nobody_knows() -> None:
    assert Head(PLAIN).where(Eye.RIGHT, 1, SIZE, MIDDLE) is None
    assert not look(moving((2.0, 10)), 1).sure


@pytest.mark.parametrize("joint", ["fault", "checking"])
def test_a_joint_that_does_not_answer_makes_him_unsure(joint: str) -> None:
    head = Head(PLAIN)
    head.hear(pose(0, 0, 0, 0, nod=joint))
    assert not look(head, 1).sure
    head.hear(pose(2, 0, 0, 0))
    assert look(head, 3).sure


def test_whether_his_nod_was_checked_is_said_apart() -> None:
    head = Head(PLAIN)
    head.hear(pose(0, 0, 0, 0))
    assert look(head, 1).sure and not look(head, 1).checked
    head.hear(pose(2, 0, 0, 0, trusted=True))
    assert look(head, 3).checked


def test_when_his_clock_begins_again_the_past_is_forgotten() -> None:
    head = moving((100.0, 50), (1.0, 0))
    assert look(head, 2).left == pytest.approx(0, abs=0.01)


def test_he_only_remembers_the_last_few_seconds() -> None:
    head = moving(*((t / 5, t % 7) for t in range(1000)))
    assert len(head._poses) < 40  # pyright: ignore[reportPrivateUsage]
    assert look(head, 197).sure is not None


# ---- what can't be said ----


def test_an_eye_that_was_never_measured_says_nothing() -> None:
    head = Head({Eye.LEFT: PLAIN[Eye.LEFT]})
    head.hear(pose(0))
    assert head.where(Eye.RIGHT, 1, SIZE, MIDDLE) is None
    assert head.where(Eye.LEFT, 1, SIZE, MIDDLE)


def test_nor_does_a_picture_of_another_size() -> None:
    head = Head(PLAIN)
    head.hear(pose(0))
    assert head.where(Eye.RIGHT, 1, (3840, 2160), MIDDLE) is None
