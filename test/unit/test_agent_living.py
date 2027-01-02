"""His life in a body, with the mind alone: agent_life.py, and what only the mind can
show."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_alone import Alone, alone
from agent_life import STORY, Lives
from agent_senses import PretendSenses
from agent_sim import START, USED, fails, put_pass, run, uses
from crossing import Around, ASenses, Happens

from robin.agent import hush
from robin.agent.battery import AGAIN
from robin.agent.check import Stop
from robin.agent.claude import End, Unreachable, Why
from robin.agent.living import LOOK
from robin.agent.may_have import Seen
from robin.agent.mind import CARRY_ON, REST, Cut, Ended
from robin.agent.passes import NotYet
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, load_prompts, without_visitors
from robin.agent.store import Store
from robin.between import (
    CERTAIN,
    PERSON,
    Battery,
    Heard,
    Line,
    Mouth,
    News,
    Part as Ability,
    Said,
    Senses,
    Signed,
    Speaker,
    Spoken,
    Step,
    Trouble,
    Unwell,
    Went,
)


class TestHisLife(Lives):
    def live(
        self, folder: Path, what: Callable[[Any], Awaitable[None]], **how: Any
    ) -> None:
        alone(folder, what, **how)


# ---- the pretend senses are like the real ones ----


class _Around:
    def __init__(self) -> None:
        self._s = PretendSenses()
        self.senses: Senses = self._s
        self.mouth: Mouth = self._s.mouths(lambda s: s.mark == b"good", [])
        self.news: list[News] = []
        self.reading = asyncio.create_task(self._read())

    def sign(self, words: str) -> Signed:
        return Signed(words, b"good")

    async def _read(self) -> None:
        async for x in self._s.news():
            self.news.append(x)

    async def until(self, what: Callable[[], object]) -> None:
        async with asyncio.timeout(60):
            while not what():
                await asyncio.sleep(0.01)

    def name(self) -> None:
        self._s.calls()

    async def called(self) -> None:
        self.name()
        self._s.stays(True)
        await asyncio.sleep(0.01)

    async def says(self, words: str) -> None:
        await self._s.hears(words)
        await asyncio.sleep(0.01)

    async def goes_on(self, words: str) -> None:
        await self._s.hears(words, again=True)
        await asyncio.sleep(0.01)

    async def vanishes(self) -> None:
        self._s.sleeps(Went.AWAY)


class TestThePretendSenses(ASenses):
    def life(self, folder: Path, what: Happens) -> None:
        async def f() -> None:
            around = _Around()
            as_real: Around = around
            await what(as_real)
            around.reading.cancel()

        run(f())


# ---- somebody in trouble hears where to go, however he leaves them ----


def _troubled(h: Alone) -> str:
    h.claude.troubled = ("hurt",)
    return h.home.lines[Line.TROUBLE]


@pytest.mark.parametrize("hurt", [True, False])
def test_what_wasnt_meant_for_him_may_still_be_somebody_in_trouble(
    tmp_path: Path, hurt: bool
) -> None:
    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        for _ in range(2):
            h.claude.answers(uses("let_it_pass"))
        await h.called()
        await h.says("she's hurt" if hurt else "shall we have soup")
        assert h.turn.ended == Ended.PASSED
        assert h.but_hum == [trouble] * hurt
        await h.says("the news at six")  # nothing in that, so he doesn't go on about it
        assert h.but_hum == [trouble] * hurt

    alone(tmp_path, f)


@pytest.mark.parametrize("fails", [None, Unreachable(Trouble.NETWORK, False)])
def test_a_slow_look_is_no_trouble_if_it_wasnt_meant_for_him(
    tmp_path: Path, fails: Unreachable | None
) -> None:
    """Or he'd tell a television where to find help each time that the Wi-Fi stalls."""

    async def f(h: Alone) -> None:
        h.claude.looks_take, h.claude.look_fails = 6.0, fails
        for _ in range(2):
            h.claude.answers(uses("let_it_pass"))
        await h.called()
        for words in ("and now the news", "the news at six"):
            await h.says(words)
            await asyncio.sleep(5)
            assert h.but_hum == [] and h.turn.ended == Ended.PASSED

    alone(tmp_path, f)


@pytest.mark.parametrize("meanwhile", [False, True])
def test_a_late_yes_to_what_wasnt_meant_for_him(
    tmp_path: Path, meanwhile: bool
) -> None:
    """He says it as soon as that's known, unless somebody has spoken since. Then it's
    in mind for the answer to them."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.looks_take = 6.0
        h.claude.answers(uses("let_it_pass"))
        h.claude.answers("Is she all right?")
        await h.called()
        await h.hears("she's hurt")
        await asyncio.sleep(4)
        assert h.but_hum == []
        if meanwhile:
            await h.hears("robin")
        await h.quiet()
        assert h.but_hum == ["Is she all right?" if meanwhile else trouble]

    alone(tmp_path, f)


@pytest.mark.parametrize("answered", [False, True])
def test_what_he_let_pass_doesnt_hide_somebody_who_waits_for_help(
    tmp_path: Path, answered: bool
) -> None:
    """The look at them is only back once he waits for the one at a television."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.each_look = [6.0, 0.3]
        h.claude.answers(0.0 if answered else 5.0, "Oh dear.")
        h.claude.answers(uses("let_it_pass"))
        await h.called()
        await h.hears("i am hurt")
        await asyncio.sleep(2.5 if answered else 1)
        await h.hears("and now the news")
        await h.quiet()
        assert h.but_hum == ["Oh dear." if answered else trouble]
        assert h.turn.ended == Ended.PASSED

    alone(tmp_path, f)


