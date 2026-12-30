"""Looks, judged by the simulated lights: the board's real rules, and what they let
through. Which look he uses, and when, isn't decided here."""

import math
import random
from collections.abc import Iterator
from dataclasses import replace

import pytest
from head_sim import Pi, cfg
from listener_sim import seen
from random_sim import any_look

from robin.body.face import LEAST, LISTENING, Face, Trouble, amber
from robin.body.wire import Blinks, Eye, EyeLook, Look, Movement
from robin.head_link import DARK, Command, Rgb, Sign

EARS, EYES, LEFT = Sign.EARS, Sign.EYES, Sign.STILL_LEFT
AWAKE = EARS | EYES
NEVER = Blinks(every=0)
GOLD = (110, 77, 0)
SIX = (90, 0, 60), (0, 90, 30)
EXAMPLES = {
    "plain": Look(blinks=NEVER),
    "sleepy": Look(EyeLook(upper=0.5), EyeLook(upper=0.5), blinks=NEVER),
    "sideways": Look(EyeLook(left=1), EyeLook(left=1), blinks=NEVER),
    "one of each": Look(EyeLook((160, 0, 70)), EyeLook((0, 160, 70)), blinks=NEVER),
    "nearly shut": Look(EyeLook(upper=0.5, lower=0.5), EyeLook(lower=1), blinks=NEVER),
    "dim": Look(EyeLook(bright=0), EyeLook(bright=0.1), blinks=NEVER),
    "black": Look(EyeLook((0, 0, 0)), EyeLook((0, 0, 0)), blinks=NEVER),
    "white": Look(EyeLook((100, 100, 100)), EyeLook((90, 80, 85)), blinks=NEVER),
    "breathing": Look(movement=Movement.BREATHING, pace=1, blinks=NEVER),
    "shimmering": Look(movement=Movement.SHIMMERING, pace=2, blinks=NEVER),
    "mouth": Look(blinks=NEVER, mouth=(*SIX, *SIX, *SIX)),
}


def light(lights: list[Rgb]) -> int:
    return sum(map(sum, lights))


