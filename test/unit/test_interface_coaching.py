"""He says how to hold the chart. The one who holds it faces him, and only listens."""

import asyncio
from collections.abc import AsyncIterator, Mapping

import numpy as np
import pytest
from interface_lens import LENSES, looked_at, turn

from robin.body.wire import (
    LONGEST,
    Eye,
    Said,
    Speak,
    SpeakEnd,
    Speaking,
    Voice,
    Wish,
    encode,
)
from robin.interface import chart
from robin.interface.chart import Seen, Taking
from robin.interface.coaching import AGAIN, AWAKE, TOO_LONG, Coach, Line, Mouth, tilt
from robin.interface.lens import Array
from robin.interface.lines import Made

TIP = {  # degrees round what's right, and round what's down, as he sees it
    Line.TOP: (25, 0),
    Line.BOTTOM: (-25, 0),
    Line.LEFT_SIDE: (0, 25),
    Line.RIGHT_SIDE: (0, -25),
}
FAR = {Eye.RIGHT: 400.0, Eye.LEFT: 1400.0}  # mm


class Person:
    """Holds the chart, and does as he says: more or less, and not at once."""

    def __init__(self, eye: Eye, seed: int = 0) -> None:
        self.eye, self.rng = eye, np.random.default_rng(seed)
        self.at = np.array([0.0, 0, FAR[eye]])  # his right, down and ahead
        self.askew = np.zeros(2)

    @property
    def held(self) -> tuple[Array, Array]:
        right, down, ahead = self.at / np.linalg.norm(self.at)
        facing = turn(np.array([0, np.arctan2(right, ahead), 0])) @ turn(
            np.array([-np.arcsin(down), 0, 0])
        )
        x, y = np.radians(self.askew)
        return facing @ turn(np.array([x, y, 0.0])), self.at

    def sees(self, seed: int = 0) -> Seen | None:
        return looked_at(LENSES[self.eye], *self.held, seed=seed)

    def does(self, line: Line) -> None:
        few, lots = self.rng.uniform(30, 100), self.rng.uniform(100, 250)
        # Their left is his right.
        ways = {
            Line.LEFT: (lots, 0),
            Line.LEFT_A_BIT: (few, 0),
            Line.RIGHT: (-lots, 0),
            Line.RIGHT_A_BIT: (-few, 0),
            Line.UP: (0, -lots),
            Line.UP_A_BIT: (0, -few),
            Line.DOWN: (0, lots),
            Line.DOWN_A_BIT: (0, few),
        }
        if line in ways:
            self.at[:2] += ways[line]
        elif line in TIP:
            self.askew = np.array(TIP[line]) * self.rng.uniform(0.7, 1.4)
        elif line is Line.OTHER:
            self.askew = self.rng.uniform(-30, 30, 2)
        elif line in (Line.CLOSER, Line.BACK):
            self.at *= 0.8 if line is Line.CLOSER else 1.3
        elif line in (Line.LOST, Line.START):  # so they hold it before him again
            self.at = np.array([0.0, 0, FAR[self.eye]])


# ---- which way ----


@pytest.mark.parametrize("line", TIP)
@pytest.mark.parametrize("eye", Eye)
def test_he_knows_which_edge_is_nearer_to_him(eye: Eye, line: Line) -> None:
    p = Person(eye)
    p.askew = np.array(TIP[line], float)
    how, middle = p.held
    half = chart.ACROSS * chart.SQUARE / 2
    ends = {  # of the chart, as its holder calls them, and how far each is from him
        Line.TOP: (0, -half),
        Line.BOTTOM: (0, half),
        Line.LEFT_SIDE: (half, 0),
        Line.RIGHT_SIDE: (-half, 0),
    }
    away = {k: np.linalg.norm(how @ (*v, 0) + middle) for k, v in ends.items()}
    assert min(away, key=lambda k: away[k]) is line
    seen = p.sees()
    assert seen and tilt(seen, eye)[1] is line


