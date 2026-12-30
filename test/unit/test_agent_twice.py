"""Asking a slow Claude a second time: robin.agent.twice, by itself and in his mind."""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from agent_sim import USED, Step, World, done, run, uses
from test_agent_living import Alone, alone

from robin.agent.claude import End, Unreachable, Why
from robin.agent.health import LONG
from robin.agent.mind import Ended
from robin.agent.models import MIND, Usage, cost
from robin.agent.twice import UNUSED, Spare, either
from robin.between import Health, Line, Trouble

GONE = Unreachable(Trouble.NETWORK, False)
BUSY = Unreachable(Trouble.BUSY, False)


class _Asked:
    """Answers in these ways, one after another, and what came of them."""

    def __init__(self, *each: list[Step], room: bool = True) -> None:
        self.each, self.room = [*each], room
        self.at: list[float] = []
        self.closed: list[int] = []
        self.ended: list[End | Unreachable] = []
        self.going: set[asyncio.Task[None]] = set()

    async def _one(self) -> AsyncGenerator[str | End]:
        n = len(self.at)
        self.at.append(asyncio.get_running_loop().time())
        try:
            for x in self.each[n]:
                if isinstance(x, Unreachable):
                    raise x
                if isinstance(x, int | float):
                    await asyncio.sleep(x)
                else:
                    yield x
        finally:
            self.closed.append(n)

    def answer(self) -> AsyncGenerator[str | End]:
        spare = Spare(1.5, lambda: self.room, self.ended.append, self.going)
        return either(self._one, spare)

    async def all(self) -> list[str | End]:
        return [x async for x in self.answer()]


def asks(a: _Asked, hears: list[str | End] | None = None) -> None:
    async def f() -> None:
        got = await a.all()
        assert hears is None or got == hears
        await asyncio.sleep(60)
        assert not a.going

    run(f())


ONE, TWO = done("One."), done("Two.")


def test_a_quick_one_is_asked_once() -> None:
    a = _Asked([1.4, "One.", 5.0, ONE])
    asks(a, ["One.", ONE])
    assert len(a.at) == 1 and a.ended == []


@pytest.mark.parametrize(
    ("first", "second", "wins"),
    [
        ([3.0, "One.", 1.0, ONE], [1.0, "Two.", 1.0, TWO], TWO),
        ([2.0, "One.", 1.0, ONE], [1.0, "Two.", 1.0, TWO], ONE),
        # Using a tool counts as speaking.
        ([2.0, uses("go", place="x")], [1.0, "Two.", TWO], uses("go", place="x")),
    ],
)
def test_whichever_speaks_first_and_the_other_is_paid_for(
    first: list[Step], second: list[Step], wins: End
) -> None:
    """And nothing that the other said is ever seen."""
    a = _Asked(first, second)
    his, other = (first, second) if first[-1] == wins else (second, first)
    asks(a, [x for x in his if isinstance(x, str | End)])
    assert a.at == [0.0, 1.5] and a.ended == [other[-1]]


def test_without_room_for_it_theres_no_second() -> None:
    a = _Asked([3.0, "One.", ONE], room=False)
    asks(a, ["One.", ONE])
    assert a.at == [0.0]


def test_if_one_breaks_its_up_to_the_other() -> None:
    a = _Asked([2.0, GONE], [1.0, "Two.", TWO])
    asks(a, ["Two.", TWO])
    assert a.ended == [GONE]
    b = _Asked([3.0, "One.", ONE], [0.1, BUSY])
    asks(b, ["One.", ONE])
    assert b.ended == [BUSY]


@pytest.mark.parametrize("each", [[[1.0, BUSY]], [[2.0, GONE], [1.0, BUSY]]])
def test_if_none_can_be_reached_that_comes_out(each: list[list[Step]]) -> None:
    a = _Asked(*each)
    with pytest.raises(Unreachable) as e:
        asks(a)
    assert e.value is BUSY and len(a.at) == len(each)  # and none after a quick no