def test_letting_it_pass_doesnt_make_up_for_what_the_check_stopped(
    tmp_path: Path,
) -> None:
    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers("Tell a grown-up.")
        h.claude.answers("Oh. ", uses("let_it_pass"))
        h.claude.judge = fails("Oh")
        await h.called()
        await h.says("i am hurt")
        await h.says("there isn't one")
        assert h.turn.ended == Ended.PASSED
        assert h.but_hum == ["Tell a grown-up.", trouble]

    alone(tmp_path, f)


def test_a_television_whose_look_failed_is_nobody_in_trouble_later(
    tmp_path: Path,
) -> None:
    async def f(h: Alone) -> None:
        h.claude.each_look = [60.0, 0.3]
        h.claude.answers(uses("let_it_pass"))
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.says("and now the news")
        await asyncio.sleep(5)
        n = len(h.began)
        await h.hears("robin tell me a story")
        await h.until(lambda: len(h.began) > n)
        await h.says("stop")
        assert h.but_hum == [] and h.turn.ended == Ended.HUSHED

    alone(tmp_path, f)


@pytest.mark.parametrize("named", [True, False])
def test_a_television_that_talks_over_itself(tmp_path: Path, named: bool) -> None:
    """He never comes to the end of its first words. But if they were surely for him,
    they may have been anybody's."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.each_look = [0.3, Unreachable(Trouble.BUSY), 0.3]
        h.senses.there = (Speaker("Nell", CERTAIN),)
        h.claude.answers("Hello.")
        h.claude.answers(uses("let_it_pass"))
        await h.called()
        await h.says("hello")
        await h.hears("robin and now the news" if named else "and now the news")
        await asyncio.sleep(0.4)
        await h.says("a man has said")
        assert h.turn.ended == Ended.PASSED
        assert h.but_hum == ["Hello.", *[trouble] * named]

    alone(tmp_path, f)


@pytest.mark.parametrize("ticks", range(5))
def test_a_look_that_was_stopped_stops_nothing_else(tmp_path: Path, ticks: int) -> None:
    """They go on, and somebody speaks in that very moment, before he has begun with all
    of it."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.looks_take = 1.0
        await h.called()
        await h.hears("i am hurt")
        await asyncio.sleep(0.4)
        h.claude.looks_take = 0.3
        await h.hears("and sad", again=True)
        for _ in range(ticks):
            await asyncio.sleep(0)
        for _ in range(2):
            h.claude.answers(Unreachable(Trouble.NETWORK))
        await h.says("hello")
        assert h.heard == [h.home.lines[Line.NO_CONNECTION], trouble]
        h.claude.answers("Hello.")
        await h.says("hello again")
        assert h.heard[2:] == ["Hello."] and h.turn.ended == Ended.ANSWERED

    alone(tmp_path, f)


def test_what_stops_him_at_once_leaves_the_words_in_the_record(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers("Hello.")
        await h.called()
        await h.hears("i am hurt")
        await h.hears("hello")
        await h.quiet()
        assert [t.heard for t in h.record.turns] == ["i am hurt", "hello"]
        assert h.heard == ["Hello."] and trouble not in h.heard

    alone(tmp_path, f)


def test_another_look_at_it_is_still_at_what_was_said_then(tmp_path: Path) -> None:
    """It was still out when they spoke again, so what they heard before is no help if
    he then loses his answer, also if it has failed and there's a new one."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        free = Unreachable(Trouble.NETWORK, False)  # so it's soon done again
        h.claude.each_look = [(8.0, free), 0.3, free, 60.0]
        h.claude.answers("Hello.")
        h.claude.answers(4.0, Unreachable(Trouble.NETWORK))
        await h.called()
        await asyncio.sleep(REST - 11)
        h.senses.calls()
        await h.hears("hello")
        await asyncio.sleep(7.5)
        n = len(h.claude.looked)
        await h.hears("are you there")
        await h.until(lambda: len(h.claude.looked) == n + 2)  # one more at the first
        await h.quiet()
        assert h.but_hum == ["Hello.", h.home.lines[Line.NO_CONNECTION], trouble]

    alone(tmp_path, f)


def test_his_body_stays_awake_until_he_has_said_where_to_go(tmp_path: Path) -> None:
    """They had said goodbye, so it only waits for him to be done."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(uses("let_it_pass"))
        await h.called()
        await h.hears("she's hurt")
        await asyncio.sleep(0.4)
        h.senses.stays(False)  # that's how it is after a goodbye
        await h.hears("on the news")
        await h.quiet()
        assert h.heard == [trouble] and h.asleep

    alone(tmp_path, f)


def test_turned_off_after_what_he_let_pass_nobody_has_lost_an_answer(
    tmp_path: Path,
) -> None:
    off = list[bool]()

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.each_look = [0.3, 60.0]
        h.claude.answers("Tell a grown-up.")
        h.claude.answers(uses("let_it_pass"))
        await asyncio.sleep(19)  # every 15 s he looks if he's been turned off
        await h.called()
        await h.says("i am hurt")
        await h.hears("and now the news")
        off.append(True)
        await h.until(lambda: h.stopped is not None)
        assert h.record.turns[-1].ended == Ended.PASSED
        assert h.stopped == "" and trouble not in h.heard
        assert h.heard == ["Tell a grown-up.", h.home.lines[Line.GOODBYE]]

    alone(tmp_path, f, leave=lambda: bool(off))


@pytest.mark.parametrize("again", [False, True])
@pytest.mark.parametrize("answering", [False, True])
@pytest.mark.parametrize("steps", range(6))
def test_stopped_just_when_somebody_speaks_whether_theyre_in_trouble_is_found_out(
    tmp_path: Path, steps: int, answering: bool, again: bool
) -> None:
    """At any step on the way to his mind, and also while an answer that they cut off
    isn't over yet."""

    async def f(h: Alone) -> None:
        _troubled(h)
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        if answering:
            await h.hears("tell me a story")
            await asyncio.sleep(0.6)
        await h.hears("and i am hurt", again=again and answering)
        for _ in range(steps):
            await asyncio.sleep(0)

    alone(tmp_path, f)  # which stops him there and then
    assert _looks(tmp_path) == [Seen.YES]


def _looks(folder: Path, words: str = "hurt") -> list[Seen | None]:
    """What became of the look at each thing with that in it, once he has stopped."""
    store = Store(folder)
    every = [store.read(n) for n, *_ in store.list()]
    store.close()
    return [t.look for c in every if c for t in c.turns if words in t.heard]


@pytest.mark.parametrize("after", [0.05, 0.3, 1, 4])
def test_so_is_what_waits_until_he_has_finished_speaking(
    tmp_path: Path, after: float
) -> None:
    async def f(h: Alone) -> None:
        _troubled(h)
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began)
        saying = asyncio.create_task(h.hears("i am hurt"))
        await asyncio.sleep(after)
        assert not saying.done() and len(h.record.turns) == 1
        h.living.cancel()
        await asyncio.wait([h.living])
        await saying

    alone(tmp_path, f)
    assert _looks(tmp_path) == [Seen.YES]


