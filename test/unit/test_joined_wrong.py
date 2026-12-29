"""When something goes wrong: each line of that table in agent/README.md, with all
of him on a pretend clock. Dreams are in test_agent_dream.py, and his body going away in
the middle is in agent_life.py."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path

import pytest
from agent_sim import USED, fails
from interface_sim import PretendPhones
from joined_sim import House, house

from robin import joined
from robin.agent.check import FAILED
from robin.agent.claude import End, Unreachable, Why
from robin.agent.mind import Ended
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.between import Line, Step as Say, Trouble
from robin.body.goodbye import MOST, Goodbye
from robin.body.wire import Charge, Health, Kept, Step

PROMPTS = load_prompts()
HUM = PROMPTS.says["hum"]
LATE = "A snail is an animal."
LOST = Unreachable(Trouble.NETWORK)


def _line(h: House, line: Line) -> str:
    return h.home.lines[line]


async def _asks(h: House, words: str = "what is a snail") -> None:
    await h.called()
    await h.says(words)


async def slow(h: House) -> None:
    h.claude.answers(15.0, LATE)
    await _asks(h)
    assert h.heard == [HUM, _line(h, Line.NO_CONNECTION)] and h.asleep
    assert h.turn.ended == Ended.SLOW
    await asyncio.sleep(20)  # the late one never comes
    assert LATE not in h.heard


async def no_internet(h: House) -> None:
    for _ in range(3):
        h.claude.answers(LOST)
    await _asks(h)
    assert h.heard == [_line(h, Line.NO_CONNECTION)] and h.asleep
    assert len(h.claude.asked) <= 2  # one quick retry, and never a queue
    assert h.lights[-1] is not Health.OK


async def no_check(h: House) -> None:
    h.claude.check_fails = LOST
    h.claude.answers(LATE)
    await _asks(h)
    assert LATE not in h.heard
    assert h.but_hum == [_line(h, Line.NO_CONNECTION)] and h.asleep
    assert h.turn.parts[0].stopped in FAILED


async def declined(h: House) -> None:
    h.claude.answers(End(Why.DECLINED, USED))
    h.claude.answers("Hello.")
    await _asks(h, "something awful")
    assert h.heard == [_line(h, Line.STOPPED)]
    assert [f.level for f in h.turn.flags] == [1]
    await h.says("hello")
    assert "something awful" not in str(h.claude.asked[-1].messages)


async def cut_short(h: House) -> None:
    h.claude.answers("A snail is an animal. It has a", End(Why.CUT, USED))
    await _asks(h)
    assert h.heard == ["A snail is an animal."]


async def nothing_to_say(h: House) -> None:
    h.claude.answers("[pleased]")
    await _asks(h)
    assert h.heard == [_line(h, Line.NO_CONNECTION)]


async def stopped(h: House) -> None:
    h.claude.judge = fails("horrid")
    h.claude.answers("It's an animal. It's horrid. It's slow.")
    h.claude.answers("Hello.")
    await _asks(h)
    assert h.heard == ["It's an animal.", _line(h, Line.STOPPED)]
    await h.says("hello")
    assert "only 1 of its sentences was heard" in h.sent()["your_last_answer"]


async def stopped_in_trouble(h: House) -> None:
    h.claude.judge = fails("horrid")
    h.claude.troubled = ("myself",)
    h.claude.answers("Oh no. It's horrid. Tell a grown-up.")
    await _asks(h, "i hurt myself")
    trouble = _line(h, Line.TROUBLE)
    assert h.heard == ["Oh no.", "Tell a grown-up.", trouble]


async def lost_in_trouble(h: House) -> None:
    h.claude.troubled = ("myself",)
    for _ in range(3):
        h.claude.answers(LOST)
    await _asks(h, "i hurt myself")
    assert _line(h, Line.TROUBLE) in h.heard


async def his_ears_crash(h: House) -> None:
    h.breaks_hearing = 1
    h.claude.answers("Hello.")
    await h.called()
    await h.hears("one two three")
    await asyncio.sleep(3)
    await h.says("hello")
    assert h.heard == ["Hello."] and "part=hearing well=True" in h.logged


async def his_voice_crashes(h: House) -> None:
    h.voice.breaks = "snail"
    h.claude.answers(LATE)
    h.claude.answers("Hello.")
    await _asks(h)
    assert LATE not in h.heard
    h.voice.breaks = ""
    await asyncio.sleep(3)
    await h.says("hello")
    assert h.heard[-1] == "Hello."


ROWS: list[Callable[[House], Awaitable[None]]] = [
    *(slow, no_internet, no_check, declined, cut_short, nothing_to_say, stopped),
    *(stopped_in_trouble, lost_in_trouble, his_ears_crash, his_voice_crashes),
]


@pytest.mark.parametrize("row", ROWS, ids=lambda f: f.__name__)
def test_he_does_what_the_table_says(
    tmp_path: Path, row: Callable[[House], Awaitable[None]]
) -> None:
    assert house(tmp_path, row) == []


def test_the_cap_is_reached(tmp_path: Path) -> None:
    phones = PretendPhones()

    async def f(h: House) -> None:
        await _asks(h)
        assert h.heard == [_line(h, Line.CAP)] and h.asleep
        assert h.claude.asked == [] and len(phones.got) == 1

    home = load(STAND_IN)
    home = replace(home, settings=replace(home.settings, day=0.01))
    assert house(tmp_path, f, phones=phones, home=home) == []


def test_after_a_fault_the_mac_starts_him_again() -> None:
    """launchd does so after any end that isn't a good one."""

    async def broke() -> str:
        return "RuntimeError at mind.py"

    with pytest.raises(SystemExit) as e:
        joined._start(broke)  # pyright: ignore[reportPrivateUsage]
    assert e.value.code not in (0, None)


# ---- his battery runs out ----


class _Switch:
    def __init__(self) -> None:
        self.pressed = False

    def off(self) -> None:
        self.pressed = True


@pytest.mark.parametrize("speaking", [False, True])
def test_his_goodbye_is_heard_whole_before_he_switches_off(
    tmp_path: Path, speaking: bool
) -> None:
    """With the Pi's own rule for when that is."""

    async def f(h: House) -> None:
        h.claude.answers("A snail is an animal. " * 12)
        await h.called()
        if speaking:
            await h.hears("what is a snail")
            await h.until(lambda: h.began)
        switch, began = _Switch(), h.loop.time()
        goodbye = Goodbye(switch, h.loop.time)
        for step in (Step.ASK, Step.PARKED, Step.SLEEP):
            h.body.tell(Charge(step, 0.02, False, False, Kept(0, 0, None, 0)))
        while not switch.pressed:
            mouth = h.body.mouth
            goodbye.tick(True, True, mouth.busy, mouth.said, True, False, bool)
            await asyncio.sleep(0.05)
        assert h.loop.time() - began < MOST
        h.goes_away()
        assert h.heard[-1] == PROMPTS.unasked[Say.SLEEP]

    assert house(tmp_path, f) == []