def test_it_does_not_matter_if_the_chart_is_upside_down() -> None:
    p = Person(Eye.RIGHT)
    p.askew = np.array(TIP[Line.TOP], float)
    how, middle = p.held
    seen = looked_at(LENSES[Eye.RIGHT], how @ turn(np.array([0, 0, np.pi])), middle)
    assert seen and tilt(seen, Eye.RIGHT)[1] is Line.TOP


def test_held_flat_towards_him_it_is_not_tilted() -> None:
    seen = Person(Eye.RIGHT).sees()
    assert seen and tilt(seen, Eye.RIGHT)[1] is None


@pytest.mark.parametrize(
    ("missing", "line"),
    [
        ((0, 1), Line.RIGHT),  # the left of his view is on their right
        ((4, 1), Line.LEFT),
        ((2, 0), Line.UP),
        ((2, 2), Line.DOWN),
    ],
)
def test_left_and_right_are_those_of_whoever_holds_it(
    missing: tuple[int, int], line: Line, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Taking, "missing", [missing])
    p = Person(Eye.RIGHT)
    p.at[2] = 600  # so that it's small, and in the middle only
    assert Coach(Eye.RIGHT, Taking(Eye.RIGHT)).look(p.sees(), False, 0) is line


# ---- all of it ----


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("eye", Eye)
def test_whoever_only_does_as_he_says_gets_there(eye: Eye, seed: int) -> None:
    p, taking = Person(eye, seed), Taking(eye)
    p.at = np.array([*p.rng.uniform(-300, 300, 2), p.rng.uniform(150, 3000)])
    coach, at, said = Coach(eye, taking), 0.0, 0
    while not taking.done:
        said += 1
        assert said < 150, taking.missing
        line = None
        for _ in range(3):  # they hold it for a moment, and he sees it a few times
            at += 1
            seen = p.sees()
            line = coach.look(seen, taking.offer(seen), at) or line
        if line:
            p.does(line)
    assert chart.fit(taking.kept, eye).error < 1


def test_he_says_when_he_cannot_see_it() -> None:
    p, taking = Person(Eye.RIGHT), Taking(Eye.RIGHT)
    coach = Coach(Eye.RIGHT, taking)
    assert coach.look(None, False, 100) is None  # it may only just have gone
    assert coach.look(None, False, 103) is Line.START
    seen = p.sees()
    assert not taking.offer(seen) and taking.offer(seen)
    assert coach.look(seen, True, 104) is Line.GOT
    assert coach.look(None, False, 105) is None
    assert coach.look(None, False, 107) is Line.LOST


def test_how_far_away_it_should_be_depends_on_the_eye() -> None:
    p = Person(Eye.LEFT)
    for mm, line in ((3000, Line.CLOSER), (700, Line.BACK)):
        p.at = np.array([0.0, 0, mm])
        seen = p.sees()
        assert Coach(Eye.LEFT, Taking(Eye.LEFT)).look(seen, False, 0) is line
        free = Coach(Eye.LEFT, Taking(Eye.LEFT), anywhere=True).look(seen, False, 0)
        assert free not in (Line.CLOSER, Line.BACK)


def test_the_second_one_in_each_part_should_be_tilted() -> None:
    p, taking = Person(Eye.RIGHT), Taking(Eye.RIGHT)
    coach, seen = Coach(Eye.RIGHT, taking), p.sees()
    assert seen and coach.look(seen, False, 0) is Line.STILL
    taking.kept = [seen]
    assert coach.look(seen, True, 1) is Line.GOT
    assert coach.look(seen, False, 2) is Line.TOP
    p.does(Line.TOP)
    assert coach.look(p.sees(), False, 3) is Line.STILL


def test_one_that_he_has_already_is_asked_for_in_another_way() -> None:
    p, taking = Person(Eye.RIGHT), Taking(Eye.RIGHT)
    p.askew = np.array(TIP[Line.TOP], float)
    seen = p.sees()
    assert seen
    taking.kept = [seen]
    assert Coach(Eye.RIGHT, taking).look(seen, False, 0) is Line.OTHER