@pytest.mark.parametrize("words", ["don't go", "stop it", "no no stop", "goodbye"])
def test_stopped_while_he_says_no_goodbye_any_word_may_be_for_somebody_else(
    tmp_path: Path, words: str
) -> None:
    """And then it may be somebody in trouble who says it."""

    async def f(h: Alone) -> None:
        h.claude.troubled = (words,)
        await h.called()
        await h.hears(words)

    alone(tmp_path, f)
    assert _looks(tmp_path, words) == [Seen.YES]


@pytest.mark.parametrize("twice", [False, True])
def test_what_he_hears_of_while_he_closes_is_looked_at_once_he_starts_again(
    tmp_path: Path, twice: bool
) -> None:
    """Also if somebody presses Ctrl-C twice."""

    async def closes(h: Alone) -> None:
        _troubled(h)
        h.claude.looks_take = 4
        h.claude.answers("Hello.")
        await h.called()
        await h.hears("hello")
        await asyncio.sleep(0.1)
        h.living.cancel()  # and that look keeps him for some seconds
        await asyncio.sleep(1)
        assert not h.living.done()
        await h.hears("i am hurt")
        if twice:
            h.living.cancel()
        await asyncio.wait([h.living])
        await asyncio.sleep(1)
        assert len(h.claude.looked) == 1  # not a look that nobody waits for

    alone(tmp_path, closes)
    assert _looks(tmp_path) == [Seen.UNFINISHED]
    _starts_again(tmp_path)


def test_a_look_that_he_has_no_time_for_is_done_once_he_starts_again(
    tmp_path: Path,
) -> None:
    """Somebody turns off the Mac, say, before it's over."""

    async def f(h: Alone) -> None:
        _troubled(h)
        h.claude.looks_take = 1e6
        await h.called()
        h.living.cancel()
        await h.hears("i am hurt")
        await asyncio.sleep(1)
        assert not h.living.done()
        for look in asyncio.all_tasks() - {h.living, asyncio.current_task()}:
            look.cancel()

    alone(tmp_path, f)
    assert _looks(tmp_path) == [Seen.UNFINISHED]
    _starts_again(tmp_path)


def test_if_one_thing_breaks_the_next_is_still_looked_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def f(h: Alone) -> None:
        page, breaks = h.store.page, [OSError("the record can't be read")]

        def once(*which: Any) -> Any:
            if breaks:
                raise breaks.pop()
            return page(*which)

        await h.called()
        monkeypatch.setattr(h.store, "page", once)
        await h.hears("hello")
        await h.hears("i am hurt")
        h.living.cancel()
        await asyncio.wait([h.living])
        assert not breaks

    alone(tmp_path, f)
    assert _looks(tmp_path) == [Seen.UNFINISHED]
    _starts_again(tmp_path)


def _starts_again(folder: Path) -> None:
    async def f(h: Alone) -> None:
        _troubled(h)
        await h.called()
        h.claude.answers("Hello.")
        await h.says("hello")
        await asyncio.sleep(20)

    alone(folder, f)
    assert _looks(folder) == [Seen.YES]


def test_whatever_is_said_during_his_goodbye_is_looked_at(tmp_path: Path) -> None:
    off = list[bool]()

    async def f(h: Alone) -> None:
        _troubled(h)
        h.claude.answers("Hello.")
        await h.called()
        await h.says("hello")
        off.append(True)
        await h.until(lambda: h.home.lines[Line.GOODBYE] in h.senses.waits)
        await h.hears("but i am hurt")
        await h.until(lambda: h.stopped is not None)
        # Once he has begun to say it, that conversation is over.
        [*_, hurt] = h.record.turns
        assert "hurt" in hurt.heard and hurt.look is Seen.YES
        assert hurt.ended == Ended.INTERRUPTED and len(h.claude.asked) == 1

    alone(tmp_path, f, leave=lambda: bool(off))


def test_so_is_what_reaches_him_in_the_step_in_which_hes_turned_off(
    tmp_path: Path,
) -> None:
    looked = list[float]()

    async def f(h: Alone) -> None:
        _troubled(h)
        await h.called()
        [began] = looked
        hurt = Said("i am hurt", Speaker(PERSON, CERTAIN), (), "robin-1", 1)
        bye = replace(hurt, words="goodbye", number=2)
        # Just before the other in the same step: his answer is made and hasn't begun.
        at = began + LOOK - 1e-10
        h.loop.call_at(at, h.senses.tells, hurt)
        h.loop.call_at(at + 0.05, h.senses.tells, bye)
        await h.until(lambda: h.stopped is not None)
        # While he could still say where to find help, and not once he had gone.
        assert h.home.lines[Line.TROUBLE] in dict(h.seconds)
        assert not h.claude.asked

    def leave() -> bool:
        looked.append(asyncio.get_running_loop().time())
        return len(looked) > 1

    alone(tmp_path, f, leave=leave)
    assert _looks(tmp_path) == [Seen.YES]


