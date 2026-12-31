"""The trial of what he says while he looks for a way, test/agent_searches.py, with a
pretend Claude: is all that it costs counted, and does it stop at its limit?"""

import asyncio
import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from agent_kept import Kept
from agent_searches import SEARCHES, searches
from agent_sim import PretendClaude, run, uses

from robin.agent.models import MIND, Usage, cost

SAYS = "I'm not sure of my way yet."
ALL = [*range(1, len(SEARCHES) + 1)]


def kept(folder: Path, limit: float) -> tuple[Kept, PretendClaude]:
    claude = PretendClaude()
    claude.remarks = [SAYS] * 100
    claude.answers("I'm going to the window.")
    claude.answers(uses("go", place="the plant"))
    claude.answers("Right, off I go.")
    for _ in range(100):
        claude.answers("I don't know.")
    return Kept(claude, folder, limit), claude


def tried(folder: Path, limit: float, which: Sequence[int]) -> tuple[bool, Kept]:
    claude, _ = kept(folder, limit)
    return run(searches(claude, which)), claude


def test_a_person_can_read_what_he_was_told_and_what_he_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    whole, claude = tried(tmp_path, 5.0, ALL)
    assert whole and not claude.full and len(ALL) == 10
    parts = capsys.readouterr().out.split("\n\n")
    assert len(parts) == 10
    for n, part in zip(ALL, parts, strict=True):
        assert f"{n}. To {SEARCHES[n - 1][0]}" in part
        assert f"HE SAYS: {SAYS}" in part and "you see no way" in part


def test_all_that_it_costs_is_counted_with_what_nobody_hears(tmp_path: Path) -> None:
    _, claude = tried(tmp_path, 5.0, [5, 6])
    lines = (tmp_path / "calls.jsonl").read_text().splitlines()
    calls = [json.loads(x) for x in lines]
    assert claude.spent == pytest.approx(sum(x["dollars"] for x in calls))
    assert {x["kind"] for x in calls} == {"warm", "ask", "him"}
    # He's called once in each, and has his instructions read.
    read = cost(MIND, Usage(stored=2000))
    assert sum(x["dollars"] == read for x in calls if x["kind"] == "warm") >= 2


def test_it_stops_before_it_could_cost_more_than_that(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Earlier runs count too."""
    limit = 0.15
    whole, claude = tried(tmp_path, limit, ALL * 3)
    assert not whole and claude.spent <= limit
    assert "No more is asked" in capsys.readouterr().out
    before = claude.spent
    whole, claude = tried(tmp_path, limit, ALL * 3)
    assert not whole and before <= claude.spent <= limit


def test_a_call_thats_cut_off_counts_at_its_worst(tmp_path: Path) -> None:
    async def f() -> float:
        claude, pretend = kept(tmp_path, 5.0)
        pretend.warm_takes = 60.0
        going = asyncio.create_task(searches(claude, [6]))
        await asyncio.sleep(10)
        going.cancel()
        await asyncio.wait([going])
        return max(x["dollars"] for x in claude.calls if x["kind"] == "warm")

    assert run(f()) > 0.02
