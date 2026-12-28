"""The lens of one of his eyes, and measuring it with a chart."""

import asyncio
import json
import stat
import time
from collections import deque
from collections.abc import AsyncIterator, Iterable, Iterator
from dataclasses import replace
from itertools import islice
from pathlib import Path

import cv2
import numpy as np
import pytest
from interface_lens import LENSES, SIZE, Camera, held_about, looked_at, there, turn

from robin.body.gate import Picture
from robin.body.mac import Event
from robin.body.wire import (
    Asleep,
    Eye,
    Eyes,
    Pose,
    Said,
    Sleep,
    Speak,
    SpeakEnd,
    Speaking,
    Stay,
    Three,
    Voice,
    Wish,
    Woken,
)
from robin.interface import chart, lens, measure_lens
from robin.interface.chart import Seen, Taking
from robin.interface.coaching import Line
from robin.interface.lens import BadLens, Lens
from robin.interface.lines import Made
from robin.interface.measure_lens import Refused

RIGHT, LEFT = LENSES[Eye.RIGHT], LENSES[Eye.LEFT]


def looks(eye: Eye, count: int, seed: int = 1) -> list[Seen]:
    far = (250, 500) if eye is Eye.RIGHT else (600, 1200)
    one = LENSES[eye]
    held = islice(held_about(one, seed, *far), count)
    return [s for i, h in enumerate(held) if (s := looked_at(one, *h, seed=i))]


# ---- which way a place in the picture looks ----


@pytest.mark.parametrize("one", [RIGHT, LEFT], ids=["right", "left"])
def test_a_ray_goes_back_to_where_it_came_from(one: Lens) -> None:
    x, y = np.meshgrid(np.linspace(0, SIZE[0], 25), np.linspace(0, SIZE[1], 15))
    spots = np.stack([x.ravel(), y.ravel()], axis=1)
    rays = one.rays(spots)
    assert np.linalg.norm(rays, axis=1) == pytest.approx(1)
    back = there(one, np.stack([-rays[:, 1], -rays[:, 2], rays[:, 0]], axis=1))
    assert np.abs(back - spots).max() < 0.05


def test_the_middle_looks_straight_ahead() -> None:
    for one in (RIGHT, LEFT):
        assert one.rays([one.middle])[0] == pytest.approx([1, 0, 0])


def test_a_strongly_curved_lens_taken_as_flat_would_be_far_out() -> None:
    flat = replace(RIGHT, curved=False, bend=(0,) * 5)
    assert chart.apart(RIGHT, flat)[1] > 10


# ---- the file ----


def test_a_lens_is_written_down_and_read_again(tmp_path: Path) -> None:
    path = lens.file(tmp_path, "robin-1", Eye.RIGHT)
    measure_lens.save(path, RIGHT)
    assert lens.load(tmp_path, "robin-1") == {Eye.RIGHT: RIGHT}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert lens.load(tmp_path, "robin-2") == {}  # another robin has other eyes


@pytest.mark.parametrize(
    "change",
    [
        {"bend": [0, 0, 0]},
        {"focal": [0, 800]},
        {"focal": ["x", 800]},
        {"middle": [1]},
        {"curved": "yes"},
        {"size": [float("nan"), 1]},
        {"more": 1},
    ],
    ids=str,
)
def test_a_damaged_file_is_refused(tmp_path: Path, change: dict[str, object]) -> None:
    path = lens.file(tmp_path, "robin-1", Eye.RIGHT)
    measure_lens.save(path, RIGHT)
    path.write_text(json.dumps(json.loads(path.read_text()) | change))
    with pytest.raises(BadLens, match="Measure that eye again"):
        lens.load(tmp_path, "robin-1")


# ---- the chart ----


def test_the_chart_is_a4_and_its_squares_are_their_size() -> None:
    page = chart.draw(254)  # 10 pixels for a mm
    assert page.shape == (2100, 2970)
    found = chart.find(page)
    assert found and len(found.ids) == 28
    first, second = found.spots[:2]
    assert second - first == pytest.approx([350, 0], abs=1)


def test_part_of_the_chart_says_which_part_it_is() -> None:
    page = chart.draw(100)
    whole, part = chart.find(page), chart.find(page[:, 500:])
    assert whole and part and chart.FEWEST <= len(part.ids) < 28
    at = {i: s for i, s in zip(whole.ids.tolist(), whole.spots, strict=True)}
    for i, spot in zip(part.ids.tolist(), part.spots, strict=True):
        assert spot + (500, 0) == pytest.approx(at[i], abs=0.5)