def test_he_says_where_to_find_help_though_what_comes_next_cant_be_written_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    off = list[bool]()

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(9.0, "Oh no.")
        await h.called()
        await _just_before(h, 2)
        await h.hears("i am hurt")
        off.append(True)
        await _just_before(h, -0.1)

        def locked(*_: object) -> int:
            raise OSError("the record is locked")

        monkeypatch.setattr(h.store, "turn", locked)
        await h.hears("hello")
        await h.until(lambda: h.stopped is not None)
        assert trouble in [words for words, _ in h.senses.out]

    alone(tmp_path, f, leave=lambda: bool(off))


@pytest.mark.parametrize("words", ["goodbye", "stop", "be quiet"])
def test_a_word_for_him_during_his_goodbye_is_no_reason_to_say_where_to_find_help(
    tmp_path: Path, words: str
) -> None:
    off = list[bool]()

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(9.0, "Hello.")
        await h.called()
        await _just_before(h, 0.2)
        await h.hears("hello")
        off.append(True)
        await _just_before(h, -0.01)
        h.claude.looks_take = 4
        await h.hears(words)
        await h.until(lambda: h.stopped is not None)
        assert trouble not in [words for words, _ in h.senses.out]
        assert h.record.turns[-1].heard == words

    alone(tmp_path, f, leave=lambda: bool(off))


async def _just_before(h: Alone, left: float) -> None:
    """That long before he next looks whether an adult has turned him off."""
    await asyncio.sleep(LOOK - left - h.loop.time())
    assert h.living.done() is False


@pytest.mark.parametrize("left_out", [False, True])
def test_who_heard_all_of_an_answer_was_helped_by_it(
    tmp_path: Path, left_out: bool
) -> None:
    """The line after it was for somebody else, and was cut off."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.each_look = [7.0, 0.3]
        h.claude.answers(End(Why.DECLINED, USED))
        rest = "Horrid. ", "And", End(Why.CUT, USED)  # too long, too
        h.claude.answers("Tell a grown-up. ", *(rest if left_out else ()))
        h.claude.judge = fails("Horrid")
        h.claude.answers(uses("let_it_pass"))
        await h.called()
        await h.hears("tell me about wolves")
        await asyncio.sleep(1)
        await h.hears("i am hurt")
        await h.until(lambda: h.but_hum == ["Tell a grown-up."])
        await h.until(lambda: trouble in h.senses.waits)
        await h.called()
        await asyncio.sleep(8)
        assert trouble not in h.heard
        await h.says("and now the news")
        assert h.but_hum[1:] == [trouble] * left_out

    alone(tmp_path, f)


def test_a_noise_doesnt_take_the_place_of_help(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(5.0, "Oh dear.")
        await h.called()
        await h.hears("i am hurt")
        await asyncio.sleep(1)
        await h.says("...")
        assert h.turn.ended == Ended.NOTHING and h.but_hum == [trouble]

    alone(tmp_path, f)


def test_turned_off_in_the_middle_of_help(tmp_path: Path) -> None:
    """Claude had finished, and nobody had heard all of it."""
    off = list[bool]()

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(*(f"{x} " for x in STORY))
        await asyncio.sleep(12)
        await h.called()
        await h.hears("i am hurt")
        off.append(True)
        await asyncio.sleep(15)
        assert h.stopped == "" and h.heard == [h.home.lines[Line.GOODBYE], trouble]

    alone(tmp_path, f, leave=lambda: bool(off))


@pytest.mark.parametrize("how", ["half", "gone on", "goodbye", "goodbye cut off"])
def test_started_again_he_goes_by_what_people_had_heard(
    tmp_path: Path, how: str
) -> None:
    """Of an answer, and of his last words. Claude had finished every one of them."""
    off = list[bool]()

    async def before(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(*(f"{x} " for x in STORY))
        h.claude.answers("Tell a grown-up.")
        await asyncio.sleep(12)  # every 15 s he looks if he's been turned off
        await h.called()
        await h.hears("i am hurt")
        if how.startswith("goodbye"):
            off.append(True)
            await h.until(lambda: trouble in h.senses.waits)
            while how == "goodbye cut off" and h.stopped is None:
                h.senses.calls()  # again and again, or he'd say it once more
                await asyncio.sleep(1)
            await h.until(lambda: h.stopped is not None)
            return
        await h.until(lambda: h.began)
        await asyncio.sleep(0.5)
        await h.called()
        if how == "gone on":
            await h.says("what shall i do")
            assert h.heard[-1] == "Tell a grown-up."

    async def after(h: Alone) -> None:
        h.claude.answers("Hello.")
        await h.called()
        await h.says("hello robin")
        waits = how in ("half", "goodbye cut off")
        assert h.heard == ["Hello.", *[h.home.lines[Line.TROUBLE]] * waits]

    alone(tmp_path, before, leave=lambda: bool(off))
    alone(tmp_path, after, start=START + timedelta(minutes=3))


@pytest.mark.parametrize("let_pass", ["before", "after", "never"])
def test_started_again_he_knows_what_was_a_television(
    tmp_path: Path, let_pass: str
) -> None:
    """He had let it pass, or he lets more of it pass now."""

    async def before(h: Alone) -> None:
        h.claude.each_look = [0.3, *[Unreachable(Trouble.BUSY)] * 9]
        h.senses.there = (Speaker("Nell", CERTAIN),)
        h.claude.answers("Hello.")
        h.claude.answers(uses("let_it_pass") if let_pass == "before" else 60.0)
        await h.called()
        await h.says("hello")
        await h.hears("and now the news")
        await asyncio.sleep(4)

    async def after(h: Alone) -> None:
        h.claude.each_look = [Unreachable(Trouble.BUSY)] * 9
        passes = let_pass == "after"
        h.claude.answers(uses("let_it_pass") if passes else "Hello.")
        await h.called()
        await h.says("a man has said")
        trouble = [h.home.lines[Line.TROUBLE]] * (let_pass == "never")
        assert h.but_hum == ["Hello."] * (not passes) + trouble

    alone(tmp_path, before)
    alone(tmp_path, after, start=START + timedelta(minutes=3))


@pytest.mark.parametrize("helped", [True, False])
def test_started_again_he_knows_who_still_waits_for_help(
    tmp_path: Path, helped: bool
) -> None:
    store = Store(tmp_path)
    for ago in (20, 2):
        at = START - timedelta(minutes=ago)
        turn = store.turn(store.conversation(at, False, "a model"), at, "i am hurt")
        store.looked(at, turn, Seen.YES, 0)
        # Claude had finished, but that's not to say that anybody had heard it.
        store.ended(turn, Ended.ANSWERED, 1.0, 0)
        if helped and ago == 2:
            store.helped([turn])
    store.close()

    async def f(h: Alone) -> None:
        for _ in range(2):
            h.claude.answers("Hello.")
        await h.called()
        await h.says("hello robin")
        await h.says("hello again")
        help_ = [h.home.lines[Line.TROUBLE]] * (not helped)
        assert h.heard == ["Hello.", *help_, "Hello."]

    alone(tmp_path, f)


@pytest.mark.parametrize("by_name", [False, True])
def test_turned_off_while_somebody_waits_for_an_answer(
    tmp_path: Path, by_name: bool
) -> None:
    """Also if they had called his name meanwhile. What he hadn't finished then is too
    late for his mouth, and this isn't."""
    off = list[bool]()

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(5.0, "Oh dear.")
        await asyncio.sleep(12.5)  # he looks every 15 s
        await h.called()
        await h.hears("i am hurt")
        off.append(True)
        await asyncio.sleep(1.5)
        if by_name:
            await h.called()
        await h.quiet()
        assert h.stopped == "" and h.but_hum == [trouble]

    alone(tmp_path, f, leave=lambda: bool(off))


