"""His legs and the rest of his senses together: his name stops him, the page stops him,
and the end of a conversation doesn't."""

import asyncio
import math
import socket
import tempfile
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path

import pytest
from interface_legs import Walk
from interface_senses import Trial, trial

from robin.between import Going, Order, Why
from robin.body.wire import Allow, Clear, Message, Sleep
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