def test_nothing_is_found_where_there_is_no_chart() -> None:
    noise = np.random.default_rng(1).integers(0, 255, (540, 960), np.uint8)
    assert chart.find(noise) is None
    assert chart.find(chart.read(b"not a picture")) is None


# ---- choosing the pictures ----


def test_a_picture_counts_once_the_chart_is_still() -> None:
    a, b, *_ = looks(Eye.RIGHT, 5)
    taking = Taking(Eye.RIGHT)
    assert not taking.offer(a)
    assert not taking.offer(b)  # it moved
    assert not taking.offer(None)
    assert not taking.offer(b)  # it had gone in between
    assert taking.offer(b)


def test_the_same_one_does_not_count_twice() -> None:
    a = looks(Eye.RIGHT, 1)[0]
    taking = Taking(Eye.RIGHT)
    assert [taking.offer(a) for _ in range(4)] == [False, True, False, False]


@pytest.mark.parametrize("eye", Eye)
def test_the_same_place_counts_again_if_it_is_tilted(eye: Eye) -> None:
    """That hardly moves its corners, and it's what says most about a lens."""
    middle = np.array([0, 0, 400.0 if eye is Eye.RIGHT else 1400.0])
    taking = Taking(eye)
    for x in (0, 25, -25):
        a = looked_at(LENSES[eye], turn(np.radians([x, 0.0, 0])), middle)
        assert sum(taking.offer(a) for _ in range(3)) == 1


def test_it_says_which_parts_of_the_view_have_none_yet() -> None:
    taking = Taking(Eye.RIGHT)
    taking.kept = [
        s
        for s in looks(Eye.RIGHT, 45)
        if (s.spots[:, 0] < SIZE[0] * 0.75).all()  # never to the far right
    ]
    assert len(taking.kept) >= chart.ENOUGH
    assert (4, 1) in taking.missing and (0, 1) not in taking.missing
    assert not taking.done
    taking.kept = looks(Eye.RIGHT, 40)
    assert not taking.missing and taking.done


# ---- the lens that comes of it ----


@pytest.mark.parametrize("eye", Eye)
def test_a_few_bad_pictures_are_left_out(eye: Eye) -> None:
    good = looks(eye, 30)
    held = islice(held_about(LENSES[eye], 9, 400, 600), 3)
    bad = [looked_at(LENSES[eye], *h, off=12) for h in held]  # smeared, say
    found = chart.fit([*good, *(b for b in bad if b)], eye)
    near, edge = chart.apart(found, LENSES[eye])
    assert near < 0.3 and edge < 1


def test_its_error_shows_when_there_was_too_little_to_go_on() -> None:
    """A chart that's far away and never askew says little about a lens."""
    one, flat = LEFT, turn(np.array([0.02, 0.03, 0]))
    ways = [np.array([x, y, 2500.0]) for x in (-600, 0, 600) for y in (-250, 250)]
    few = [s for i, w in enumerate(ways) if (s := looked_at(one, flat, w, seed=i))]
    assert chart.fit(few, Eye.LEFT).error > measure_lens.GOOD
    assert chart.fit(looks(Eye.LEFT, 30), Eye.LEFT).error < measure_lens.GOOD


# ---- the command, with a pretend body ----


class Pretend:
    """He's asked for his eye, and shows what it sees."""

    def __init__(self, eye: Eye, sees: Iterable[Event]) -> None:
        self.eye, self.sees = eye, sees
        self.said: list[Wish] = []

    def say(self, m: Wish) -> None:
        self.said.append(m)

    async def __aiter__(self) -> AsyncIterator[Event]:
        yield Woken(None, 1)
        assert Eyes(self.eye) in self.said and self.said[0] == Stay(30)
        for e in self.sees:
            yield e


def _twice(jpeg: bytes, eye: Eye) -> Iterator[Picture]:
    yield Picture(jpeg, 1, eye)
    yield Picture(jpeg, 1.1, eye)


def filmed(eye: Eye, seed: int = 1) -> Iterator[Picture]:
    """Somebody holds the chart still, here and there."""
    camera = Camera(LENSES[eye])
    far = (250, 500) if eye is Eye.RIGHT else (900, 1500)
    for i, held in enumerate(islice(held_about(camera.lens, seed, *far), 45)):
        _, jpeg = cv2.imencode(".jpg", camera.picture(*held, seed=i))
        yield from _twice(jpeg.tobytes(), eye)