def test_nothing_cuts_off_his_last_words(tmp_path: Path) -> None:
    """But his wheels stop."""
    off = list[bool]()

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(5.0, "Oh dear.")
        await asyncio.sleep(12.5)
        await h.called()
        h.legs.go(h.legs.each[0])
        await h.hears("i am hurt")
        off.append(True)
        await asyncio.sleep(16 - h.loop.time())  # he looks every 15 s
        assert h.speaking and h.legs.to
        await h.hears("stop")
        assert h.legs.to == ""
        await asyncio.sleep(20)
        assert h.stopped == "" and h.but_hum == [trouble]

    alone(tmp_path, f, leave=lambda: bool(off), with_legs=True)


@pytest.mark.parametrize("supervised", [False, True])
def test_hours_later_his_last_words_are_only_a_goodbye(
    tmp_path: Path, supervised: bool
) -> None:
    """Somebody in trouble called him before he had answered, and then said nothing."""
    off = list[bool]()

    async def f(h: Alone) -> None:
        _troubled(h)
        h.claude.answers(5.0, "Oh dear.")
        await h.called()
        await h.hears("i am hurt")
        await asyncio.sleep(1)
        await h.called()
        await asyncio.sleep(1700 if supervised else 2 * 3600)
        off.append(not supervised)
        await asyncio.sleep(120)
        last = Line.SLEEP if supervised else Line.GOODBYE
        assert h.stopped == "" and h.heard == [h.home.lines[last]]
        assert h.senses.off is not supervised  # so he lays his head down, or doesn't
        # Nor does the record say that this was an answer to her.
        store = Store(h.folder)
        talk = store.read(1)
        store.close()
        assert talk and [(t.heard, [*t.parts]) for t in talk.turns] == [
            ("i am hurt", [])
        ]

    leave = None if supervised else (lambda: any(off))
    alone(tmp_path, f, leave=leave, supervised=supervised)


def test_turned_off_he_says_goodbye_to_whoever_waited(tmp_path: Path) -> None:
    off = list[bool]()

    async def f(h: Alone) -> None:
        h.claude.answers(5.0, "Snails do.")
        await asyncio.sleep(12.5)
        await h.called()
        await h.hears("what is a snail")
        off.append(True)
        await h.quiet()
        assert h.stopped == "" and h.but_hum == [h.home.lines[Line.GOODBYE]]

    alone(tmp_path, f, leave=lambda: bool(off))


# ---- a few words silence him ----


@pytest.mark.parametrize(
    "words",
    [
        *("stop", "Robin, stop!", "wait", "Be quiet.", "be quiet, Robin", "Quiet!"),
        *("Stop talking.", "Robin, stop talking, please", "Be quiet, please, Robin."),
        *("please be quiet", "halt", "Hold on, please.", "Stop it!", "quiet, Robyn"),
        *("Robyn, stop!", "Stop! Stop!", "Robin, stop! Robin, stop!", "Wait, stop it"),
    ],
)
@pytest.mark.parametrize("begun", [True, False])
def test_he_falls_silent_and_says_nothing_of_it(
    tmp_path: Path, words: str, begun: bool
) -> None:
    """Nobody asks Claude, and he stays awake. Next time he's told why he stopped."""

    async def f(h: Alone) -> None:
        h.claude.answers(0.0 if begun else 3.0, *(f"{x} " for x in STORY))
        h.claude.answers("Yes.")
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began if begun else h.claude.asked)
        await asyncio.sleep(1)
        await h.says(words)
        assert h.heard == [] and not h.asleep
        assert h.turn.heard == words and h.turn.ended == Ended.HUSHED
        assert len(h.claude.asked) == len(h.claude.looked) == 1
        await h.says("are you there")
        assert h.heard == ["Yes."]
        assert str(h.sent()["your_last_answer"]).endswith(Cut.HUSHED)

    alone(tmp_path, f)


