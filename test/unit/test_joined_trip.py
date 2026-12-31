"""Going to a place, with all of him: his real mind, senses and legs, a pretend Claude,
and a body that rolls on a pretend clock. The finder knows only straight lines."""

import asyncio
import tempfile
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from agent_sim import uses
from clockwork import run
from crossing import ALegs, AWalk
from interface_legs import Walk
from joined_sim import House, house

from robin.agent.desk import RealDesk
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.wheels import WHY
from robin.between import Legs, Order, Why
from robin.interface.maps import Stands
from robin.interface.reins import ask

SAYS = load_prompts().says
WINDOW = "the window"


class _AWalk:
    """The real legs, for what the mind's own tests take the pretend ones for."""

    def __init__(self) -> None:
        self._walk = Walk()
        self.legs: Legs = self._walk.legs
        self.place, self.went = WINDOW, self._walk.went

    async def until(self, what: Callable[[], object]) -> None:
        assert self._walk.run(60, lambda: bool(what()))

    def no_way(self) -> None:
        self._walk.finder.asks = 0.0, 0.0
        self._walk.finder.news += [{"no way": True}, {"no way": True}]
        self._walk.run(0.3)

    def a_way(self) -> None:
        for _ in range(3):
            self._walk.finder.news.append({"way": [[1.0, 0.3], [1.9, 0.3]]})
            self._walk.run(1)


class TestHisRealLegs(ALegs):
    def legs(self, what: Callable[[AWalk], Awaitable[None]]) -> None:
        async def f() -> None:
            walk: AWalk = _AWalk()
            await what(walk)

        run(f())


@pytest.fixture
def folder() -> Iterator[Path]:
    """A socket's whole name may only be 104 long, and pytest's folders are longer."""
    with tempfile.TemporaryDirectory(dir="/tmp") as f:
        yield Path(f)


def trip(folder: Path, what: Callable[[House, Walk], Awaitable[None]]) -> None:
    walk = Walk(clock=lambda: asyncio.get_running_loop().time())
    assert house(folder, lambda h: what(h, walk), walk=walk) == []


def test_asked_to_go_he_goes_and_says_so(folder: Path) -> None:
    async def f(h: House, w: Walk) -> None:
        h.claude.answers(uses("go", place=WINDOW))
        h.claude.answers("Right, off I go.")
        await h.called()
        await h.says("robin go to the window")
        [tool] = [t for t in h.claude.asked[-1].tools if t["name"] == "go"]
        assert WINDOW in tool["input_schema"]["properties"]["place"]["enum"]
        await h.until(lambda: SAYS["there"] in h.heard)
        assert h.heard == ["Right, off I go.", SAYS["off"], SAYS["there"]]
        assert w.off(WINDOW) < 0.2

    trip(folder, f)


@pytest.mark.parametrize("words", ["stop", "robin stop right there"])
def test_somebody_says_stop_and_he_does(folder: Path, words: str) -> None:
    async def f(h: House, w: Walk) -> None:
        h.claude.answers(uses("go", place=WINDOW))
        h.claude.answers("Right.")
        await h.called()
        await h.hears("robin go to the window")
        await h.until(lambda: w.body.moving)
        await h.hears(words)
        said = h.loop.time()
        await h.until(lambda: not w.body.moving)
        assert h.loop.time() - said < 0.5
        await h.quiet()
        assert not w.legs.going and h.heard[-1] == SAYS["told"]
        assert w.off(WINDOW) > 0.3 and len(h.claude.asked) == 2

    trip(folder, f)


def test_his_name_stops_him_and_he_listens(folder: Path) -> None:
    async def f(h: House, w: Walk) -> None:
        h.claude.answers("Yes, I was going to the window.")
        await asyncio.sleep(1)
        RealDesk(folder, STAND_IN, h.now, places=w.legs.places).go("marigold", WINDOW)
        await h.until(lambda: w.body.moving)
        await h.called()
        await h.until(lambda: not w.body.moving)
        await h.says("where are you going")
        assert h.sent()["wheels"]["how"].endswith(WHY[Why.CALLED])
        assert h.heard[-1] == "Yes, I was going to the window."

    trip(folder, f)


def test_an_adult_stops_him_from_the_page(folder: Path) -> None:
    async def f(h: House, w: Walk) -> None:
        await asyncio.sleep(1)
        desk = RealDesk(folder, STAND_IN, h.now, places=w.legs.places)
        desk.go("marigold", WINDOW)
        await h.until(lambda: h.heard and w.body.moving)
        desk.go("marigold", WINDOW)  # pressed twice, and then stop
        page = asyncio.to_thread(ask, folder, Order.STOP)
        asked = asyncio.ensure_future(page)
        await h.until(asked.done)
        assert asked.result()[1]
        desk.drove("marigold", Order.STOP)
        await asyncio.sleep(20)
        assert not w.body.moving and w.off(WINDOW) > 0.3
        assert h.heard == [SAYS["off"]]

    trip(folder, f)


def test_while_he_sees_no_way_he_says_so_though_nobody_called_him(
    folder: Path,
) -> None:
    async def f(h: House, w: Walk) -> None:
        h.claude.remarks = ["I'm not sure of the way yet."]
        await asyncio.sleep(1)
        desk = RealDesk(folder, STAND_IN, h.now, places=w.legs.places)
        desk.go("marigold", WINDOW)
        await h.until(lambda: h.heard and w.body.moving)
        asks, w.finder.asks = w.finder.asks, (0.0, 0.0)
        w.finder.news += [{"no way": True}, {"no way": True}]
        await h.until(lambda: len(h.heard) > 1)
        assert h.heard == [SAYS["off"], "I'm not sure of the way yet."] and h.asleep
        w.finder.asks = asks
        for _ in range(3):
            w.finder.news.append({"way": [[1.0, 0.3], [1.9, 0.3]]})
            await asyncio.sleep(1)
        await h.until(lambda: SAYS["there"] in h.heard)
        assert w.off(WINDOW) < 0.2

    trip(folder, f)


def test_an_adult_hasnt_allowed_it(folder: Path) -> None:
    async def f(h: House, w: Walk) -> None:
        w.body.allowed = False
        h.claude.answers(uses("go", place=WINDOW))
        h.claude.answers("An adult has to allow it first.")
        await h.called()
        await h.says("robin go to the window")
        [got] = h.claude.asked[-1].messages[-1]["content"]
        assert WHY[Why.NOT_ALLOWED] in got["content"]
        await asyncio.sleep(10)
        assert (w.body.x, w.body.y) == (0, 0)

    trip(folder, f)


def test_nobody_has_shown_him_where_he_is(folder: Path) -> None:
    async def f(h: House, w: Walk) -> None:
        assert w.floor
        w.floor = replace(w.floor, stands=None)
        await asyncio.sleep(1)
        desk = RealDesk(folder, STAND_IN, h.now, places=w.legs.places)
        desk.go("marigold", WINDOW)
        await h.until(lambda: h.heard)
        assert h.heard == [SAYS["lost"]]
        w.floor = replace(w.floor, stands=Stands(0.1, -0.1, 0.45))
        desk.go("marigold", WINDOW)
        await h.until(lambda: SAYS["there"] in h.heard)

    trip(folder, f)