class Shown(Pi):
    """The face on the simulated head, for as long as it's asked."""

    def __init__(self, look: Look | None = None, seed: int = 1) -> None:
        super().__init__()
        self.face = Face(random.Random(seed))
        self.signs = AWAKE
        self.voice = 0.0
        self.trouble: Trouble | None = None
        self.drawn = list(DARK)
        self.changed_by: set[str] = set()  # the board's rules, by name
        if look:
            self.face.show(look, 0)

    def go(self, ms: int) -> Iterator[list[Rgb]]:
        """The lights every 10 ms, each picture checked against what was drawn."""
        for i in range(ms // 10):
            if i % 4 == 0:
                now = self.head.clock()
                seen = self.link.confirmed(EYES)
                args = now, self.signs, seen, self.voice, self.trouble
                self.drawn = list(self.face.draw(*args))
                c = Command(signs=self.signs, lights=self.drawn, brow=self.face.brows)
                self.link.send(c)
            self.head.step(10)
            self.link.poll()
            if i % 4 == 3:  # it has had time to arrive and be drawn
                self.check()
            yield self.head.lights

    def check(self) -> None:
        shown, drawn = self.head.lights, list(self.drawn)
        assert self.link.status
        if EARS in self.signs:
            drawn[16] = drawn[23] = (0, 0, 60)
        for sign, at in ((Sign.STILL_RIGHT, 0), (LEFT, 8)):
            if sign in self.signs | seen(shown):  # white for 1 s, however short
                drawn[at : at + 8] = shown[at : at + 8]
        if shown == drawn:
            return
        assert light(drawn) > cfg("most_light") >= light(shown), (drawn, shown)
        self.changed_by.add("too much light in all")

    def run(self, ms: int) -> list[Rgb]:
        for _ in self.go(ms):
            pass
        return self.head.lights


def test_the_least_light_is_the_boards() -> None:
    """One step under it, and the board changes the picture. At it, it doesn't."""
    for spare, changed in ((0, False), (-1, True)):
        pi = Pi()
        ring = [(LEAST // 8, 0, 0)] * 7 + [(LEAST // 8 + spare, 0, 0)]
        shown = pi.show(Command(signs=EYES, lights=[*ring, *ring, *DARK[:8]]), 1000)
        assert (shown[:8] != ring) is changed


@pytest.mark.parametrize("name", EXAMPLES)
def test_every_example_reaches_the_lights_as_drawn(name: str) -> None:
    s = Shown(EXAMPLES[name])
    s.run(2500)
    assert not s.changed_by
    assert seen(s.head.lights) == AWAKE


def test_any_look_at_all_reaches_the_lights_as_drawn() -> None:
    """Or it had too much light in all, which is the only rule left to the board."""
    rnd = random.Random(3)
    s = Shown()
    s.run(200)
    bright = 0
    for _ in range(150):
        s.face.show(any_look(rnd), s.head.clock())
        s.changed_by.clear()
        s.run(rnd.choice([200, 600, 1500]))
        assert s.changed_by <= {"too much light in all"}
        bright += bool(s.changed_by)
    assert 0 < bright < 75


def test_sleepy_is_the_lower_half() -> None:
    """Seen from in front, a ring starts at the top and goes clockwise."""
    ring = Shown(EXAMPLES["sleepy"]).run(1000)[:8]
    assert ring[0] == ring[1] == ring[7] == (0, 0, 0)
    assert ring[3] == ring[4] == ring[5] == GOLD
    assert ring[2] == ring[6] and 0 < ring[2][0] < GOLD[0]


@pytest.mark.parametrize(
    ("left", "up", "brightest", "darkest"),
    [(1, 0, 2, 6), (-1, 0, 6, 2), (0, 1, 0, 4), (0, -1, 4, 0)],
)
def test_he_glances_to_his_own_left_and_up(
    left: float, up: float, brightest: int, darkest: int
) -> None:
    """His left is on the right for someone in front of him: the third light."""
    e = EyeLook(left=left, up=up)
    lights = Shown(Look(e, e, blinks=NEVER)).run(1000)
    for ring in (lights[:8], lights[8:16]):
        assert max(ring) == ring[brightest] and ring[darkest] == (0, 0, 0)


def test_no_look_is_taken_for_a_still() -> None:
    rnd = random.Random(4)
    s = Shown()
    s.run(500)
    for _ in range(100):
        s.face.show(any_look(rnd), s.head.clock())
        for lights in s.go(200):
            assert not seen(lights) & (LEFT | Sign.STILL_RIGHT)


def test_one_look_becomes_the_next_without_a_jump() -> None:
    s = Shown(Look(blinks=NEVER))
    s.run(1000)
    red = EyeLook((200, 0, 0))
    s.face.show(Look(red, red, change=1, blinks=NEVER), s.head.clock())
    reds = [x[0][0] for x in s.go(500)]
    # And again, halfway there.
    s.face.show(Look(change=1, blinks=NEVER), s.head.clock())
    reds += [x[0][0] for x in s.go(1200)]
    assert reds[0] == reds[-1] == GOLD[0] and max(reds) > 140
    assert max(abs(b - a) for a, b in zip(reds, reds[1:], strict=False)) <= 8


# ---- blinks ----


def blinks(s: Shown, ms: int, eye: int = 0) -> list[tuple[int, int]]:
    """When each blink of this ring began, and how long it was black. In ms."""
    found: list[tuple[int, int]] = []
    was = False
    for i, lights in enumerate(s.go(ms)):
        ring = lights[eye : eye + 8]
        dark = light(ring) == 0
        assert dark or light(ring) >= LEAST, "lit, but with less than the least"
        if dark and not was:
            found.append((i * 10, 0))
        if dark:
            found[-1] = found[-1][0], found[-1][1] + 10
        was = dark
    return found


def test_a_quick_blink_is_five_pictures() -> None:
    s = Shown(Look(blinks=Blinks(every=2, vary=0)))
    s.run(1900)
    s.face.show(Look(blinks=Blinks(every=0.5, vary=0)), s.head.clock())
    pictures = [light(x[:8]) for i, x in enumerate(s.go(1200)) if i % 4 == 3]
    full = max(pictures)
    first = next(i for i, x in enumerate(pictures) if x < full)
    closing, *dark, opening = pictures[first : first + 5]
    assert dark == [0, 0, 0]
    assert LEAST <= closing == opening < full
    assert pictures[first + 5] == full


@pytest.mark.parametrize("slow", [0.04, 0.3, 2])
@pytest.mark.parametrize("name", ["plain", "sleepy", "dim", "nearly shut", "breathing"])
def test_no_blink_is_cut_short(name: str, slow: float) -> None:
    """As many as he can. If the board thought that one was too long or too soon, it
    would light the eye, and check() would notice too."""
    s = Shown(replace(EXAMPLES[name], blinks=Blinks(every=0.1, vary=1, slow=slow)))
    s.run(100)
    found = blinks(s, 12_000)
    assert len(found) >= 2
    assert {long for _, long in found} == {120}
    gaps = [b - a for (a, _), (b, _) in zip(found, found[1:], strict=False)]
    assert min(gaps) >= 1000


def test_he_blinks_however_often_his_look_changes() -> None:
    s = Shown()
    found = 0
    for i in range(20):
        colour = (110, 20 + 2 * i, 0)
        b = Blinks(every=5 + i % 2 * 0.1)  # those too, at times
        s.face.show(Look(EyeLook(colour), EyeLook(colour), blinks=b), s.head.clock())
        found += len(blinks(s, 2000)) - (i == 0)  # opening isn't a blink
    assert 4 <= found <= 12


def test_he_can_close_one_eye() -> None:
    s = Shown(Look(blinks=Blinks(every=1.5, vary=0, eye=Eye.LEFT)))
    both = [(light(x[:8]), light(x[8:16])) for x in s.go(5000)]
    assert min(right for right, _ in both[20:]) >= LEAST
    assert min(left for _, left in both[20:]) == 0


def test_blinks_are_random_but_repeat_with_the_seed() -> None:
    def times(seed: int) -> list[int]:
        s = Shown(Look(blinks=Blinks(every=2, vary=0.8)), seed)
        s.run(100)
        return [at for at, _ in blinks(s, 20_000)]

    assert times(1) == times(1) != times(2)
    gaps = [b - a for a, b in zip(times(1), times(1)[1:], strict=False)]
    assert max(gaps) > 1.5 * min(gaps)


@pytest.mark.parametrize("what", ["eyes", "still", "short still", "silence"])
def test_no_blink_straight_after_an_eye_comes_back(what: str) -> None:
    """The board starts again from nothing then, and would cut one short."""
    s = Shown(Look(blinks=Blinks(every=0.1, vary=0)))
    s.run(3000)
    for wait in range(0, 400, 90):
        if what == "silence":
            s.head.set("cut_to_board", 1)
            for _ in range(7):
                s.head.step(100)
                s.link.poll()
            s.head.set("cut_to_board", 0)
            s.link.send(Command(signs=AWAKE, lights=s.drawn))
            s.head.step(40)
        else:
            s.signs = EARS if what == "eyes" else AWAKE | LEFT
            s.run(1500 if what == "still" else 320)
            s.signs = AWAKE
        lit = 0
        for lights in s.go(2500 + wait):
            if light(lights[8:16]) == 0 and lit:
                assert lit >= 800 / 10
                break
            lit += light(lights[8:16]) > 0 and seen(lights) & LEFT != LEFT
        else:
            pytest.fail("he never blinked again")
        s.run(wait)


def test_every_blink_is_whole_whatever_else_happens() -> None:
    rnd = random.Random(6)
    s = Shown()
    s.run(100)
    for _ in range(150):
        if rnd.random() < 0.5:
            look = any_look(rnd)
            s.face.show(look, s.head.clock())
        s.signs = rnd.choice([AWAKE, AWAKE, AWAKE, EARS, AWAKE | LEFT])
        s.changed_by.clear()
        s.run(40 * rnd.randrange(1, 40))  # each picture is checked on the way
        assert s.changed_by <= {"too much light in all"}


# ---- the mouth ----


def test_the_mouth_is_blue_while_he_listens_and_dark_otherwise() -> None:
    s = Shown(Look(blinks=NEVER))
    assert s.run(400)[16:] == [LISTENING] * 8
    s.signs = Sign(0)
    assert s.run(400) == list(DARK)


def test_the_mouth_follows_his_voice() -> None:
    s = Shown(Look(blinks=NEVER))

    def level(voice: float) -> tuple[int, int]:
        s.voice = voice
        s.run(600)
        middle = s.run(100)[17:23]
        assert all(r > b for r, _, b in middle if r)
        return light(middle), sum(map(any, middle))

    quiet, loud = level(0.1), level(1)
    assert 0 < quiet[0] < loud[0] / 3 and 0 < quiet[1] < loud[1] == 6
    s.voice = 0
    assert s.run(1000)[17:23] == [LISTENING] * 6


def test_a_look_may_have_a_mouth_of_its_own() -> None:
    s = Shown(EXAMPLES["mouth"])
    assert s.run(1000)[17:23] == [*SIX, *SIX, *SIX]


def test_a_colour_past_the_end_fades_like_one_at_the_end() -> None:
    def halfway(red: int) -> Rgb:
        s = Shown(Look(blinks=NEVER, mouth=((0, 0, 90),) * 6))  # pyright: ignore[reportArgumentType]
        s.run(1000)
        s.face.show(
            Look(blinks=NEVER, change=1, mouth=((red, 0, 90),) * 6),  # pyright: ignore[reportArgumentType]
            s.head.clock(),
        )
        return s.run(500)[18]

    assert halfway(100_000) == halfway(255) and 100 < halfway(255)[0] < 150


# ---- trouble ----


def trouble(lights: list[Rgb]) -> int:
    """How many amber lights the mouth shows, if that's all that there is."""
    return sum(map(amber, lights[16:])) if seen(lights) == 0 else 0


def test_the_troubles_look_different_from_each_other_and_from_the_boards_own() -> None:
    s = Shown()
    s.signs = Sign(0)
    s.trouble = Trouble.DEAF
    still = {tuple(x[16:]) for x in list(s.go(4000))[10:]}
    assert len(still) == 1 and trouble(s.head.lights) == 2
    s.trouble = Trouble.AWAY
    levels = [light(x) for x in list(s.go(4000))[10:]]
    assert trouble(s.head.lights) == 6
    assert min(levels) * 1.5 < max(levels), "breathing"
    s.head.set("cut_to_board", 1)
    for _ in range(60):
        s.head.step(10)
    assert trouble(s.head.lights) == 1


def test_no_look_is_taken_for_trouble() -> None:
    rnd = random.Random(5)
    s = Shown()
    ambers = [(60, 25, 0), (110, 77, 0), (8, 3, 0), (2, 1, 0), (255, 110, 10)]
    for signs in (EARS, AWAKE, Sign(0)):
        s.signs = signs
        s.run(200)
        for _ in range(60):
            look = any_look(rnd)
            if look.mouth:
                a, b = rnd.choice(ambers), (0, 0, 0)
                m = [rnd.choice([a, b]) for _ in range(6)]
                look = replace(look, mouth=(m[0], m[1], m[2], m[3], m[4], m[5]))
            s.voice = rnd.choice([0, 0, rnd.random()])
            s.face.show(look, s.head.clock())
            for lights in s.go(160):
                assert not any(map(amber, lights[17:23]))


def test_eyebrows_go_straight_to_their_angle() -> None:
    s = Shown(Look(brows=(-12.4, 20), change=3, blinks=NEVER))
    s.run(1500)
    left, right = s.head.get("brow_left"), s.head.get("brow_right")
    s.face.show(Look(brows=(math.inf, -math.inf)), s.head.clock())
    assert s.face.brows == (90, -90)
    s.face.show(Look(brows=(0, 0)), s.head.clock())
    s.run(1500)
    level = s.head.get("brow_left"), s.head.get("brow_right")
    assert left < level[0] and right > level[1]