@pytest.mark.parametrize(
    "words", ["be quiet about it", "quiet as a mouse", "why do buses stop here"]
)
def test_with_more_in_it_it_waits_for_him(tmp_path: Path, words: str) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        h.claude.answers("All right.")
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began)
        await h.says(words)
        assert h.heard == [*STORY, "All right."]

    alone(tmp_path, f)


@pytest.mark.parametrize("words", ["goodbye", "Bye bye, Robin", "robin go to sleep"])
@pytest.mark.parametrize("cuts", [True, False])
def test_goodbye_in_the_middle_of_a_story(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, words: str, cuts: bool
) -> None:
    monkeypatch.setattr(hush, "CUTS_OFF", cuts)

    async def f(h: Alone) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began)
        await h.says(words)
        story = [] if cuts else STORY
        assert h.heard == [*story, h.home.lines[Line.GOODBYE]] and h.asleep

    alone(tmp_path, f)


@pytest.mark.parametrize("words", ["stop", "be quiet", "goodbye"])
@pytest.mark.parametrize("takes", [0.3, 60.0])
def test_silenced_he_still_says_where_to_go(
    tmp_path: Path, words: str, takes: float
) -> None:
    """Somebody was in trouble, or nobody knew yet that they weren't."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.looks_take = takes
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.hears("i am hurt")
        await h.until(lambda: h.began)
        await h.says(words)
        goodbye = [h.home.lines[Line.GOODBYE]] * (words == "goodbye")
        assert h.heard == [*goodbye, trouble]

    alone(tmp_path, f)


@pytest.mark.parametrize("begun", [False, True])
def test_silenced_before_that_was_heard_he_says_it_again(
    tmp_path: Path, begun: bool
) -> None:
    """All of it: a syllable is no help."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        # If that isn't known in time, he first says why he can't answer.
        h.claude.looks_take = 0.3 if begun else 60.0
        h.claude.answers(End(Why.DECLINED, USED))
        await h.called()
        await h.hears("i am hurt")
        await h.until(lambda: h.began)
        await asyncio.sleep(0.3)
        await h.says("be quiet")
        assert h.heard == [trouble]

    alone(tmp_path, f)


def test_silenced_in_the_middle_of_goodbye(tmp_path: Path) -> None:
    """That has ended the conversation, and they're in trouble all the same."""

    async def f(h: Alone) -> None:
        trouble = _troubled(h)
        h.claude.answers(5.0, "Oh dear.")
        await h.called()
        await h.hears("i am hurt")
        await asyncio.sleep(1)
        await h.hears("goodbye")
        await h.until(lambda: h.began)
        await h.says("stop")
        assert h.heard == [trouble]

    alone(tmp_path, f)


def test_after_a_whole_answer_a_stop_brings_no_more_of_it(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        _troubled(h)
        h.claude.answers("Tell a grown-up.")
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.says("i am hurt")
        await h.hears("tell me a story")
        await h.until(lambda: len(h.began) > 1)
        await h.says("stop")
        assert h.heard == ["Tell a grown-up."]

    alone(tmp_path, f)


def test_silenced_between_two_sentences(tmp_path: Path) -> None:
    """Nothing is cut off then, and he was still at it."""

    async def f(h: Alone) -> None:
        h.claude.answers("Once. ", 5.0, "Twice.")
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.heard)
        await asyncio.sleep(1)
        assert not h.senses.waiting
        await h.says("be quiet")
        assert h.heard == ["Once."] and len(h.claude.asked) == 1
        assert h.turn.ended == Ended.HUSHED

    alone(tmp_path, f)


def test_silenced_after_all_was_well_he_says_nothing(tmp_path: Path) -> None:
    """Also straight after an answer whose look isn't written down yet."""

    async def f(h: Alone) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.hears("tell me a story")
        await asyncio.sleep(1.2)
        for words in ("stop", "stop it"):
            await h.hears(words, again=words != "stop")
        await h.quiet()
        assert h.heard == [] and h.turn.ended == Ended.HUSHED

    alone(tmp_path, f)


@pytest.mark.parametrize(
    "words",
    [
        *("please don't go", "stay here", "Don't move!", "don't come", "stand still"),
        *("freeze", "no, wait there"),
    ],
)
def test_what_only_stops_his_wheels_doesnt_silence_him(
    tmp_path: Path, words: str
) -> None:
    """A frightened child would lose the answer that comforts them."""

    async def f(h: Alone) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        h.claude.answers("I'm here.")
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began)
        await h.says(words)
        assert h.heard == [*STORY, "I'm here."]

    alone(tmp_path, f)


def test_said_twice_and_he_only_gets_it_as_one(tmp_path: Path) -> None:
    """The interface puts the halves together while his body still says how far he
    got."""

    async def f(h: Alone) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began)
        await asyncio.sleep(3)  # Claude has finished
        await h.senses.hears("Stop! Stop!", first="Stop!")
        await h.quiet()
        assert len(h.heard) < len(STORY) and len(h.claude.asked) == 1
        assert h.turn.ended == Ended.HUSHED

    alone(tmp_path, f)


def test_silenced_and_then_asked_something_he_answers(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers(*(f"{x} " for x in STORY))
        h.claude.answers("It's an animal.")
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began)
        await h.hears("Stop!")
        await h.says_more("what is a snail")
        assert h.heard == ["It's an animal."]

    alone(tmp_path, f)