# ---- his voice ----


class Told:
    def __init__(self) -> None:
        self.said: list[Wish] = []
        self.printed: list[str] = []
        self.after: list[object] = []

    def say(self, m: Wish) -> None:
        self.said.append(m)

    @property
    def lines(self) -> int:
        return sum(isinstance(m, Speak) for m in self.said)

    async def __aiter__(self) -> AsyncIterator[object]:
        for e in self.after:
            yield e


def made(sound: bytes = b"\0" * 100_000) -> Mapping[Line, Made]:
    return {x: Made(x.value, False, sound) for x in Line}


def test_each_line_is_printed_and_said_in_pieces_that_he_takes() -> None:
    body = Told()
    Mouth(body, made(bytes(range(250)) * 400), body.printed.append).say(Line.GOT, 0)
    first, *pieces, last = body.said
    assert first == Speak(1, None, False) and last == SpeakEnd()
    voices = [m for m in pieces if isinstance(m, Voice)]
    assert b"".join(v.data for v in voices) == bytes(range(250)) * 400
    assert all(len(encode(m)) < LONGEST for m in body.said)
    assert body.printed == ["Got it."]


def test_without_his_voice_it_is_only_printed() -> None:
    body = Told()
    Mouth(body, {}, body.printed.append).guide(Line.UP, 0)
    assert body.printed == ["Higher."] and not body.said


def test_he_says_nothing_more_until_he_has_said_it() -> None:
    body = Told()
    mouth = Mouth(body, made(), body.printed.append)
    mouth.guide(Line.UP, 0)
    mouth.guide(Line.LEFT, 1)
    mouth.hear(Speaking(1, Said.STARTED, 0, None))
    mouth.guide(Line.LEFT, 2)
    assert body.lines == 1
    mouth.hear(Speaking(1, Said.ENDED, 1, None))
    mouth.guide(Line.LEFT, 3)
    assert body.printed == ["Higher.", "To your left."]
    mouth.guide(Line.UP, 3 + TOO_LONG)  # he never said that it was over
    assert body.lines == 3


def test_that_he_got_one_is_worth_waiting_for_but_only_once() -> None:
    body = Told()
    mouth = Mouth(body, made(), body.printed.append)
    mouth.guide(Line.UP, 0)
    mouth.guide(Line.GOT, 0.1)
    mouth.guide(Line.GOT, 0.2)
    assert body.printed == ["Higher.", "Got it."]


def test_he_does_not_go_on_about_it() -> None:
    body = Told()
    mouth = Mouth(body, {}, body.printed.append)
    for t in (0, 1, 2, AGAIN - 0.1):
        mouth.guide(Line.UP, t)
    assert body.lines == 0 and len(body.printed) == 1
    mouth.guide(Line.UP, AGAIN)
    assert len(body.printed) == 2


def test_he_asks_for_a_word_before_he_would_fall_asleep() -> None:
    body = Told()
    mouth = Mouth(body, made(b""), body.printed.append)
    for t in range(60):
        mouth.guide(None, t)
        mouth.hear(Speaking(1, Said.ENDED, 1, None))
    assert body.printed == [Line.TALK.value] and AWAKE < 50


def test_he_finishes_what_he_is_saying() -> None:
    body = Told()
    mouth = Mouth(body, made(), body.printed.append)
    mouth.say(Line.DONE, 0)
    body.after = ["something else", Speaking(1, Said.ENDED, 1, None), "too far"]
    asyncio.run(mouth.finish(body))
    assert not mouth.speaking


def test_none_of_his_lines_would_wake_him_or_has_a_figure_in_it() -> None:
    for line in Line:
        assert "robin" not in line.value.lower()
        assert not any(c.isdigit() for c in line.value)
