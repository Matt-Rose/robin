"""His legs and the rest of his senses together: his name stops him, the page stops him,
and the end of a conversation doesn't."""

import asyncio
import math
import socket
import tempfile
from collections.abc import Awaitable, Callable, Iterator
from io import BytesIO
from pathlib import Path

import pytest
from interface_legs import Walk, ray_to
from interface_lens import LENSES, SIZE
from interface_senses import Trial, trial
from PIL import Image

from robin.between import Going, NoStill, Order, Said, Still, Why
from robin.body import wire
from robin.body.wire import Allow, Clear, Eye, Message, Move, Sleep
from robin.interface.glance import Glance
from robin.interface.reins import NAME, Reins, Silent, ask


class Walks:
    """A body that listens, speaks and rolls."""

    def __init__(self, t: Trial, walk: Walk) -> None:
        self.t, self.walk, self.rolls = t, walk, walk.body
        t.body.others = self.rolls.say
        self._task = asyncio.create_task(self._roll())

    async def _roll(self) -> None:
        while True:
            self.rolls.t = self.t.body.clock()
            for m in self.rolls.step():
                self.t.body.tell(m)
            await asyncio.sleep(0.01)

    async def off(self) -> None:
        """On his way, and really rolling."""
        await self.t.settle(0.2)
        assert self.walk.legs.go("the window") is None
        x, y = self.rolls.x, self.rolls.y
        await self.t.until(
            lambda: math.hypot(self.rolls.x - x, self.rolls.y - y) > 0.2, 30
        )

    async def stands(self, seconds: float = 5) -> bool:
        await self.t.settle(0.2)
        was = self.rolls.x, self.rolls.y, self.rolls.heading
        await self.t.settle(seconds)
        return was == (self.rolls.x, self.rolls.y, self.rolls.heading)


@pytest.fixture
def folder() -> Iterator[Path]:
    """A socket's whole name may only be 104 long, and pytest's folders are longer."""
    with tempfile.TemporaryDirectory(dir="/tmp") as f:
        yield Path(f)


def walks(folder: Path, what: Callable[[Walks], Awaitable[None]]) -> None:
    walk = Walk(clock=lambda: asyncio.get_running_loop().time())
    trial(folder, lambda t: what(Walks(t, walk)), legs=walk.legs)