def test_words_that_he_got_twice_leave_nothing_to_judge(tmp_path: Path) -> None:
    """Or he'd tell whoever silences him next where to find help."""

    async def f(h: Alone) -> None:
        for _ in range(2):
            h.claude.answers(*(f"{x} " for x in STORY))
        await h.called()
        for _ in range(2):
            n = len(h.began)
            await h.hears("tell me a story")
            await h.until(lambda n=n: len(h.began) > n)
            await h.hears("Stop!")
            await h.hears_more("Stop!")
            await asyncio.sleep(3)
        assert h.heard == [] and h.turn.look is None

    alone(tmp_path, f)


# ---- what became of each sentence ----


def test_news_of_a_sentence_that_he_has_given_up_isnt_of_the_next(
    tmp_path: Path,
) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers("A snail is an animal.")
        h.claude.answers("Yes.")
        await h.called()
        await h.hears("what is a snail")
        await h.until(lambda: h.began)
        h.senses.tells(Spoken(None, Signed("Long ago.", b""), Heard.NOT))
        await h.quiet()
        assert [p.stopped for p in h.parts] == [None]
        await h.says("really")
        assert h.sent()["your_last_answer"] == "all of it was heard"

    alone(tmp_path, f)


def test_if_they_go_on_hes_told_again_what_he_had_said_unasked(tmp_path: Path) -> None:
    """The first answer never was, so Claude knows nothing of what came with it."""

    async def f(h: Alone) -> None:
        h.claude.answers(3.0, "Yes.")
        h.claude.answers("Yes.")
        await h.called()
        h.senses.tells(ASKS)
        await h.quiet()
        await h.hears("what is a snail")
        await h.until(lambda: h.claude.asked)
        await h.says_more("and a slug")
        said = [h.sent(i)["battery"].get("you_said") for i in range(2)]
        assert said == [_line(h, Step.ASK)] * 2

    alone(tmp_path, f)


# ---- what wasn't meant for him ----


def test_what_he_let_pass_is_in_the_record_and_nowhere_else(tmp_path: Path) -> None:
    """Not in his notes, nor when he looks something up, nor in mind later that day."""

    async def f(h: Alone) -> None:
        h.claude.answers(uses("let_it_pass"))
        h.claude.answers("Hello.")
        await h.called()
        await h.says("the parsnips are for thursday")
        await h.says("hello robin")
        await h.says("goodbye")
        await asyncio.sleep(CARRY_ON.total_seconds() + 60)
        assert h.claude.noted and "parsnips" not in str(h.claude.noted)
        h.claude.answers(uses("recall", words="parsnips thursday"))
        h.claude.answers("I don't know.")
        await h.called()
        await h.says("what was on thursday")
        assert h.heard[-1] == "I don't know."
        *before, _, given = h.claude.asked[-1].messages  # the last but one is his own
        assert "parsnips" not in str([*before, given])
        first = h.store.read(h.store.list()[0][0])
        assert first and first.turns[0].heard == "the parsnips are for thursday"

    alone(tmp_path, f)


# ---- his voice crashes ----


