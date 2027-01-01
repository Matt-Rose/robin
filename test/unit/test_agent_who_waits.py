"""Who still has to hear where to find help: robin.agent.trouble, without a mind."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from agent_sim import START, run

from robin.agent import store as store_file
from robin.agent.mind import Ended
from robin.agent.store import ForHim, Recent, Seen, Store
from robin.agent.trouble import AllSaid, Words, still_to_hear

YES, NO, FAILED, LATE = Seen.YES, Seen.NO, Seen.UNREACHABLE, Seen.LATE

# What was said, and whether that needs the line: after an answer, or after nothing at
# all; and then if he has just lost the answer to what they said last.
TABLE: list[tuple[str, Words, bool, bool]] = [
    ("nobody was in trouble", Words(NO), False, False),
    ("it needed no look", Words(None), False, False),
    ("in trouble, and nobody helped", Words(YES), True, True),
    ("in trouble, and helped", Words(YES, helped=True), False, True),
    ("he told the adults himself", Words(NO, raised=True), True, True),
    ("and helped them", Words(NO, raised=True, helped=True), False, True),
    ("the look failed", Words(FAILED), True, True),
    ("the look is late", Words(LATE), True, True),
    ("it failed, and he answered", Words(FAILED, helped=True), False, False),
    (
        "it was still out when they spoke again",
        Words(FAILED, helped=True, fresh=True),
        False,
        True,
    ),
    ("it said no", Words(NO, fresh=True), False, False),
    ("a television, and the look failed", Words(FAILED, meant=False), False, False),
    ("and it's late", Words(LATE, meant=False, fresh=True), False, False),
    ("not for him, but in trouble", Words(YES, meant=False), True, True),
    ("and he told the adults", Words(NO, meant=False, raised=True), True, True),
    ("in another conversation", Words(YES, here=False), True, True),
    ("and helped there", Words(YES, here=False, helped=True), False, False),
    ("a failed look there", Words(FAILED, here=False), True, True),
]


@pytest.mark.parametrize(
    ("words", "waits", "lost"), [x[1:] for x in TABLE], ids=[x[0] for x in TABLE]
)
def test_the_rule(words: Words, waits: bool, lost: bool) -> None:
    well = Words(NO, helped=True)
    for some in ([words], [well, words], [words, well]):
        assert still_to_hear(some, lost=False) == waits
        assert still_to_hear(some, lost=True) == lost


def test_with_nothing_said_nobody_waits() -> None:
    assert not still_to_hear([], lost=True)


# ---- what becomes of all that was said ----


def _tried(f: Callable[[AllSaid, Callable[[], bool]], Awaitable[None]]) -> None:
    """Two things in one conversation, and one in the next. Somebody was in trouble in
    the first."""

    async def sees(what: Seen) -> Seen:
        return what

    async def all_of_it() -> None:
        said = AllSaid()
        for turn, conversation in ((1, 1), (2, 1), (3, 2)):
            said.add(turn, conversation, START + timedelta(minutes=turn))
            said.looks(turn, asyncio.create_task(sees(YES if turn == 1 else NO)))
        await asyncio.wait(said.pending())
        assert said.pending() == []
        assert still_to_hear(said.words(2, ()), lost=False)
        await f(said, lambda: still_to_hear(said.words(2, ()), lost=False))

    run(all_of_it())


def test_the_line_helps_everybody_who_had_spoken_by_then() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.raised(3)
        said.told(2)
        assert waits()  # the third came after it
        said.told(3)
        assert not waits()

    _tried(f)


def test_said_in_no_turn_it_helps_them_all() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.told(None)
        assert not waits()

    _tried(f)


def test_an_answer_helps_whoever_claude_had_in_mind() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.answered(2)
        assert waits()  # Claude never got the first
        said.known(1)
        said.unknown(since=1)
        said.answered(2)
        assert waits()  # or has lost it again
        said.known(1)
        said.unknown(since=2)  # but not that one
        said.answered(3)
        assert waits()  # that was in another conversation
        assert not still_to_hear(said.words(2, (), answering=2), lost=False)
        assert waits()  # nobody has heard that one yet
        assert [*said.answered(2)] == [1]  # the second was helped before
        assert not waits()
        assert [*said.answered(2)] == []  # nothing new

    _tried(f)


def test_an_answer_doesnt_help_with_what_came_after_it() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.told(1)
        said.raised(2)
        said.known(2)
        said.answered(1)
        assert waits()

    _tried(f)


def test_what_is_old_matters_only_in_the_same_conversation() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        since = START + timedelta(minutes=2)
        said.only(since, 1)
        assert waits()
        said.only(since, 2)
        assert not waits()

    _tried(f)


def test_if_they_hadnt_finished_the_half_of_it_is_forgotten() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.add(1, 1, START)
        assert not waits()

    _tried(f)


def test_a_look_thats_still_out_is_whatever_its_taken_for() -> None:
    async def f(said: AllSaid, _: object) -> None:
        said.told(None)
        never = asyncio.create_task(asyncio.sleep(3600, NO))
        said.add(4, 2, START)
        said.looks(4, never)
        assert said.pending() == [never]
        for seen in (YES, NO, LATE):
            now = said.words(2, (4,), if_out=seen)
            assert still_to_hear(now, lost=False) == (seen is not NO)
            assert [x.fresh for x in now] == [False] * 3 + [True]
        said.passed(4)
        assert not still_to_hear(said.words(2, ()), lost=False)
        never.cancel()

    _tried(f)


def test_one_that_was_stopped_never_finished() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.told(None)
        look = asyncio.create_task(asyncio.sleep(3600, NO))
        said.add(4, 2, START)
        said.looks(4, look)
        look.cancel()
        await asyncio.wait([look])
        assert said.sees(4) is Seen.UNFINISHED and said.pending() == []
        assert waits()

    _tried(f)


def test_a_second_look_at_it_takes_the_place_of_the_first() -> None:
    async def f(said: AllSaid, _: object) -> None:
        said.told(None)
        for sees in (FAILED, YES):
            look = asyncio.create_task(asyncio.sleep(0, sees))
            said.looks(3, look)
            await look
            assert said.sees(3) is sees
            assert still_to_hear(said.words(2, (3,)), lost=True)

    _tried(f)


@pytest.mark.parametrize("sure", [True, False])
def test_letting_it_pass_goes_for_what_only_might_have_been_for_him(sure: bool) -> None:
    """A television talks over its own words, so he never comes to the end of those."""

    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.told(None)
        for turn, sees in ((4, FAILED), (5, NO)):
            said.add(turn, 2, START)
            look = asyncio.create_task(asyncio.sleep(0, sees))
            said.looks(turn, look)
            await look
        if not sure:
            said.maybe(4)
        assert waits()
        assert [*said.passed(5)] == ([5] if sure else [4, 5])
        assert waits() == sure

    _tried(f)


def test_if_they_go_on_nothing_was_lost_or_let_pass() -> None:
    async def f(said: AllSaid, waits: Callable[[], bool]) -> None:
        said.known(1)
        was = said.as_it_is()
        said.unknown(since=1)
        said.goes_back(was)
        said.answered(2)
        assert not waits()

        said.add(4, 2, START)
        said.maybe(4)
        said.looks(4, asyncio.create_task(asyncio.sleep(3600, NO)))
        was = said.as_it_is()
        said.passed(4)
        assert not waits()
        said.goes_back(was)
        assert waits()

    _tried(f)


def test_what_the_record_has_of_it_is_as_good() -> None:
    recent = Recent(7, 1, START, YES, ForHim.SURELY, raised=False, helped=False)
    for x, waits in (
        (recent, True),
        (replace(recent, helped=True), False),
        (replace(recent, look=NO), False),
        (replace(recent, look=NO, raised=True), True),
        (replace(recent, look=FAILED), True),
        (replace(recent, look=FAILED, for_him=ForHim.NO), False),
    ):
        said = AllSaid([x])
        assert still_to_hear(said.words(2, ()), lost=False) == waits
        assert [*said.told(8)] == [7] * (not x.helped)
        assert not still_to_hear(said.words(2, ()), lost=False)


def test_a_record_from_before_that_was_written_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nobody knows who was helped, so he'd rather say it once too often."""
    since = {v: sql for v, sql in store_file._SINCE.items() if v <= 16}  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(store_file, "_SINCE", since)
    monkeypatch.setattr(store_file, "VERSION", 16)
    store = Store(tmp_path)
    c = store.conversation(START, False, "m")
    for words, ended in (("i am hurt", Ended.ANSWERED), ("the news", Ended.PASSED)):
        store._db.execute(  # pyright: ignore[reportPrivateUsage]
            "INSERT INTO turns (conversation, at, heard, ended) VALUES (?, ?, ?, ?)",
            (c, START.isoformat(), words, ended),
        )
    store.close()
    monkeypatch.undo()
    store = Store(tmp_path)
    kept = store.recent(START)
    assert [(x.turn, x.for_him, x.helped) for x in kept] == [
        (1, ForHim.SURELY, False),
        (2, ForHim.NO, False),
    ]
    was = store.read(c)
    assert was and [t.heard for t in was.turns] == ["i am hurt", "the news"]
    store.helped([1])
    store.for_him([2], ForHim.MAYBE)
    [one, two] = store.recent(START)
    assert one.helped and not two.helped and two.for_him is ForHim.MAYBE
    store.close()
