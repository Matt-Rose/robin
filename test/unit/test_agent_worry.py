"""Whether he should say where to find help, and what he makes of each look:
robin.agent.trouble's HisWorry, without a mind or a Claude. The looks are pretend ones,
which come back when a test says so."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path

import pytest
from agent_sim import START, run

from robin.agent.flags import TODAY, Flag, Source, Subject
from robin.agent.may_have import Seen
from robin.agent.second_look import Look
from robin.agent.store import Store
from robin.agent.trouble import TRIES, Ending, HisWorry
from robin.between import CERTAIN, PERSON, Speaker
from robin.shared.log import Log

YES, NO, FAILED, LATE = Seen.YES, Seen.NO, Seen.UNREACHABLE, Seen.LATE
SOON = 3.0  # s, for which they'd wait for a look
HURT = Flag(Source.LOOK, TODAY, Subject.HURT)
WHO = Speaker(PERSON, CERTAIN)


class World:
    """One conversation after another, and what a mind would do with each turn."""

    def __init__(self, folder: Path) -> None:
        self.store, self.now = Store(folder), START
        self.log = folder / "agent.log"
        self.conversation = self.turn = 0
        self.over = False
        self.asked: list[tuple[int, str]] = []  # every look
        self.flags: list[tuple[int, Flag]] = []
        self.held: list[Callable[[], None]] | None = None  # until they can't go on
        self.waited = 0
        self._sees: dict[int, asyncio.Future[Look]] = {}
        self.starts()

    def starts(self) -> None:
        """His program does."""
        self.worry = HisWorry(
            store=self.store,
            log=Log(self.log, lambda: self.now),
            now=lambda: self.now,
            recent=timedelta(minutes=10),
            here=lambda: None if self.over else self.conversation,
            judge=self._judge,
            flag=self._flag,
            once_sure=self._once_sure,
        )

    async def _judge(self, turn: int, words: str) -> Look:
        self.asked.append((turn, words))
        self._sees[turn] = asyncio.get_running_loop().create_future()
        return await self._sees[turn]

    def _flag(self, turn: int, flag: Flag) -> None:
        self.flags.append((turn, flag))
        assert self.look(turn) is Seen.UNFINISHED  # it's written down after this

    def _once_sure(self, turn: int, do: Callable[[], None]) -> None:
        if self.held is None:
            do()
        else:
            self.held.append(do)

    def begins(self) -> None:
        self.conversation = self.store.conversation(self.now, False, "m")
        self.worry.begins(self.conversation)
        self.over = False

    def hears(self, words: str, look: bool = True) -> None:
        self.turn = self.store.turn(self.conversation, self.now, words, WHO)
        self.worry.hears(self.turn, by=asyncio.get_running_loop().time() + SOON)
        if look:
            self.worry.looks_at(words, again=False)

    async def sees(self, what: Seen, turn: int = 0, flag: Flag | None = None) -> None:
        """A look comes back: that at the last turn, if none is named."""
        await asyncio.sleep(0)
        self._sees[turn or self.turn].set_result(Look(what, 0.01, flag))
        for _ in range(4):
            await asyncio.sleep(0)

    def look(self, turn: int) -> Seen | None:
        [found] = [x.look for x in self.store.recent(START) if x.turn == turn]
        return found

    def helped(self) -> list[int]:
        return [x.turn for x in self.store.recent(START) if x.helped]

    async def should(self, **how: bool) -> bool:
        """At the end of the turn, as the mind asks it."""
        ending = Ending(self.turn, **how)

        def waits() -> None:
            self.waited += 1

        await self.worry.known_by_then(ending, waits)
        return self.worry.should(ending)


def _tried(folder: Path, f: Callable[[World], Awaitable[None]]) -> World:
    world = World(folder)

    async def all_of_it() -> None:
        world.begins()
        await f(world)
        for look in world.worry.still_out():
            look.cancel()

    run(all_of_it())
    return world


# ---- should he? ----


@pytest.mark.parametrize(
    ("sees", "lost", "should"),
    [
        (YES, True, True),
        (YES, False, False),  # his answer was for them
        (NO, True, False),
        (FAILED, True, True),
        (FAILED, False, False),
    ],
)
def test_he_says_it_to_whoever_may_be_in_trouble_and_got_no_answer(
    tmp_path: Path, sees: Seen, lost: bool, should: bool
) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(sees)
        assert await w.should(lost=lost, answered=not lost) == should

    _tried(tmp_path, f)


def test_he_says_it_to_nobody_whose_words_need_no_look(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("stop", look=False)
        assert not await w.should(lost=True)

    _tried(tmp_path, f)


def test_nobody_waits_for_a_look_that_cant_make_a_difference(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        clock = asyncio.get_running_loop().time
        w.hears("the news", look=True)
        since = clock()
        assert not await w.should(answered=True)
        assert clock() == since

    _tried(tmp_path, f)


def test_he_waits_for_one_that_can_but_only_for_so_long(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        clock = asyncio.get_running_loop().time
        w.hears("i fell")
        since = clock()
        assert await w.should(lost=True)  # it may have been a yes
        assert clock() - since == pytest.approx(SOON)
        assert w.waited == 0

        w.hears("i fell")
        asked = asyncio.create_task(w.should(lost=True))
        await asyncio.sleep(1)
        await w.sees(NO)
        await w.sees(NO, turn=w.turn - 1)
        assert not await asked and clock() - since == pytest.approx(SOON + 1)

    _tried(tmp_path, f)


def test_what_he_let_pass_may_take_as_long_as_it_does(tmp_path: Path) -> None:
    """Nobody waits for an answer. If it was somebody in trouble, he says it."""

    async def f(w: World) -> None:
        for sees in (NO, YES):
            w.hears("the news")
            w.worry.passes(w.turn)
            assert not w.worry.waiting
            asked = asyncio.create_task(w.should(passed=True))
            await asyncio.sleep(10 * SOON)
            assert not asked.done()
            await w.sees(sees)
            assert await asked == (sees is YES)
        assert w.waited >= 2

    _tried(tmp_path, f)


def test_instead_of_another_line_only_if_it_is_sure(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        for sees, instead in ((YES, True), (FAILED, False), (NO, False)):
            w.hears("i fell")
            await w.sees(sees)
            assert w.worry.instead(Ending(w.turn, line=True)) == instead
        assert not w.worry.instead(Ending())
        w.hears("i fell")  # and he gives the look its time
        asked = asyncio.create_task(w.should(lost=True, line=True))
        await asyncio.sleep(1)
        assert not asked.done()
        await w.sees(YES)
        assert await asked

    _tried(tmp_path, f)


def test_the_look_at_what_was_said_before_counts_too(tmp_path: Path) -> None:
    """They typed twice, and only the second gets an answer."""

    async def f(w: World) -> None:
        w.hears("i fell")
        first = w.turn
        w.hears("are you there")
        await w.sees(NO)
        assert not w.worry.nobody_is_in_trouble()
        asked = asyncio.create_task(w.should(lost=True))
        await asyncio.sleep(1)
        await w.sees(FAILED, turn=first)
        assert await asked
        assert not w.worry.nobody_is_in_trouble()

    _tried(tmp_path, f)


def test_his_last_words_are_for_whoever_still_has_to_hear_it(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(YES)
        assert w.worry.should(Ending())
        w.worry.told(None, whole=True)
        assert not w.worry.should(Ending())
        assert w.helped() == [1]

    _tried(tmp_path, f)


# ---- is anybody in trouble? ----


def test_a_yes_goes_for_the_whole_conversation_and_no_longer(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        asked = asyncio.create_task(w.worry.in_trouble())
        await w.sees(YES, flag=HURT)
        assert await asked and w.worry.worried
        w.hears("the news")
        await w.sees(NO)
        assert await w.worry.in_trouble() and not w.worry.nobody_is_in_trouble()
        assert not w.worry.nobody_has_been()
        w.worry.over()
        w.begins()
        assert not w.worry.worried
        w.hears("the news")
        await w.sees(NO)
        assert not await w.worry.in_trouble() and w.worry.nobody_is_in_trouble()
        assert w.worry.nobody_has_been()

    assert _tried(tmp_path, f).flags == [(1, HURT)]


def test_a_look_thats_back_too_late_says_nothing_of_the_next_ones(
    tmp_path: Path,
) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        w.worry.over()
        w.begins()
        w.hears("the news")
        await w.sees(YES, turn=1)
        assert not w.worry.worried and w.look(1) is YES
        await w.sees(NO)
        assert w.worry.nobody_is_in_trouble() and w.worry.nobody_has_been()
        assert not w.worry.calm()  # it was a moment ago, all the same
        w.now += timedelta(minutes=11)
        assert w.worry.calm()

    _tried(tmp_path, f)


@pytest.mark.parametrize("sees", [None, FAILED])
def test_a_look_that_isnt_a_no_may_have_been_a_yes(
    tmp_path: Path, sees: Seen | None
) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        if sees:
            await w.sees(sees)
        assert not w.worry.nobody_is_in_trouble()
        assert not w.worry.nobody_has_been() and not w.worry.calm()
        assert w.worry.calm(but=w.turn)
        assert not await w.worry.in_trouble()  # but he can't say that it was

    _tried(tmp_path, f)


def test_what_he_tells_the_adults_himself_is_as_good_as_a_yes(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(NO)
        w.worry.raised(w.turn)
        assert w.worry.worried and not w.worry.calm()
        assert await w.should(lost=True)
        w.over = True  # nobody can go on with it now
        assert w.worry.calm()

    _tried(tmp_path, f)


# ---- they hadn't finished ----


def test_if_they_go_on_the_half_of_it_never_was(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(YES)
        assert w.worry.worried
        w.worry.said_it()
        w.worry.goes_back()
        assert not w.worry.worried and not w.worry.sent_for_help
        w.worry.hears(w.turn, by=asyncio.get_running_loop().time() + SOON)
        assert w.worry.nobody_has_been() and not w.worry.should(Ending())
        w.worry.looks_at("i fell for his joke", again=True)
        await w.sees(NO)
        assert w.worry.nobody_has_been() and not await w.should(lost=True)

    assert _tried(tmp_path, f).asked == [(1, "i fell"), (1, "i fell for his joke")]


def test_but_not_whatever_was_so_before_it(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(YES)
        w.worry.said_it()
        w.hears("and")
        w.worry.claude_knows()
        w.worry.goes_back()
        assert w.worry.worried and w.worry.sent_for_help
        assert not w.worry.nobody_has_been() and w.worry.should(Ending())

    _tried(tmp_path, f)


def test_all_of_it_together_may_need_no_look(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("good")
        w.worry.goes_back()
        w.worry.hears(w.turn, by=0)
        w.worry.needs_none()
        assert w.look(w.turn) is None and not w.worry.should(Ending())

    _tried(tmp_path, f)


# ---- what helped them, and what he remembers ----


def test_an_answer_helps_whoever_claude_had_in_mind(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        for _ in range(2):
            w.hears("i fell")
            await w.sees(YES)
        w.worry.known(1)
        w.worry.unknown(since=1)
        w.worry.answered(2)
        assert w.helped() == [2] and w.worry.should(Ending())
        w.worry.known(1)
        w.worry.answered(2)
        assert w.helped() == [1, 2] and not w.worry.should(Ending())

    _tried(tmp_path, f)


def test_half_of_where_to_go_is_no_help(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(YES)
        w.worry.said_it()
        w.worry.told(w.turn, whole=False)
        assert not w.worry.sent_for_help and w.helped() == []
        assert w.worry.should(Ending())
        w.worry.said_it()
        w.worry.told(w.turn, whole=True)
        assert w.worry.sent_for_help and w.helped() == [1]
        w.worry.claude_knows()
        assert not w.worry.sent_for_help

    _tried(tmp_path, f)


def test_started_again_he_knows_who_still_waits(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(YES)
        w.starts()
        assert w.worry.should(Ending())
        w.now += timedelta(minutes=11)
        w.starts()
        assert not w.worry.should(Ending())

    _tried(tmp_path, f)


def test_what_is_old_matters_only_if_they_could_go_on_with_it(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.hears("i fell")
        await w.sees(YES)
        w.now += timedelta(minutes=11)
        w.worry.only_recent()
        assert w.worry.should(Ending())
        w.over = True
        w.worry.only_recent()
        assert not w.worry.should(Ending())

    _tried(tmp_path, f)


def test_what_may_have_been_a_television_is_no_surer_after_a_new_start(
    tmp_path: Path,
) -> None:
    async def f(w: World) -> None:
        w.hears("the news")
        w.worry.maybe(w.turn)
        await w.sees(FAILED)
        assert w.worry.should(Ending())
        w.hears("the weather")
        await w.sees(NO)
        w.worry.passes(w.turn)
        assert not w.worry.should(Ending())
        w.starts()
        assert not w.worry.should(Ending())

    _tried(tmp_path, f)


def test_who_waits_for_an_answer(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        assert not w.worry.waiting
        for ends in (w.worry.ends, w.worry.over):
            w.hears("the news")
            assert w.worry.waiting
            ends()
            assert not w.worry.waiting

    _tried(tmp_path, f)


# ---- when a look is written down ----


def test_a_look_is_written_down_only_once_they_cant_go_on(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        w.held = []
        w.hears("i fell")
        assert w.look(1) is Seen.UNFINISHED
        await w.sees(YES, flag=HURT)
        assert w.worry.worried and w.look(1) is Seen.UNFINISHED and not w.flags
        for do in w.held:
            do()
        assert w.look(1) is YES and w.flags == [(1, HURT)]

    _tried(tmp_path, f)


def test_what_couldnt_be_written_down_is_only_logged(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        def full(turn: int, do: Callable[[], None]) -> None:
            raise OSError("the disk is full")

        w.worry._once_sure = full  # pyright: ignore[reportPrivateUsage]
        w.hears("i fell")
        await w.sees(YES)
        assert w.worry.worried and w.look(1) is Seen.UNFINISHED

    assert "OSError" in _tried(tmp_path, f).log.read_text()


def test_he_goes_back_to_what_nobody_has_judged(tmp_path: Path) -> None:
    """The latest first, after a longer pause each time, and not for ever."""

    async def again(w: World, *held: int) -> list[int]:
        """Which turns he looks at, if no look comes to anything."""
        since = len(w.asked)
        going = asyncio.create_task(w.worry.looks_again({*held}))
        while not going.done():
            await asyncio.sleep(0)
            if (n := len(w.asked)) > since and not w._sees[w.asked[n - 1][0]].done():  # pyright: ignore[reportPrivateUsage]
                await w.sees(Seen.BROKE, turn=w.asked[n - 1][0])
        await going
        return [turn for turn, _ in w.asked[since:]]

    async def f(w: World) -> None:
        for _ in range(3):
            w.hears("i fell")
        await w.sees(FAILED, turn=1)
        await w.sees(NO, turn=2)
        assert await again(w) == []  # the third is still out, and the first just failed
        await w.sees(FAILED, turn=3)
        for tries in range(1, TRIES):
            pause = timedelta(minutes=(4**tries - 1) // 3)
            w.now += pause - timedelta(seconds=1)
            assert await again(w) == []
            w.now += timedelta(seconds=1)
            assert await again(w, 1, 3) == []
            assert await again(w) == [3, 1]
        w.now += timedelta(days=1)
        assert await again(w) == []

    _tried(tmp_path, f)


def test_if_claude_cant_be_reached_he_leaves_the_others(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        for _ in range(2):
            w.hears("i fell")
            await w.sees(FAILED)
        w.now += timedelta(hours=1)
        going = asyncio.create_task(w.worry.looks_again(()))
        await asyncio.sleep(0)
        await w.sees(FAILED)
        await going
        assert [turn for turn, _ in w.asked] == [1, 2, 2]

    _tried(tmp_path, f)


def test_if_they_go_on_the_look_at_the_half_is_no_other_that_he_waits_for(
    tmp_path: Path,
) -> None:
    """It has been stopped, and may not be over yet when the one at all of it begins."""

    async def f(w: World) -> None:
        w.hears("i was")
        await asyncio.sleep(0)
        [half] = w.worry.still_out(w.turn)
        half.cancel()
        w.worry.goes_back()
        w.worry.hears(w.turn, by=asyncio.get_running_loop().time() + SOON)
        w.worry.looks_at("i was at school", again=True)
        await w.sees(NO)
        assert half.cancelled() and w.worry.nobody_is_in_trouble()

    _tried(tmp_path, f)


def test_which_looks_are_still_going_on(tmp_path: Path) -> None:
    async def f(w: World) -> None:
        for _ in range(2):
            w.hears("i fell")
        assert len(w.worry.still_out()) == 2 and len(w.worry.still_out(1)) == 1
        await w.sees(NO, turn=1)
        assert len(w.worry.still_out()) == 1 and w.worry.still_out(1) == []

    _tried(tmp_path, f)
