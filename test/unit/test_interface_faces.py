"""Whose face it is, and who he's allowed to know. All of the numbers and pictures here
are made up: there's no real face in this repository."""

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw

from robin.interface import enrol
from robin.interface.enrol import MOST, Refused, add, learn, remove
from robin.interface.faces import (
    AHEAD,
    LIKE,
    NOBODY,
    SURE,
    Known,
    Numbers,
    Whose,
    load,
    place,
)
from robin.interface.faces_models import SPOTS, Box, Face, read, shared, straight
from robin.interface.trials import faces as trial, faces_far


def person(which: int, n: int = 1, spread: float = 0.5, seed: int = 0) -> Numbers:
    """n pictures of somebody. Two people are nothing alike."""
    middle = np.zeros(512)
    middle[which] = 1
    noise = np.random.default_rng([which, seed]).normal(size=(n, 512))
    each = middle + spread * noise / np.linalg.norm(noise, axis=1, keepdims=True)
    each /= np.linalg.norm(each, axis=1, keepdims=True)
    return each.astype(np.float32)


def like(a: float, b: float) -> Numbers:
    """A face that's this much like person 0, and that much like person 1."""
    x = np.zeros(512, np.float32)
    x[0], x[1], x[2] = a, b, math.sqrt(1 - a * a - b * b)
    return x


TWO = Known({"marigold": person(0, spread=0), "bertram": person(1, spread=0)})


def test_somebody_he_knows() -> None:
    known = Known({"marigold": person(0, 20), "bertram": person(1, 20)})
    assert known.whose(person(0, seed=9)[0]) == Whose("marigold", SURE)
    assert known.whose(person(1, seed=9)[0]) == Whose("bertram", SURE)


def test_somebody_he_doesnt_know() -> None:
    assert TWO.whose(person(7)[0]) == NOBODY
    assert Known({}).whose(person(0)[0]) == NOBODY


def test_it_has_to_be_enough_like_them_and_clearly_less_like_anybody_else() -> None:
    assert TWO.whose(like(LIKE + 0.01, 0)).person == "marigold"
    assert TWO.whose(like(LIKE - 0.01, 0)) == NOBODY
    assert TWO.whose(like(0.6, 0.6 - AHEAD - 0.01)).person == "marigold"
    assert TWO.whose(like(0.6, 0.6 - AHEAD + 0.01)) == NOBODY


def test_numbers_that_arent_any_are_nobodys() -> None:
    one = Known({"marigold": person(0, spread=0)})
    for known in (one, TWO):
        assert known.whose(np.full(512, np.nan, np.float32)) == NOBODY


def test_a_name_isnt_shown_by_accident() -> None:
    assert "marigold" not in repr(Whose("marigold", SURE))
    box = Box(0, 0, 1, 1)
    assert "0.123" not in repr(Face(box, np.full(512, 0.123, np.float32)))


# ---- enrolling, and forgetting ----


class Pretend:
    """Finds what each picture's size stands for."""

    def __init__(self, *each: list[Face]) -> None:
        self.each = each

    def __call__(self, picture: Image.Image) -> list[Face]:
        return self.each[picture.width - 1]


def face(numbers: Numbers, size: float = 100) -> Face:
    return Face(Box(0, 0, size, size), numbers)


def photos(folder: Path, n: int) -> list[Path]:
    folder.mkdir(exist_ok=True)
    files = [folder / f"{i:03}.png" for i in range(n)]
    for i, p in enumerate(files):
        Image.new("RGB", (i + 1, 1)).save(p)
    return files


def test_only_clear_pictures_of_them_alone_are_learnt_from(tmp_path: Path) -> None:
    me = person(0, 12)
    each = [[face(x)] for x in me]
    each += [[], [face(me[0]), face(me[1])], [face(me[0], 59)], [face(person(5)[0])]]
    files = photos(tmp_path, len(each))
    files.append(tmp_path / "notes.txt")
    files[-1].write_text("not a picture")
    numbers, why = learn(files, Pretend(*each))
    assert np.array_equal(numbers, me)
    assert sorted(why.values()) == [1, 1, 1, 2]


