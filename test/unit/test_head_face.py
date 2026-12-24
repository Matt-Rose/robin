"""What people see. Judged by the colours the lights were sent, never by the board's
own report, except where the report is what's being tested."""

import random
from collections.abc import Sequence

import pytest
from head_sim import Pi, cfg

from robin.head_link import DARK, Command, Rgb, Show, Sign

EARS, EYES, LEFT, RIGHT = Sign.EARS, Sign.EYES, Sign.STILL_LEFT, Sign.STILL_RIGHT
BLUE, GOLD, OFF = (0, 0, 60), (40, 28, 0), (0, 0, 0)
LEAST = 8 * sum(GOLD)
SETTLE = 60  # ms from sending a command to the lights showing it, at most


def picture(
    right: Sequence[Rgb] = (OFF,) * 8,
    left: Sequence[Rgb] = (OFF,) * 8,
    mouth: Sequence[Rgb] = (OFF,) * 8,
) -> list[Rgb]:
    return [*right, *left, *mouth]


def both(ring: Sequence[Rgb], mouth: Sequence[Rgb] = (OFF,) * 8) -> list[Rgb]:
    return picture(ring, ring, mouth)


def light(lights: Sequence[Rgb]) -> int:
    return sum(sum(x) for x in lights)


def is_white(ring: Sequence[Rgb], level: int) -> bool:
    return all(x == (level,) * 3 for x in ring)


def anything(rnd: random.Random) -> list[Rgb]:
    """Pictures of the kinds most likely to break a rule."""
    top = rnd.choice([0, 3, 40, 255, 255])
    crowd = rnd.choice([0.1, 0.5, 1.0])
    grey = rnd.random() < 0.3

    def one() -> Rgb:
        if rnd.random() > crowd:
            return OFF
        a, b, c = (rnd.randint(0, top) for _ in range(3))
        return (a, a, a) if grey else (a, b, c)

    return [one() for _ in range(24)]


def test_no_picture_hides_dims_or_fakes_a_sign() -> None:
    rnd = random.Random(1)
    pi = Pi()
    for _ in range(1500):
        signs = Sign(rnd.randrange(4))
        lights = pi.show(Command(signs=signs, lights=anything(rnd)), SETTLE)
        ends = [lights[16], lights[23]]
        assert ends == ([BLUE] * 2 if EARS in signs else [OFF] * 2)
        assert light(lights) <= cfg("most_light")
        if EYES not in signs:
            assert light(lights[:16]) == 0
        for r, g, b in lights[:16]:
            assert min(r, g, b) <= max(r, g, b) // 2, "could be taken for a still"


def test_no_picture_keeps_an_open_eye_dark() -> None:
    rnd = random.Random(2)
    pi = Pi()
    pi.show(Command(signs=EYES, lights=both([GOLD] * 8)), 2000)
    for eye in (0, 8):
        dark: list[bool] = []
        for _ in range(400):
            wanted = both([OFF] * 8) if rnd.random() < 0.7 else anything(rnd)
            c = Command(signs=EYES, lights=wanted)
            seen = pi.watch(c, rnd.choice([40, 80, 200]))
            dark += [light(x[eye : eye + 8]) < LEAST for x in seen]
        run = longest = 0
        for d in dark:
            run = run + 1 if d else 0
            longest = max(longest, run)
        assert 0 < longest * 10 <= cfg("blink")
        in_a_second = max(sum(dark[i : i + 100]) for i in range(len(dark)))
        assert in_a_second * 10 <= 360


def test_eyes_open_lit_even_if_the_picture_is_black() -> None:
    pi = Pi()
    pi.show(Command(), 3000)
    was_lit = False
    for lights in pi.watch(Command(signs=EYES), 1000):
        lit = [light(lights[e : e + 8]) >= LEAST for e in (0, 8)]
        assert lit[0] == lit[1] and lit[0] >= was_lit
        assert lit[0] or not pi.link.confirmed(EYES)
        was_lit = lit[0]
    assert was_lit
    assert pi.head.right_eye == pi.head.left_eye == [GOLD] * 8