def work(body: Pretend, folder: Path, how: str = "") -> list[str]:
    told: list[str] = []
    asyncio.run(
        measure_lens.work(body, "robin-1", body.eye, how, folder, told.append, {})
    )
    return told


@pytest.mark.parametrize("eye", Eye)
def test_from_pictures_of_the_chart_it_finds_the_lens_that_took_them(
    eye: Eye, tmp_path: Path
) -> None:
    body = Pretend(eye, filmed(eye))
    told = work(body, tmp_path)
    found = lens.load(tmp_path, "robin-1")[eye]
    near, edge = chart.apart(found, LENSES[eye])
    assert near < 0.7 and edge < 1.5  # of the 1 and 3 degrees that the order allows
    assert found.error <= measure_lens.GOOD
    assert body.said[-2:] == [Eyes(None), Sleep()]  # his eye closes afterwards
    assert any("Still missing, as you face him" in x for x in told) and told[
        -1
    ].startswith("Done.")


def test_he_says_how_and_that_it_is_done_before_he_sleeps(tmp_path: Path) -> None:
    """Out loud. The rest of what he says is in test_interface_coaching.py."""

    slept: dict[int, bool] = {}  # already, when he had said that line to its end?

    class Speaks(Pretend):
        async def __aiter__(self) -> AsyncIterator[Event]:
            async for e in super().__aiter__():
                yield e
                slept.setdefault(self.lines, Sleep() in self.said)
                yield Speaking(self.lines, Said.ENDED, 1, None)

        @property
        def lines(self) -> int:
            return sum(isinstance(m, Speak) for m in self.said)

    sound = {x: Made(x.value, False, x.value.encode()) for x in Line}
    body = Speaks(Eye.RIGHT, filmed(Eye.RIGHT))
    told: list[str] = []
    doing = measure_lens.work(
        body, "robin-1", Eye.RIGHT, "", tmp_path, told.append, sound
    )
    asyncio.run(doing)
    said = [Line(m.data.decode()) for m in body.said if isinstance(m, Voice)]
    assert {Line.GOT, Line.HALF, Line.THINK} < {*said} and said[-1] is Line.DONE
    at = [i for i, m in enumerate(body.said) if isinstance(m, SpeakEnd)][-1]
    assert body.said[at + 1 :] == [Eyes(None), Sleep()]
    assert slept[body.lines] is False


def test_his_map_is_as_the_one_who_faces_him_sees_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Taking, "missing", [(0, 0)])  # the top left of his view
    row = measure_lens._map(Taking(Eye.RIGHT)).splitlines()[1]  # pyright: ignore[reportPrivateUsage]
    assert row.split() == ["#", "#", "#", "#", "."]


def test_when_he_goes_away_nothing_is_changed(tmp_path: Path) -> None:
    measure_lens.save(lens.file(tmp_path, "robin-1", Eye.RIGHT), RIGHT)
    body = Pretend(Eye.RIGHT, islice(filmed(Eye.RIGHT), 6))
    with pytest.raises(Refused, match="nothing was changed"):
        work(body, tmp_path)
    assert lens.load(tmp_path, "robin-1") == {Eye.RIGHT: RIGHT}
    assert body.said[-2:] == [Eyes(None), Sleep()]


def test_pictures_that_do_not_agree_make_no_lens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    every = deque(looks(Eye.RIGHT, 60))
    bad = [replace(s, spots=s.spots * (1, 1 + i % 5 / 20)) for i, s in enumerate(every)]
    left = iter([s for b in bad for s in (b, b)])

    def find(_: chart.Image) -> Seen:
        return next(left)

    monkeypatch.setattr(chart, "find", find)
    sees = [Picture(b"?", 1, Eye.RIGHT)] * 2 * len(bad)
    with pytest.raises(Refused, match="don't agree"):
        work(Pretend(Eye.RIGHT, sees), tmp_path)
    assert lens.load(tmp_path, "robin-1") == {}


def test_he_still_hears_from_here_while_it_is_worked_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """He hangs up after 1.5 s without a word, and a lens can take longer."""
    beats: list[int] = []

    def slow(kept: list[Seen], eye: Eye) -> Lens:
        before = len(beats)
        time.sleep(0.2)
        assert len(beats) > before
        return LENSES[eye]

    async def both() -> None:
        async def beat() -> None:
            while True:
                beats.append(1)
                await asyncio.sleep(0.01)

        ticking = asyncio.create_task(beat())
        body = Pretend(Eye.RIGHT, sees)
        await measure_lens.work(
            body, "robin-1", Eye.RIGHT, "", tmp_path, told.append, {}
        )
        ticking.cancel()

    def find(_: chart.Image) -> Seen:
        return next(every)

    told: list[str] = []
    every = iter([s for one in looks(Eye.RIGHT, 45) for s in (one, one)])
    sees = [Picture(b"?", 1, Eye.RIGHT)] * 90
    monkeypatch.setattr(chart, "find", find)
    monkeypatch.setattr(chart, "fit", slow)
    asyncio.run(both())