def test_too_few_photos_are_refused_and_no_more_than_enough_are_kept(
    tmp_path: Path,
) -> None:
    few = [[face(x)] for x in person(0, 9)]
    with pytest.raises(Refused):
        learn(photos(tmp_path, len(few)), Pretend(*few))
    many = [[face(x)] for x in person(0, MOST + 5)]
    assert len(learn(photos(tmp_path, len(many)), Pretend(*many))[0]) == MOST


def test_only_its_owner_can_read_them(tmp_path: Path) -> None:
    add(tmp_path / "known", "marigold", person(0, 10))
    (file,) = tmp_path.rglob("*.npy")
    assert file.stat().st_mode & 0o777 == 0o600
    assert file.parent.stat().st_mode & 0o777 == 0o700


def test_removing_somebody_leaves_nothing_of_them(tmp_path: Path) -> None:
    add(tmp_path, "bertram", person(1, 10))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    mine = person(0, 10)
    add(tmp_path, "marigold", mine)
    add(tmp_path, "marigold", person(0, 10, seed=2))  # and again, a year later
    assert load(tmp_path).whose(mine[0]).person == "marigold"
    remove(tmp_path, "marigold")
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert load(tmp_path).whose(mine[0]) == NOBODY
    with pytest.raises(Refused):
        remove(tmp_path, "marigold")


def test_nor_of_an_older_model(tmp_path: Path) -> None:
    add(tmp_path, "marigold", person(0, 10))
    place(tmp_path).rename(tmp_path / "another")
    remove(tmp_path, "marigold")
    assert not [x for x in tmp_path.rglob("*") if x.is_file()]


@pytest.mark.parametrize("bad", ["../marigold", "a/b", "", ".", "Marigold", "a\n"])
def test_an_id_cant_be_a_way_to_another_file(tmp_path: Path, bad: str) -> None:
    for do in (lambda: add(tmp_path, bad, person(0)), lambda: remove(tmp_path, bad)):
        with pytest.raises(Refused):
            do()
    assert not [*tmp_path.rglob("*.npy")]