def test_an_eye_that_closed_during_a_still_opens_lit() -> None:
    pi = Pi()
    pi.show(Command(signs=EYES, lights=both([GOLD] * 8)), 2000)
    pi.show(Command(signs=RIGHT), 1200)
    for lights in pi.watch(Command(signs=EYES), 500):
        assert light(lights[:8]) >= LEAST


def test_colour_and_shape_come_out_as_sent() -> None:
    pi = Pi()
    green = (10, 120, 20)
    sleepy = [OFF] * 4 + [(90, 60, 0)] * 4
    sideways = [(120, 0, 120)] * 3 + [(20, 0, 20)] * 5
    for ring in ([green] * 8, sleepy, sideways):
        lights = pi.show(Command(signs=EYES, lights=both(ring)), 2000)
        assert lights[:8] == lights[8:16] == ring
    lights = pi.show(Command(signs=EYES, lights=picture(sleepy, [green] * 8)))
    assert lights[:16] == [*sleepy, *[green] * 8]


@pytest.mark.parametrize("first,clockwise", [(0, 1), (0, 0), (3, 1), (3, 0)])
def test_a_picture_looks_the_same_however_the_rings_are_fitted(
    first: int, clockwise: int
) -> None:
    pi = Pi(right_first=first, right_clockwise=clockwise, left_first=1)
    pi.head.set("power_cycle")
    # From the top, clockwise. Each light is different, so that none can be mixed up.
    ring = [(100 + 10 * i, 40, 0) for i in range(8)]
    lights = pi.show(Command(signs=EYES, lights=both(ring)), 1000)
    step = 1 if clockwise else -1
    seen = {(first + step * i) % 8: lights[i] for i in range(8)}  # place: colour
    assert [seen[place] for place in range(8)] == ring
    assert lights[8:16] == ring[1:] + ring[:1]


def test_a_blink_can_be_animated_and_repeated() -> None:
    pi = Pi()
    ring = [(90, 60, 0)] * 8
    lids = [ring[:n] + [OFF] * (8 - n) for n in (8, 6, 3, 0, 3, 6, 8)]
    pi.show(Command(signs=EYES, lights=both(ring)), 1000)
    for _ in range(5):
        for closing in lids:
            c = Command(signs=EYES, lights=both(closing))
            assert pi.show(c, 40)[:16] == [*closing, *closing]
            assert pi.link.confirmed(EYES)
        pi.show(Command(signs=EYES, lights=both(ring)), 1000)


def test_too_little_light_is_brightened_in_its_own_colours() -> None:
    pi = Pi()
    faint = [OFF] * 4 + [(0, 20, 10)] * 4
    lights = pi.show(Command(signs=EYES, lights=both(faint)), 1000)
    assert lights[:4] == [OFF] * 4
    assert light(lights[:8]) >= LEAST
    assert all(r == 0 and 0 < g and abs(g - 2 * b) <= 2 for r, g, b in lights[4:8])
    one = [(255, 0, 0)] + [OFF] * 7  # too little even at its brightest
    lights = pi.show(Command(signs=EYES, lights=both(one)), 1000)
    assert lights[:8] == [(255, 0, 0)] + [GOLD] * 7


def test_a_picture_that_draws_too_much_is_dimmed_evenly_and_reported() -> None:
    pi = Pi()
    ring, mouth = [(200, 100, 0)] * 8, [(255, 0, 0)] * 8
    c = Command(signs=EARS | EYES, lights=both(ring, mouth))
    lights = pi.show(c, 1000)
    assert pi.link.status and pi.link.status.dimmed
    assert cfg("most_light") - 80 <= light(lights) <= cfg("most_light")
    assert lights[16] == lights[23] == BLUE
    assert light(lights[:8]) == light(lights[8:16]) >= LEAST
    assert len(set(lights[17:23])) == 1 and 0 < lights[17][0] < 255
    pi.show(Command(signs=EYES, lights=both([GOLD] * 8)))
    assert pi.link.status and not pi.link.status.dimmed