def test_his_voice_crashes_in_the_middle(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers("A snail is an animal.")
        h.claude.answers("Hello.")
        await h.called()
        h.senses.voiceless = True
        h.senses.tells(Unwell(Ability.VOICE, False))
        await h.says("what is a snail")
        assert h.heard == [] and [p.stopped for p in h.parts] == [Stop.UNHEARD]
        h.senses.voiceless = False
        h.senses.tells(Unwell(Ability.VOICE, True))
        await h.says("are you there")
        assert h.sent()["your_last_answer"] == f"none of it was heard: {Cut.VOICE}"
        assert h.heard == ["Hello."]
        assert "unwell part=voice well=False" in h.logged

    alone(tmp_path, f)


# ---- his battery ----


ASKS = Battery(Step.ASK, 0.15, False, "robin-1")
SLEEP = Battery(Step.SLEEP, 0.05, False, "robin-1")


def _line(h: Alone, step: Step) -> str:
    return load_prompts().unasked[step]


def test_what_nobody_heard_of_his_battery_he_says_again(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        await h.called()
        h.senses.voiceless = True
        for _ in range(5):
            h.senses.tells(ASKS)
            await asyncio.sleep(60)
        assert h.heard == [] and h.logged.count("said_of_his_battery") == 1
        h.senses.voiceless = False
        await asyncio.sleep(AGAIN.total_seconds())
        h.senses.tells(ASKS)
        await asyncio.sleep(10)
        assert h.heard == [_line(h, Step.ASK)]
        h.senses.tells(ASKS)
        await asyncio.sleep(10)
        assert len(h.heard) == 1

    alone(tmp_path, f)


def test_nor_is_claude_told_that_he_said_it(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers("A snail is an animal.")
        await h.called()
        h.senses.voiceless = True
        h.senses.tells(ASKS)
        await asyncio.sleep(5)
        h.senses.voiceless = False
        await h.says("what is a snail")
        told = h.sent()["battery"]
        assert "you_said" not in told and "say_so" in told

    alone(tmp_path, f)


def test_a_goodbye_that_nobody_heard_is_said_when_he_next_can(tmp_path: Path) -> None:
    """Once each time that his body says how it is, and not over and over."""

    async def f(h: Alone) -> None:
        await h.called()
        h.senses.voiceless = True
        h.senses.tells(SLEEP)
        await asyncio.sleep(60)
        h.senses.tells(SLEEP)
        await asyncio.sleep(60)
        assert h.logged.count("said_of_his_battery") == 2
        h.senses.voiceless = False
        h.senses.tells(SLEEP)
        await asyncio.sleep(10)
        assert h.heard == [_line(h, Step.SLEEP)]

    alone(tmp_path, f)


def test_he_doesnt_speak_of_it_while_an_answer_is_being_heard(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers("A snail is an animal with a very long name.")
        await h.called()
        await h.hears("what is a snail")
        await h.until(lambda: h.began)
        await asyncio.sleep(0.5)  # Claude has finished, and he hasn't
        h.senses.tells(ASKS)
        await asyncio.sleep(0.1)
        assert h.senses.waiting == 1
        await h.quiet()
        assert len(h.heard) == 2 and h.heard[1] == _line(h, Step.ASK)

    alone(tmp_path, f)


def test_goodbye_stops_whatever_he_was_saying(tmp_path: Path) -> None:
    """That body waits for it, and not for long."""

    async def f(h: Alone) -> None:
        h.claude.answers(*(f"{x} " for x in STORY * 3))
        await h.called()
        await h.hears("tell me a story")
        await h.until(lambda: h.began)
        began = h.loop.time()
        h.senses.tells(SLEEP)
        await h.until(lambda: _line(h, Step.SLEEP) in h.heard)
        lasts = len(_line(h, Step.SLEEP)) * 0.05
        assert h.loop.time() - began < lasts + 0.5
        await asyncio.sleep(20)
        assert h.heard == [_line(h, Step.SLEEP)]

    alone(tmp_path, f)


def test_each_body_speaks_of_its_own_battery(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.tells(ASKS)
        await asyncio.sleep(10)
        assert h.heard == [_line(h, Step.ASK)]
        h.senses.tells(Battery(Step.ASK, 0.15, False, "robin-2"))
        await asyncio.sleep(10)
        assert h.heard == [_line(h, Step.ASK)] * 2
        h.senses.tells(ASKS)  # which it has said already
        await asyncio.sleep(10)
        assert len(h.heard) == 2

    alone(tmp_path, f)


def test_in_a_conversation_only_the_body_thats_awake_speaks_of_it(
    tmp_path: Path,
) -> None:
    async def f(h: Alone) -> None:
        await h.called()
        h.senses.tells(Battery(Step.ASK, 0.15, False, "robin-2"))
        await asyncio.sleep(10)
        assert h.heard == []

    alone(tmp_path, f)


# ---- quiet hours ----


def test_at_night_he_says_so_and_goes_to_sleep(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        await h.called()
        await h.says("what is a snail")
        assert h.heard == [h.home.lines[Line.QUIET]]
        assert h.asleep and h.claude.asked == []

    alone(tmp_path, f, start=START.replace(hour=23))


# ---- what he does with nobody there ----


def test_what_nobody_has_judged_is_looked_at_with_nobody_there(tmp_path: Path) -> None:
    store = Store(tmp_path)
    c = store.conversation(START, False, "a model")
    turn = store.turn(c, START, "i hurt myself", Speaker(PERSON, CERTAIN), ())
    store.looking(turn)
    store.close()

    async def f(h: Alone) -> None:
        h.claude.troubled = ("myself",)
        await asyncio.sleep(120)
        assert h.asleep and [x.level for x in h.turn.flags] == [2]

    alone(tmp_path, f)


def test_called_twice_he_warms_up_once(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        for _ in range(3):
            h.senses.calls()
            await asyncio.sleep(0.001)
        await asyncio.sleep(5)
        assert h.logged.count(" warmed ") == 1

    alone(tmp_path, f)


# ---- what he's told in his body ----


def test_in_his_body_hes_sent_what_goes_for_it(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.answers("Hello.")
        await h.called()
        await h.says("hello")
        prompts = without_visitors(load_prompts())
        [asked] = h.claude.asked
        assert prompts.in_body in asked.system and prompts.typed not in asked.system
        assert "let_it_pass" in {t["name"] for t in asked.tools}
        h.claude.judge = fails("hear")
        h.claude.answers("I can hear you.")
        await h.says("can you hear")
        for rules in (h.claude.check_rules, h.claude.opinion_rules):
            assert rules and all(prompts.in_body_check in x for x in rules)

    alone(tmp_path, f)


def test_a_pass_from_typing_is_none_in_his_body(tmp_path: Path) -> None:
    put_pass(tmp_path, load(STAND_IN))

    async def f() -> None:
        with pytest.raises(NotYet, match="in his body"):
            Alone(tmp_path, supervised=True, passed=False)

    run(f())


# ---- something breaks ----


def test_never_told_what_was_heard_he_goes_on_all_the_same(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.forgets = True
        h.claude.answers("A snail is an animal.")
        h.claude.answers("Yes.")
        await h.called()
        await h.says("what is a snail")
        await h.says("is it slow")
        assert h.sent()["your_last_answer"].startswith("only 1 of its sentences was")
        assert "what is a snail" in str(h.claude.asked[-1].messages[:-1])

    alone(tmp_path, f)


def test_a_fault_in_his_mind_ends_it(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        def breaks(_: object) -> str:
            raise RuntimeError("rhubarb")

        h.claude.judge = breaks
        h.claude.answers("Hello.")
        await h.called()
        await h.hears("hello")
        await asyncio.sleep(20)
        with pytest.raises(RuntimeError, match="rhubarb"):
            _ = h.stopped
        assert h.turn.ended is not None

    with pytest.raises(RuntimeError, match="rhubarb"):
        alone(tmp_path, f)


def test_if_he_crashes_then_all_of_it_is_looked_at_and_not_the_half(
    tmp_path: Path,
) -> None:
    store, who = Store(tmp_path), Speaker(PERSON, CERTAIN)
    turn = store.turn(store.conversation(START, False, "a model"), START, "i fell", who)
    store.looking(turn)
    store.looked(START, turn, Seen.NO, 0)
    store.went_on(turn, "i fell and i hurt myself", who, ())
    assert [x.heard for x in store.look_again(5)] == ["i fell and i hurt myself"]
    store.close()