def test_what_the_other_eye_sees_does_not_count(tmp_path: Path) -> None:
    pictures = [p for p in islice(filmed(Eye.RIGHT), 4)]
    body = Pretend(Eye.LEFT, pictures)
    told: list[str] = []
    with pytest.raises(Refused):
        asyncio.run(
            measure_lens.work(body, "robin-1", Eye.LEFT, "", tmp_path, told.append, {})
        )
    assert not any("pictures" in x for x in told)


def test_when_he_falls_asleep_it_says_so(tmp_path: Path) -> None:
    told: list[str] = []
    body = Pretend(Eye.RIGHT, [Asleep("quiet")])
    with pytest.raises(Refused):
        asyncio.run(
            measure_lens.work(body, "robin-1", Eye.RIGHT, "", tmp_path, told.append, {})
        )
    assert any("fallen asleep" in x for x in told)


def turned_by_hand(built: float) -> Iterator[Event]:
    """The chart stays, and his head is turned. `built`: how many degrees further up his
    eye looks than it was drawn."""
    from robin.interface.where import EYES, rotation, turned

    camera = Camera(LEFT)
    chart_at = np.array([1000.0, 60, 250])  # from his neck, and it faces him
    facing = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]])  # right, down, ahead: ours
    ways: list[Three] = [
        *((0, 0, 0), (9, 0, 0), (-9, 0, 0), (0, 0, 12), (0, 0, -12)),
        *((0, 12, 0), (0, -12, 0), (9, 0, 12), (-9, 0, -12)),
    ]
    for i, angle in enumerate(ways):
        head = turned(angle)
        eye = head @ np.array(EYES[Eye.LEFT])
        sees = head @ rotation(10 + built, 0, 2) @ facing  # its right, down and ahead
        how, middle = sees.T @ facing, sees.T @ (chart_at - eye)
        _, jpeg = cv2.imencode(".jpg", camera.picture(how, middle))
        # While a hand is on it, what it says isn't where it is: now one way, now the
        # other.
        nod, tilt, turning = angle
        by_hand = nod, tilt, turning + (5 if i % 2 else -5)
        yield Pose(0, by_hand, ("limp", "limp", "limp"), False, True)
        yield from _twice(jpeg.tobytes(), Eye.LEFT)
        yield Pose(0, angle, ("holding", "holding", "holding"), False, False)
        yield from _twice(jpeg.tobytes(), Eye.LEFT)


@pytest.mark.parametrize(("built", "least", "most"), [(0, 0, 0.3), (6, 0.8, 9)])
def test_a_head_that_was_not_built_as_drawn_shows(
    built: float, least: float, most: float, tmp_path: Path
) -> None:
    measure_lens.save(lens.file(tmp_path, "robin-1", Eye.LEFT), LEFT)
    said = work(Pretend(Eye.LEFT, turned_by_hand(built)), tmp_path, "head")[-1]
    assert said.startswith("Over 8 looks")
    assert least <= float(said.split(" by ")[1].split()[0]) <= most


def test_how_far_out_it_is_at_another_distance(tmp_path: Path) -> None:
    path = lens.file(tmp_path, "robin-1", Eye.RIGHT)
    fx, fy = RIGHT.focal
    other = replace(RIGHT, focal=(fx * 1.05, fy * 1.05))  # it focused elsewhere
    measure_lens.save(path, other)
    before = path.read_text()
    said = work(Pretend(Eye.RIGHT, filmed(Eye.RIGHT)), tmp_path, "compare")[-1]
    assert "3." in said.split("middle,")[1]  # 5% of 62 degrees
    assert path.read_text() == before


@pytest.mark.parametrize("how", ["compare", "head"])
def test_an_eye_has_to_be_measured_first(how: str, tmp_path: Path) -> None:
    with pytest.raises(Refused, match="hasn't been measured"):
        work(Pretend(Eye.LEFT, []), tmp_path, how)


def test_the_chart_can_be_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    measure_lens.main(["--chart", str(tmp_path / "chart.pdf")])
    assert (tmp_path / "chart.pdf").read_bytes().startswith(b"%PDF")
    assert "real size" in capsys.readouterr().out