def test_dimming_never_takes_an_eye_below_its_least() -> None:
    pi = Pi()
    c = Command(signs=EYES, lights=both([(45, 30, 0)] * 8, [(255, 255, 255)] * 8))
    lights = pi.show(c, 1000)
    assert light(lights[:8]) >= LEAST and light(lights[8:16]) >= LEAST


# ---- stills ----


@pytest.mark.parametrize("sign,mine", [(RIGHT, 0), (LEFT, 8)])
def test_a_still_turns_that_eye_white_for_a_second(sign: Sign, mine: int) -> None:
    other = 8 - mine
    pi = Pi()
    watching = Command(signs=EYES, lights=both([(0, 200, 0)] * 8))
    pi.show(watching, 1000)
    asked = Command(signs=EYES | sign, lights=watching.lights)
    seen = list(pi.watch(asked, 120))
    assert pi.link.confirmed(sign)
    seen += list(pi.watch(watching, 2000))
    white = [is_white(x[mine : mine + 8], cfg("still")) for x in seen]
    first = white.index(True)
    assert sum(white) * 10 >= cfg("still_least")
    assert all(white[first : first + 100]) and not any(white[first + 110 :])
    assert not any(is_white(x[other : other + 8], cfg("still")) for x in seen)
    assert all(light(x) <= cfg("most_light") for x in seen)


def test_a_still_shows_even_with_the_eyes_otherwise_closed() -> None:
    pi = Pi()
    lights = pi.show(Command(signs=RIGHT))
    assert is_white(lights[:8], cfg("still")) and light(lights[8:]) == 0


def test_a_long_still_stays_white_and_two_fit_the_limit() -> None:
    pi = Pi()
    bright = both([(255, 0, 0)] * 8, [(255, 255, 255)] * 8)
    c = Command(signs=EARS | EYES | LEFT | RIGHT, lights=bright)
    lights = pi.show(c, 3000)
    assert is_white(lights[:16], cfg("still_both"))
    assert lights[16] == lights[23] == BLUE
    assert light(lights) <= cfg("most_light")
    assert pi.link.confirmed(LEFT | RIGHT)


def test_a_second_still_gets_a_second_of_its_own() -> None:
    pi = Pi()
    pi.show(Command(signs=RIGHT), 100)
    pi.show(Command(), 700)
    seen = list(pi.watch(Command(signs=RIGHT), 40)) + list(pi.watch(Command(), 1500))
    white = sum(is_white(x[:8], cfg("still")) for x in seen) * 10
    assert white >= 1000


@pytest.mark.parametrize("then", ["silence", "updating"])
def test_a_stills_second_is_finished_whatever_comes_next(then: str) -> None:
    pi = Pi()
    pi.show(Command(signs=RIGHT), 100)
    pi.sending = then != "silence"
    seen = list(pi.watch(Command(show=Show.UPDATING), 2000))
    white = sum(is_white(x[:8], cfg("still")) for x in seen) * 10
    assert white >= 900
    assert light(seen[-1][:16]) == 0
    assert not pi.link.confirmed(RIGHT)


# ---- the board's own face ----


def is_own_face(lights: Sequence[Rgb]) -> bool:
    lit = [i for i, x in enumerate(lights) if any(x)]
    return lit == [19]


def test_it_starts_with_its_own_face_and_goes_back_to_it() -> None:
    pi = Pi(cut_to_board=1)
    assert is_own_face(pi.show(Command(), 1000))
    pi.head.set("cut_to_board", 0)
    full = Command(signs=EARS | EYES, lights=both([GOLD] * 8, [BLUE] * 8))
    assert light(pi.show(full)) > 0 and not is_own_face(pi.head.lights)
    pi.head.set("cut_to_board")
    seen = list(pi.watch(full, 1000))
    assert not is_own_face(seen[45]) and is_own_face(seen[56])
    assert pi.link.status and pi.link.status.showing == Show.OWN_FACE
    assert pi.link.status.signs == Sign(0)


def test_asleep_is_dark() -> None:
    assert Pi().show(Command(lights=DARK)) == [OFF] * 24
