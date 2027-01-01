"""A still is made small enough for Claude before the mind gets it."""

from io import BytesIO

import pytest
from PIL import Image

from robin.interface.stills import TO_READ, USUAL, fitting, shrink, size, tokens


def picture(width: int, height: int) -> bytes:
    out = BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "where it was taken"
    image = Image.linear_gradient("L").resize((width, height)).convert("RGB")
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


@pytest.mark.parametrize("size", [(4608, 2592), (2592, 4608), (3280, 2464), (3000, 90)])
@pytest.mark.parametrize("most", [USUAL, TO_READ])
def test_it_fits_and_wastes_little(
    size: tuple[int, int], most: tuple[int, int]
) -> None:
    w, h = fitting(*size, most)
    assert max(w, h) <= most[0] and tokens(w, h) <= most[1]
    assert w / h == pytest.approx(size[0] / size[1], rel=0.02)
    assert max(w, h) == most[0] or tokens(w, h) > 0.9 * most[1]


def test_a_small_one_is_left_as_it_is() -> None:
    assert fitting(640, 480, USUAL) == (640, 480)


def test_its_larger_if_theres_something_to_read() -> None:
    sizes = [
        Image.open(BytesIO(shrink(picture(4608, 2592), x))).size for x in (False, True)
    ]
    assert sizes[0][0] < 1500 and sizes[1][0] == 2576


def test_nothing_the_camera_wrote_beside_it_is_passed_on() -> None:
    assert b"where it was taken" in picture(64, 48)
    small = shrink(picture(64, 48), False)
    assert b"where it was taken" not in small
    assert not Image.open(BytesIO(small)).getexif()


def test_one_that_isnt_whole_is_an_error() -> None:
    with pytest.raises(OSError):
        shrink(picture(640, 480)[:900], False)


def test_how_large_one_is() -> None:
    assert size(picture(64, 48)) == (64, 48)
    assert size(b"a still") is None