def test_once_it_has_begun_the_other_is_no_help() -> None:
    a = _Asked([3.0, "One.", ONE], [0.1, "Two.", 1.0, GONE])
    with pytest.raises(Unreachable):
        asks(a)


def test_a_fault_in_the_program_comes_out() -> None:
    async def breaks() -> AsyncGenerator[str | End]:
        yield str(1 / 0)

    async def f() -> None:
        spare = Spare(1.5, lambda: True, lambda _: None, set())
        with pytest.raises(ZeroDivisionError):
            async for _ in either(breaks, spare):
                pass

    run(f())


@pytest.mark.parametrize(("after", "open_"), [(1.0, 1), (2.0, 2), (3.0, 1)])
def test_given_up_none_is_left_open(after: float, open_: int) -> None:
    async def f() -> None:
        a = _Asked([60.0, "One.", ONE], [1.0, "Two.", 60.0, TWO])

        async def reads() -> None:
            async for _ in a.answer():
                pass

        reading = asyncio.create_task(reads())
        await asyncio.sleep(after)
        assert len(a.at) - len(a.closed) == (2 if after > 1.5 else 1)
        reading.cancel()
        await asyncio.wait([reading])
        assert len(a.closed) == open_
        await asyncio.sleep(UNUSED)  # the one that wasn't used is read for as long
        assert len(a.closed) == len(a.at) and a.ended == []

    run(f())


@pytest.mark.parametrize("takes", [10.0, 60.0])
def test_one_unused_answer_at_a_time_and_not_for_ever(takes: float) -> None:
    async def f() -> None:
        a = _Asked([takes, ONE], [1.0, "Two.", TWO], [5.0, ONE], [5.0, ONE], [1.0, TWO])
        assert await a.all() == ["Two.", TWO] and len(a.going) == 1
        assert await a.all() == [ONE] and len(a.at) == 3  # asked once, however slow
        await asyncio.sleep(UNUSED)
        assert not a.going and sorted(a.closed) == [0, 1, 2]
        assert a.ended == ([ONE] if takes < UNUSED else [])
        assert await a.all() == [TWO] and len(a.at) == 5

    run(f())


# ---- in his mind ----


def slow(
    folder: Path, f: Callable[[Alone], Awaitable[None]], *second: Step, **how: Any
) -> None:
    async def all_of_it(h: Alone) -> None:
        h.claude.second_tries = [[*second]] if second else []
        await f(h)

    alone(folder, all_of_it, **how)


def _spent(h: Alone) -> float:
    return h.store.spent(h.now().date().isoformat())