def test_from_the_terminal(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    here, known = tmp_path / "photos", tmp_path / "known"
    each = [[face(x)] for x in person(0, 11)]
    photos(here, 11)
    enrol.main(["--add", "marigold", str(here)], known, lambda: Pretend(*each))
    assert "from 11 photos" in capsys.readouterr().out
    enrol.main([], known)
    assert capsys.readouterr().out == "marigold\n"
    enrol.main(["--remove", "marigold"], known)
    assert "Time Machine" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        enrol.main(["--remove", "marigold"], known)
    with pytest.raises(SystemExit):
        enrol.main(["--add", "x", str(tmp_path / "nowhere")], known, lambda: Pretend())


# ---- what the models are given, and what they say ----


def yunet(step: int, wide: int, high: int) -> dict[str, Any]:
    n = wide * high
    shapes = {"cls": 1, "obj": 1, "bbox": 4, "kps": 10}
    return {f"{k}_{step}": np.zeros((1, n, v)) for k, v in shapes.items()}


def test_a_face_is_where_the_grid_says() -> None:
    out = yunet(8, 10, 5)
    for at, sure in ((23, 0.9), (24, 0.8), (40, 0.5)):  # the last isn't sure enough
        out["cls_8"][0, at] = out["obj_8"][0, at] = sure
        out["bbox_8"][0, at] = [0.5, 0.5, math.log(4), math.log(4)]
        out["kps_8"][0, at] = 1
    (found,) = read(out, {8: 10})  # and the second is the same face
    assert found.sure == pytest.approx(0.9)
    b = found.box
    assert (b.left, b.top, b.width, b.height) == pytest.approx((12, 4, 32, 32))
    assert found.spots == pytest.approx(np.tile([32, 24], (5, 1)))


def test_how_much_two_boxes_share() -> None:
    a = Box(0, 0, 10, 10)
    assert shared(a, a) == 1 and shared(a, Box(20, 0, 10, 10)) == 0
    assert shared(a, Box(5, 0, 10, 10)) == pytest.approx(1 / 3)


@pytest.mark.parametrize("scale", [1.0, 5.0])
@pytest.mark.parametrize("angle", [0, 30, -100])
def test_a_face_is_put_straight(angle: float, scale: float) -> None:
    a = math.radians(angle)
    turn = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    spots = (SPOTS - 56) @ turn.T * scale + 500
    picture = Image.new("RGB", (1000, 1000))
    r = 3 * scale
    for x, y in spots:
        ImageDraw.Draw(picture).ellipse((x - r, y - r, x + r, y + r), "white")
    out = straight(picture, spots)
    assert out.shape == (112, 112, 3)
    for x, y in SPOTS:
        assert out[round(y), round(x)].min() > 200
    assert out.mean() < 15  # and there's nothing else


# ---- the trial ----


def household(folder: Path, strangers: int, wrong: int) -> None:
    """A year of pictures of three people, with the numbers already made. One in
    `wrong` of a child's looks like an adult."""
    pictures: list[dict[str, Any]] = []
    numbers: list[Numbers] = []
    for i, who in enumerate(["marigold", "bertram", "tuppence", ""]):
        n = strangers if not who else 110
        each = person(i if who else 9, n, seed=i)
        if who == "tuppence" and wrong:
            each[::wrong] = person(0, len(each[::wrong]), seed=i)
        for j, x in enumerate(each):
            day = f"2026-{j % 12 + 1:02}-{j % 28 + 1:02}T10:00:00"
            f = {"left": 0, "top": 0, "width": 90, "height": 90, "kind": "person"}
            faces = [f | {"name": who or None}]
            pictures.append({"file": "", "taken": day, "width": 1, "faces": faces})
            numbers.append(x)
    (folder / "faces.json").write_text(json.dumps(pictures))
    which = np.array([(i, 0) for i in range(len(pictures))])
    np.savez(folder / trial.CACHE, which=which, numbers=np.stack(numbers), missed=2)


@pytest.mark.parametrize("wrong", [0, 12])
def test_the_trial_says_if_hes_good_enough_and_names_nobody(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], wrong: int
) -> None:
    household(tmp_path, 120, wrong)
    trial.main([str(tmp_path), "--child", "tuppence"])
    said = capsys.readouterr().out
    assert ("He's good enough" in said) is (wrong == 0)
    assert ("taken for an adult: 0 of" in said) is (wrong == 0)
    assert "2 more that he didn't find" in said
    assert "0.00% of 120" in said and "Somebody of 3," in said
    for who in ("marigold", "bertram", "tuppence"):
        assert who not in said


@pytest.mark.parametrize("dim", [False, True])
@pytest.mark.parametrize("left", [0, 700, 1700])
def test_a_shrunk_face_is_as_wide_as_asked_and_where_its_said_to_be(
    left: int, dim: bool
) -> None:
    whole, box = Image.new("RGB", (2000, 1500), "black"), Box(left, 600, 300, 300)
    ImageDraw.Draw(whole).rectangle((left, 600, left + 299, 899), "white")
    video, at = faces_far.shrunk(whole, box, 60, dim)
    assert video.size == faces_far.VIDEO and at.width == pytest.approx(60)
    seen = np.asarray(video.convert("L")) > 150
    across, down = np.flatnonzero(seen.any(0)), np.flatnonzero(seen.any(1))
    assert across[0] == pytest.approx(at.left, abs=2)
    assert across[-1] == pytest.approx(at.left + 60, abs=2)
    assert down[0] == pytest.approx(at.top, abs=2)
