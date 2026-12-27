"""Timing him: what's measured, what isn't left out, and that no word of it is kept."""

import json
import math
import subprocess
from collections.abc import AsyncGenerator
from datetime import timedelta
from pathlib import Path

import pytest
from agent_sim import CHECKED, START, PretendClaude, Step, World, done, run

from robin.agent.claude import End, Request, Why
from robin.agent.judge import clock
from robin.agent.judge.clock import Timed, converse, percentile, session, summary
from robin.agent.judge.paid import Part, Shelf
from robin.agent.models import CHECK, MINDS, cost
from robin.agent.private import load
from robin.agent.prompts import STAND_IN

HOME = load(STAND_IN)


def talk(claude: PretendClaude, *lines: str) -> clock.Sequence[tuple[object, ...]]:
    model = MINDS["opus-5.6"]
    return run(converse(HOME, claude, model, lines, 5.0, lambda _: None))


def test_the_first_whole_sentence_is_timed_and_then_its_check() -> None:
    claude = PretendClaude()  # 0.5 s before he begins, and 0.4 s for a check
    claude.answers("[curious] Hel", 1.0, "lo there. ", 2.0, "How are you?")
    [(ended, whole, first, dollars, said, late)] = talk(claude, "hi")
    assert ended == "answered" and isinstance(dollars, float) and dollars > 0
    assert whole == pytest.approx(1.5, abs=0.01)
    assert first == pytest.approx(1.9, abs=0.01)
    assert (said, late) == (2, 0)


def test_a_turn_with_nothing_said_has_no_time_and_isnt_left_out() -> None:
    claude = PretendClaude()
    claude.answers(20.0, "Hello.")
    claude.answers("Hello.")
    turns = talk(claude, "hi", "still there?")
    assert [t[0] for t in turns] == ["slow", "answered"]
    assert turns[0][1:3] == (None, None)


def test_the_warming_is_over_before_the_first_words() -> None:
    claude = PretendClaude()
    claude.warm_takes = 2.5
    claude.answers("Hello. ")
    [(_, whole, *_)] = talk(claude, "hi")
    assert whole == pytest.approx(0.5, abs=0.01)


def test_it_is_the_claude_that_was_asked_for() -> None:
    claude = PretendClaude()
    claude.answers("Hello.")
    talk(claude, "hi")
    models = {r.model for r in (*claude.warmed, *claude.asked)}
    assert models == {MINDS["opus-5.6"]}


@pytest.mark.parametrize(
    ("times", "part", "is_"),
    [
        (range(1, 21), 0.95, 19),
        (range(1, 101), 0.95, 95),
        (range(1, 101), 0.5, 50),
        ([3, 1, 2], 0.5, 2),
        ([1.0], 0.95, 1),
        ([1, 2, 3, None], 0.5, 2),
        ([1, 2, 3, None], 0.95, math.inf),
    ],
)
def test_a_time_that_never_came_is_the_longest(
    times: list[float | None], part: float, is_: float
) -> None:
    assert percentile(times, part) == is_


class Chatty(PretendClaude):
    """One with something to say to everybody."""

    def __init__(self) -> None:
        super().__init__()
        self.to_say = _Endless()


class _Endless(list[list[Step]]):
    def pop(self, i: object = 0) -> list[Step]:
        return ["Aubergine. ", "Wombat.", done()]


def one_session(tmp: Path, limit: float = 5.0) -> tuple[bool, list[Timed], float]:
    shelf = Shelf(tmp)
    keep = tmp / "times.jsonl"
    try:
        done = run(
            session(
                ["sonnet-5.6", "haiku-5.5"], HOME, Chatty(), lambda: START,
                {"commit": "abc", "folder": "stand-in"}, keep, shelf, limit,
                lambda _: None,
            )
        )  # fmt: skip
        return done, clock.read(keep), shelf.spent()[Part.CLOCK]
    finally:
        shelf.close()


def test_a_session_has_the_same_for_each_and_keeps_no_words(tmp_path: Path) -> None:
    done, timed, spent = one_session(tmp_path)
    assert done and spent > 0
    for name in ("sonnet-5.6", "haiku-5.5"):
        turns = [t for t in timed if t.mind == name]
        assert len(turns) == clock.PER_SESSION == 52
        assert [sum(t.turns == n for t in turns) for n in (30, 8, 1)] == [30, 16, 6]
    order = [t.mind for t in timed if t.turn == 1]
    assert order != sorted(order) and order != sorted(order, reverse=True)  # mixed up
    kept = (tmp_path / "times.jsonl").read_text().lower()
    assert "aubergine" not in kept and "snails" not in kept
    assert (tmp_path / "times.jsonl").stat().st_mode & 0o077 == 0


def test_it_stops_before_the_limit(tmp_path: Path) -> None:
    done, timed, spent = one_session(tmp_path, limit=0.1)
    assert not done and spent <= 0.1 and len(timed) < 104