def test_somebody_waits_no_longer_than_for_the_second(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(5.0, "One.")
        h.claude.answers("Three.")
        await h.called()
        await h.says("what is a snail")
        assert h.but_hum == ["Two."] and h.turn.ended == Ended.ANSWERED
        assert h.claude.asked == h.claude.asked_again
        assert h.logged.count("asked_again") == 1
        # What he said is what he'll be sent, just as it came.
        await h.says("really")
        assert h.claude.asked[-1].messages[1]["content"] == TWO.content

    slow(tmp_path, f, "Two.", TWO)


def test_a_tool_is_only_used_from_the_one_that_won(tmp_path: Path) -> None:
    """Or he'd remember it twice, tell the adults twice, or drive to two places."""

    async def f(h: Alone) -> None:
        h.claude.answers(3.0, "One.", uses("go", place=h.legs.each[0]))
        await h.called()
        await h.says("go somewhere")
        await asyncio.sleep(10)
        assert h.legs.asked == [] and h.but_hum == ["Two."]

    slow(tmp_path, f, "Two.", TWO, with_legs=True)


def test_both_are_paid_for_at_what_they_cost(tmp_path: Path) -> None:
    """Also when the slow one ends long after the turn has."""

    async def f(h: Alone) -> None:
        h.claude.answers(15.0, "One.", End(Why.DONE, Usage(read=100)))
        await h.called()
        before = _spent(h)
        await h.says("what is a snail")
        await asyncio.sleep(3)
        during = _spent(h) - before  # at its worst, until that's known
        await asyncio.sleep(40)
        after = _spent(h) - before
        assert after < during
        assert h.turn.ended == Ended.ANSWERED
        assert after > cost(MIND, Usage(read=100)) + cost(MIND, USED)

    slow(tmp_path, f, "Two.", TWO)


def test_the_record_has_what_it_cost_in_the_end(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(15.0, "One.", End(Why.DONE, Usage(read=100)))
        await h.called()
        await h.says("what is a snail")
        await asyncio.sleep(3)
        first, spent = h.turn.cost, _spent(h)
        await asyncio.sleep(40)
        last = h.turn.cost
        assert first and last and last < first
        assert last - first == pytest.approx(_spent(h) - spent)

    slow(tmp_path, f, "Two.", TWO)


def test_also_if_they_went_on_meanwhile(tmp_path: Path) -> None:
    """Whether that's known before the answer to all of it is over, or after."""
    costs: list[float] = []

    async def f(h: Alone, ends: float) -> None:
        h.claude.answers(ends, "One.", End(Why.DONE, Usage(read=100)))
        h.claude.answers(4.0, "Three.")
        await h.called()
        await h.hears("what is a snail")
        await h.until(lambda: h.but_hum == ["Two."])
        await h.hears_more("and a slug")
        await asyncio.sleep(40)
        assert h.but_hum == ["Two.", "Three."] and h.turn.cost
        costs.append(h.turn.cost)

    for i, ends in enumerate((6.0, 17.0)):
        slow(tmp_path / str(i), lambda h, x=ends: f(h, x), "Two.", TWO)
    assert costs[0] == pytest.approx(costs[1]) and costs[0] < 0.1


def test_when_he_stops_nothing_is_still_being_read(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(300.0, "One.")
        await h.called()
        await h.says("what is a snail")
        began = h.loop.time()
        await h.mind.close()
        assert h.claude.closed == 2 and h.loop.time() == began

    slow(tmp_path, f, "Two.", TWO)


@pytest.mark.parametrize(("cap", "says"), [(0.05, "One."), (0.07, "Two.")])
def test_no_second_try_without_the_money(tmp_path: Path, cap: float, says: str) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(3.0, "One.")
        await h.called()
        await h.says("what is a snail")
        assert h.but_hum == [says] and len(h.claude.asked_again) == (says == "Two.")

    slow(tmp_path, f, "Two.", TWO, cap=cap)


def test_after_a_fault_theres_one_more_try_and_no_third(tmp_path: Path) -> None:
    again = Unreachable(Trouble.BUSY, True)

    async def f(h: Alone) -> None:
        # Overloaded at once: asked again a little later, and that one never twice.
        h.claude.answers(again)
        h.claude.answers(3.0, "One.")
        await h.called()
        await h.says("what is a snail")
        assert h.claude.asked_again == [] and h.but_hum == ["One."]
        # Asked twice, and neither comes: that was all.
        h.claude.second_tries = [[again]]
        h.claude.answers(3.0, again)
        n = len(h.claude.asked)
        await h.says("really")
        assert len(h.claude.asked) == n + 1 and len(h.claude.asked_again) == 1
        assert h.home.lines[Line.NO_CONNECTION] in h.heard

    alone(tmp_path, f)


def test_to_his_light_its_one_call(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(LONG + 5, GONE)
        await h.called()
        await h.says("what is a snail")
        await asyncio.sleep(20)
        assert h.lights == [Health.OK]

    slow(tmp_path, f, "Two.", TWO)


def test_typed_to_he_never_asks_twice(tmp_path: Path) -> None:
    """There he has the time, and his pass from typing was for that."""
    w = World(tmp_path)
    w.claude.answers(3.0, "One.")
    w.type("hello")
    assert w.said == ["One."] and w.claude.asked_again == []
    w.close()