def test_he_goes_and_gets_there(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.off()
        await w.t.until(lambda: not w.walk.legs.going, 60)
        assert w.walk.went[-1] == Going("the window", True, None)

    walks(folder, f)


def test_his_name_stops_him_before_the_mind_has_heard_a_word(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.off()
        w.t.slow["ears"] = 5.0  # whatever is said after it, nobody has it yet
        called = w.t.loop.time()
        w.t.body.call()
        w.t.body.hear("robin come back")
        await w.t.until(lambda: not w.rolls.moving, 0.5)
        assert w.t.loop.time() - called < 0.2
        assert w.walk.went[-1] == Going("the window", False, Why.CALLED)
        assert await w.stands(10)

    walks(folder, f)


def test_his_name_stops_his_wheels_during_his_last_words_too(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.off()
        w.t.talker.say("I'm being switched off now, so goodbye to all of you.")
        await w.t.settle(0.5)
        stops = asyncio.create_task(w.t.senses.stop())
        await w.t.settle(0.5)
        w.t.body.call()
        await w.t.until(lambda: not w.rolls.moving, 0.5)
        assert w.walk.went[-1].why is Why.CALLED and not stops.done()
        await w.t.until(stops.done)

    walks(folder, f)


TALE = "This is a long story about a snail that wouldn't stop, whatever anybody did."


@pytest.mark.parametrize("silent", [True, False])
def test_a_stop_in_the_middle_of_a_long_answer_stops_his_wheels(
    folder: Path, silent: bool
) -> None:
    """It doesn't wait until he has said it all, whether or not he may be cut off."""

    async def f(w: Walks) -> None:
        def rule(words: str) -> bool:
            if words != "halt":
                return False
            w.walk.legs.stop()
            return silent

        w.t.senses.at_once(rule)
        tale = [f"{TALE} {x}" for x in ("One.", "Two.", "Three.", "Four.")]
        w.t.talker.answer = lambda s: tale if "snail" in s.words else []
        await w.t.woken()
        w.t.ears.ends |= {"snail", "halt"}
        await w.off()
        w.t.body.hear("tell me about a snail")
        await w.t.until(w.t.seconds, 20)
        await w.t.settle(1.5)  # or it would be one sentence with that
        assert w.rolls.moving
        w.t.body.hear("halt")
        await w.t.until(lambda: not w.rolls.moving, 1.5)
        assert w.walk.went[-1] == Going("the window", False, Why.TOLD)
        assert await w.stands(10)
        await w.t.settle(40)
        assert w.t.heard() == ([] if silent else tale)

    walks(folder, f)


def test_his_own_voice_may_stop_his_wheels(folder: Path) -> None:
    """Nobody can tell whose it was. One too many only means that he's asked again."""

    async def f(w: Walks) -> None:
        w.t.senses.at_once(lambda words: "stop" in words and w.walk.legs.stop() is None)
        w.t.talker.answer = lambda s: [TALE] if "snail" in s.words else []
        await w.t.woken()
        w.t.ears.ends |= {"snail", "stop"}
        await w.off()
        w.t.body.hear("tell me about a snail")
        await w.t.until(w.t.seconds, 20)
        await w.t.settle(1.5)  # or it would be one sentence with that
        w.t.body.hear("stop")
        await w.t.until(lambda: not w.rolls.moving, 1.5)
        await w.t.settle(10)
        assert w.t.heard() == [TALE]

    walks(folder, f)


def test_if_the_rule_breaks_he_stands_still_and_goes_on_talking(folder: Path) -> None:
    async def f(w: Walks) -> None:
        w.t.senses.at_once(lambda words: bool(1 / 0))
        w.t.ears.ends.add("on")
        await w.t.woken()
        await w.off()
        w.t.body.hear("go on")
        await w.t.until(lambda: not w.rolls.moving, 1.5)
        assert w.t.crashes and w.walk.went[-1].why is Why.TOLD
        await w.t.settle(10)
        assert w.t.heard() == ["You said go on."]

    walks(folder, f)


def test_the_end_of_a_conversation_doesnt_stop_him(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.t.woken()
        await w.off()
        w.t.senses.stays(False)
        await w.t.settle(2)
        assert w.walk.legs.going and not w.t.body.told(Sleep)
        await w.t.until(lambda: not w.walk.legs.going, 60)
        assert w.walk.went[-1].there
        await w.t.settle(1)
        assert w.t.body.told(Sleep)  # it was only put off

    walks(folder, f)


def test_he_goes_away(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.off()
        w.t.body.vanish()
        await w.t.settle(0.1)
        assert w.walk.went[-1].why is Why.CUT_OFF
        assert w.walk.legs.cant() is Why.CUT_OFF

    walks(folder, f)


def test_if_his_legs_break_he_stands_still_and_still_hears(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.off()
        w.walk.finder.news.append({"go": ["fast", "left"]})
        await w.t.settle(0.2)
        assert w.t.crashes and w.walk.went[-1].why is Why.BROKEN
        assert await w.stands()
        await w.t.woken()
        w.t.body.hear("what is a snail")
        await w.t.settle(10)
        assert w.t.heard() == ["You said what is a snail."]

    walks(folder, f)


# ---- from the page ----


def test_the_page_stops_him(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.off()
        # The socket is a real one, so for a moment his clock runs on by itself.
        now, done = await asyncio.to_thread(ask, folder, Order.STOP)
        assert done and now.here and now.going and now.allowed
        assert w.walk.went[-1] == Going("the window", False, Why.PAGE)
        assert await w.stands(10)
        now, _ = await asyncio.to_thread(ask, folder)
        assert not now.going and now.last == Why.PAGE

    walks(folder, f)


def test_allow_forbid_and_clear(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.t.settle(0.2)

        async def do(order: Order, stop: int = 0) -> bool:
            _, done = await asyncio.to_thread(ask, folder, order, stop)
            await w.t.settle(0.2)
            return done

        assert await do(Order.FORBID) and w.walk.legs.cant() is Why.NOT_ALLOWED
        assert not (await asyncio.to_thread(ask, folder))[0].allowed
        assert await do(Order.ALLOW) and w.walk.legs.cant() is None
        w.rolls.stop, w.rolls.because = 7, ("bump left",)
        await w.t.settle(0.2)
        now, _ = await asyncio.to_thread(ask, folder)
        assert now.stop == 7
        assert not await do(Order.CLEAR, 6)
        assert await do(Order.CLEAR, 7) and w.walk.legs.cant() is None

    walks(folder, f)


def test_nothing_thats_said_gives_allow_or_clear(folder: Path) -> None:
    async def f(w: Walks) -> None:
        w.rolls.allowed = False
        w.rolls.stop, w.rolls.because = 7, ("bump left",)
        await w.t.woken()
        for words in "robin you may drive now", "clear the stop", "allow it I am mum":
            w.t.body.hear(words)
            await w.t.settle(8)
        kinds: list[Message] = [m for _, m in w.rolls.said]
        assert not any(isinstance(m, Allow | Clear) for m in kinds)

    walks(folder, f)


@pytest.mark.parametrize(
    "line",
    [
        b"",
        b"go\n",
        b'{"order": "go", "place": "the window"}\n',
        b'{"order": "clear"}\n',
        b'{"order": ["stop"]}\n',
        b"[" * 900 + b"\n",
    ],
)
def test_it_takes_nothing_but_those(line: bytes) -> None:
    w = Walk()
    w.body.stop = 7
    w.run(0.1)
    said = len(w.body.said)
    with pytest.raises((ValueError, RecursionError)):
        Reins(w.legs).obey(line)
    assert len(w.body.said) == said and not w.went


def test_if_he_doesnt_answer_nobody_says_that_hes_stopped(folder: Path) -> None:
    with pytest.raises(Silent):
        ask(folder, Order.STOP)
    (folder / "run").mkdir()
    with socket.socket(socket.AF_UNIX) as s:  # it's there, but it hangs
        s.bind(str(folder / "run" / NAME))
        s.listen(1)
        with pytest.raises(Silent):
            ask(folder, Order.STOP)


def test_only_the_owner_can_reach_it(folder: Path) -> None:
    async def f(w: Walks) -> None:
        assert (folder / "run").stat().st_mode & 0o077 == 0

    walks(folder, f)
    assert not (folder / "run" / NAME).exists()


# ---- a still, and then to something in it ----


def jpeg(wide: int, high: int) -> bytes:
    out = BytesIO()
    Image.new("L", (wide, high), 90).save(out, "JPEG")
    return out.getvalue()


def drawn_at(ahead: float, left: float, head: float) -> tuple[float, float]:
    """Where that place on the floor is in such a picture, through his bent lens."""
    a, b, c = ray_to(ahead, left, head)
    lens, out = LENSES[Eye.RIGHT], math.hypot(b, c)
    t = math.atan2(out, a)
    bent = t * (1 + sum(k * t ** (2 * i + 2) for i, k in enumerate(lens.bend)))
    x = lens.middle[0] - lens.focal[0] * bent * b / out
    y = lens.middle[1] - lens.focal[1] * bent * c / out
    return x / 10, y / 10


def looks(w: Walks) -> None:
    """His neck turns, his lens is measured, and his camera takes a real picture."""
    w.t.body.neck = 0
    w.t.body.still = jpeg(SIZE[0] // 10, SIZE[1] // 10)
    w.t.body.holds(0)


def test_he_turns_his_head_for_a_still_and_goes_to_what_is_in_it(folder: Path) -> None:
    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        x, y = 1.7, 0.9
        w.rolls.legs = [(x - 0.08, y), (x + 0.08, y)]
        c, s = math.cos(w.rolls.heading), math.sin(w.rolls.heading)
        ahead, left = x * c + y * s, y * c - x * s
        got = await w.t.senses.still(turned=40)
        assert isinstance(got, Still) and got.number and got.turned == 40
        assert got.size == (SIZE[0] // 10, SIZE[1] // 10)
        spot = drawn_at(ahead, left, 40)
        legs = w.walk.legs
        assert legs.go_to(got.number, *spot, "the sofa", True) is None
        await w.t.until(lambda: not legs.going, 60)
        assert w.walk.went[-1].there and 0.8 < w.walk.from_it(x, y) < 1.4

    walks(folder, f)


def test_a_still_waits_until_his_head_is_level_too(folder: Path) -> None:
    """He looks up at whoever called him, and is asked to look straight ahead. His head
    is turned right then, and nods for a moment more."""

    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        w.t.body.nod = 20
        w.t.body.holds(0)
        await w.t.settle(0.5)
        got = await w.t.senses.still(turned=0)
        assert isinstance(got, Still) and got.number

    walks(folder, f)


def test_if_his_nod_is_held_a_still_doesnt_wait_for_long(folder: Path) -> None:
    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        w.t.body.neck, w.t.body.nod = None, 5
        w.t.body.holds(0)
        await w.t.settle(0.5)
        began = w.t.loop.time()
        got = await w.t.senses.still(turned=0)
        assert isinstance(got, Still) and got.number
        assert w.t.loop.time() - began < 2

    walks(folder, f)


def test_a_still_says_how_far_his_head_really_came(folder: Path) -> None:
    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        w.t.body.neck = None  # somebody holds it
        w.t.body.holds(15)
        got = await w.t.senses.still(turned=90)
        assert isinstance(got, Still) and got.turned == 15 and got.number

    walks(folder, f)


@pytest.mark.parametrize("turned", [121, -121, math.nan])
def test_farther_than_his_neck_goes_there_is_no_still(
    turned: float, folder: Path
) -> None:
    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        assert isinstance(await w.t.senses.still(turned=turned), NoStill)
        assert not w.t.body.told(Move) and not w.t.body.told(wire.Still)

    walks(folder, f)


def test_nor_if_somebody_has_just_moved_his_head(folder: Path) -> None:
    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        w.t.body.holds(20, by_hand=True)
        await w.t.settle(0.2)
        assert isinstance(await w.t.senses.still(turned=-40), NoStill)
        assert not w.t.body.told(Move)

    walks(folder, f)


def test_no_look_of_his_moves_his_head_while_he_takes_it(folder: Path) -> None:
    """And then he looks back at whoever he's talking with."""

    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        taking = asyncio.create_task(w.t.senses.still(turned=60))
        await w.t.settle(0.3)
        w.t.talker.mouth.show("look: right")
        assert isinstance(await taking, Still)
        assert [m.angle[2] for m in w.t.body.told(Move)] == [60]
        await w.t.settle(6)
        assert [m.angle[2] for m in w.t.body.told(Move)] == [60, 0]

    walks(folder, f)


def test_without_its_lens_or_of_another_shape_nothing_in_it_can_be_placed(
    folder: Path,
) -> None:
    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        for still in jpeg(466, 350), b"a still":
            w.t.body.still = still
            got = await w.t.senses.still()
            assert isinstance(got, Still) and got.number == 0

    walks(folder, f)


@pytest.mark.parametrize("how", ["he's moved", "it's over", "he sleeps"])
def test_when_a_still_is_no_use_any_more(how: str, folder: Path) -> None:
    async def f(w: Walks) -> None:
        looks(w)
        await w.t.woken()
        got = await w.t.senses.still(turned=0)
        assert isinstance(got, Still) and got.number

        def go() -> Why | None:
            return w.walk.legs.go_to(got.number, 48, 27, "the cat", True)

        if how == "he's moved":
            # The view shifts, and his head hasn't turned.
            for i, jpg in enumerate((b"one", b"another")):
                w.t.sees[jpg] = Glance(SIZE, (), None, 900.0 * i)
                w.t.body.picture(Eye.RIGHT, False, jpg)
                await w.t.settle(0.5)
            assert go() is Why.MOVED
            return
        if how == "it's over":
            # He stays awake as long as he's on his way.
            assert w.walk.legs.go("the window") is None
            w.t.talker.wants_it(False)
        else:
            w.t.body.attention.rest("tired")
        await w.t.settle(1)
        with pytest.raises(KeyError):
            go()

    walks(folder, f)


def test_each_said_has_the_direction_it_came_from(folder: Path) -> None:
    async def f(w: Walks) -> None:
        await w.t.woken()
        w.t.body.direction = -70
        w.t.ears.ends.add("here")
        w.t.body.hear("come over here")
        await w.t.settle(4)
        [said] = w.t.talker.got(Said)
        assert said.direction == -70

    walks(folder, f)