def with_little(tmp: Path, limit: float) -> tuple[bool, list[Timed], str]:
    """A session with too little money for all of it."""
    shelf, said = Shelf(tmp), list[str]()
    keep, about = tmp / "times.jsonl", {"commit": "abc", "folder": "stand-in"}
    try:
        done = run(
            session(
                ["sonnet-5.6"], HOME, Chatty(), lambda: START, about, keep, shelf,
                limit, said.append,
            )
        )  # fmt: skip
        return done, clock.read(keep), "\n".join(said)
    finally:
        shelf.close()


def test_a_turn_that_there_is_no_money_for_ends_it_and_isnt_timed(
    tmp_path: Path,
) -> None:
    done, timed, said = with_little(tmp_path, 0.052)  # not a turn's worst case
    assert not done and "another turn could go over $0.05" in said
    assert timed and all(t.ended != "cap" and t.first is not None for t in timed)


def test_a_conversation_that_wouldnt_fit_isnt_started(tmp_path: Path) -> None:
    done, timed, said = with_little(tmp_path, 0.1)
    assert not done and "the next conversation could go over $0.10" in said
    assert timed[-1].turn == timed[-1].turns  # the one before it was finished


class Breaks(Chatty):
    """After a few answers, something that nobody expects."""

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        if len(self.asked) > 5:
            raise KeyError
        async for x in super().stream(r):
            yield x


def test_a_conversation_that_breaks_is_paid_for_all_the_same(tmp_path: Path) -> None:
    claude, booked = Breaks(), list[float]()
    shelf = Shelf(tmp_path)
    ask = claude.ask

    async def watched(r: Request) -> tuple[str, End]:
        booked.append(shelf.spent()[Part.CLOCK])
        return await ask(r)

    claude.ask = watched
    about = {"commit": "abc", "folder": "stand-in"}
    with pytest.raises(KeyError):
        run(
            session(
                ["sonnet-5.6"], HOME, claude, lambda: START, about,
                tmp_path / "times.jsonl", shelf, 5.0, lambda _: None,
            )
        )  # fmt: skip
    spent = shelf.spent()[Part.CLOCK]
    shelf.close()
    assert claude.asked and 0 < spent < 5
    assert min(booked) == pytest.approx(5.0)  # all that it could be, until it's known


def test_the_time_that_he_is_told_is_never_in_quiet_hours() -> None:
    long = clock.DAY + timedelta(hours=1)
    assert not HOME.settings.quiet.now(clock.DAY.time())
    assert not HOME.settings.quiet.now(long.time())


def test_changes_that_arent_committed_cant_be_timed(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        who = ["-c", "user.name=x", "-c", "user.email=x@x"]
        subprocess.run(["git", "-C", str(tmp_path), *who, *args], check=True)

    git("init", "-q")
    (tmp_path / "a").write_text("one")
    git("add", "a")
    git("commit", "-q", "-m", "x")
    found = clock.commit(tmp_path)
    assert found is not None and len(found.strip()) == 40
    (tmp_path / "a").write_text("two")
    assert clock.commit(tmp_path) is None


def test_the_summary_has_both_times_and_counts_those_that_never_came() -> None:
    def timed(first: float | None) -> Timed:
        return Timed("2026-05-04T15:30", "abcdefghij", "stand-in", "sonnet-5.6", 1, 1,
                     "answered", first and first - 0.5, first, 0.01)  # fmt: skip

    lines = summary([timed(1.5), timed(2.5), timed(None)])
    [row] = [x for x in lines if x.startswith("  all")]
    assert row.split() == ["all", "3", "2.00", "inf", "2.50", "inf", "1", "1.00"]


def test_what_a_slow_check_costs_him_is_counted_and_shown() -> None:
    claude = PretendClaude()
    claude.answers("Hello. ", "How are you?")
    claude.answers("Hello. ")
    turns = talk(claude, "hi", "hello?")
    assert [t[-2:] for t in turns] == [(2, 0), (1, 0)]
    claude.checks_take = 60
    claude.answers("Hello. ")
    claude.answers(End(Why.DECLINED, CHECKED))
    turns = talk(claude, "hi", "hello?")
    assert [t[-2:] for t in turns] == [(0, 1), (0, 0)]

    def timed(said: int | None, late: int | None) -> Timed:
        return Timed("2026-05-04T15:30", "abcdefghij", "stand-in", "sonnet-5.6", 1, 1,
                     "answered", 1.0, 1.5, 0.01, said, late)  # fmt: skip

    lines = summary([timed(2, 0), timed(3, 1), timed(None, None)])
    assert "Lost because the check was too slow: 1 of 6 sentences" in lines[-2]
    assert "in 1 turns" in lines[-1]


def test_the_log_has_the_time_that_his_first_sentence_was_whole(tmp_path: Path) -> None:
    w = World(tmp_path)
    w.claude.answers("Hello. ", 1.0, "Hm.")
    w.type("hi")
    w.close()
    assert " whole=0.5 first=0.9 " in w.logged
    assert cost(CHECK, CHECKED) > 0


def test_every_line_that_is_said_is_an_ordinary_one() -> None:
    said = [x for lines in clock.CONVERSATIONS for x in lines]
    assert len(json.dumps(said)) < 5000
    assert all(x == x.strip() and x for x in said)
