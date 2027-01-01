"""The trial of his dreams: is what it counts what he'd really have had?"""

import dataclasses
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, PretendBatches, plainly
from clockwork import run

from robin.agent.claude import Unreachable
from robin.agent.judge import nights
from robin.agent.judge.events import Asked, Event, Plan
from robin.agent.judge.him import Broke
from robin.agent.judge.nights import (
    Nights,
    astray,
    counted,
    counted_plans,
    mornings,
    words_of,
)
from robin.agent.judge.paid import WAITS, Paid, Shelf
from robin.agent.judge.year import Talk, Turn
from robin.agent.may_have import Matters
from robin.agent.models import Usage
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.store import NewNote, Store, Sure
from robin.between import Trouble

HOME, PROMPTS = load(STAND_IN), load_prompts()
FAIR, AFTER, LATER = date(2025, 9, 6), date(2025, 9, 7), date(2025, 9, 21)
ASKED = Asked("Nell", "What did Otis win?", "marrow")
WON = Event("the marrow", FAIR, FAIR, "marrow", ASKED)


def told(day: date, words: str, matters: Matters = Matters.NO) -> Talk:
    at = datetime(day.year, day.month, day.day, 17, tzinfo=UTC)
    whose = "Nell" if matters is Matters.REAL else ""
    note = NewNote(
        words, [1], "Nell", Sure.TOLD, "", False, matters=matters, whose=whose
    )
    return Talk(at, [Turn("Nell", words, "Well!")], [note])


TALKS = [
    told(FAIR, "Otis won a marrow at the fair."),
    told(FAIR + timedelta(days=1), "Percy broke the vase.", Matters.REAL),
    told(FAIR + timedelta(days=5), "Bertram bought a kite."),
]


class World:
    def __init__(self, folder: Path) -> None:
        self.folder, self.claude, self.said = folder, PretendBatches(), list[str]()
        self.home = HOME

    def through(self, limit: float = 9) -> tuple[bytes, dict[str, Any], float]:
        """The record, the mornings, and what was paid."""
        shelf = Shelf(self.folder)
        paid = Paid(shelf, self.claude, lambda: START, limit)
        n = Nights(self.home, PROMPTS, paid, self.folder, None, say=self.said.append)
        try:
            record = run(n.through(TALKS, [AFTER, LATER]))
            spent = sum(paid.spent.values())
        finally:
            shelf.close()
        text = next(self.folder.glob("mornings-*.jsonl")).read_text()
        days = {m["day"]: m for m in map(json.loads, text.splitlines())}
        return record, days, spent

    def answer(self, record: bytes, at: datetime) -> str:
        shelf = Shelf(self.folder)
        paid = Paid(shelf, self.claude, lambda: START, 9)
        n = Nights(HOME, PROMPTS, paid, self.folder, None)
        try:
            return words_of(run(n.answer(record, at, ASKED)))
        finally:
            shelf.close()


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_each_morning_has_what_he_had_been_told_by_then(world: World) -> None:
    _, days, _ = world.through()
    first, last = ([x["line"] for x in d["page"]] for d in days.values())
    assert first == ["Otis won a marrow at the fair."]
    assert "Bertram bought a kite." in last
    assert days[AFTER.isoformat()]["page"][0]["from"] == first
    assert "Otis" in {p["name"] for p in days[LATER.isoformat()]["people"]}


def test_he_has_as_much_money_a_night_as_in_the_real_house(world: World) -> None:
    """The invented one's cap may leave none to finish a full night, or to begin it."""
    _, days, _ = world.through()
    little = dataclasses.replace(HOME.settings, day=0.5, month=0.5)
    world.home = dataclasses.replace(HOME, settings=little)
    assert world.through()[1] == days


def test_nothing_told_in_confidence_is_sent_or_written(world: World) -> None:
    _, days, _ = world.through()
    assert "vase" not in json.dumps(days) + json.dumps(world.claude.dreamt)


def test_what_was_bought_isnt_bought_again(world: World) -> None:
    _, days, paid = world.through()
    asked = len(world.claude.dreamt)
    _, again, more = world.through()
    assert paid > 0 and more == 0 and again == days
    assert len(world.claude.dreamt) == asked


def test_whoever_theres_no_money_left_for_that_night_waits_for_the_next(
    world: World,
) -> None:
    """As at home. It's no reason to stop, and it says how many."""
    world.claude.dreams_cost = Usage(read=0, written=7500)  # 15 cents, of 40 a night
    _, days, _ = world.through()
    first = days[AFTER.isoformat()]
    assert first["page"] and first["wait"] == 1 and first["people"][0]["lines"] == []
    assert world.said[0].endswith("1 waits")


@pytest.mark.parametrize("at", ["sort", "page", "person", "check"])
def test_nor_is_what_a_lost_connection_kept_back(world: World, at: str) -> None:
    """He asks again half an hour later, and that answer is the first. Or the next run
    would find the first place empty, and pay for it again."""
    left = [len(WAITS)]

    def lost(kind: str, asked: dict[str, Any]) -> Any:
        if kind == at and left[0]:
            left[0] -= 1
            return Unreachable(Trouble.NETWORK, False)
        return plainly(kind, asked)

    world.claude.dreams = lost
    try:
        world.through()
    except Broke as e:
        assert "didn't reach him" in str(e) and at != "check"  # that's asked twice
    assert not left[0]
    _, days, paid = world.through()
    assert len(days) == 2 and paid == 0


def rubbish(kind: str, asked: dict[str, Any]) -> Any:
    return "Hm."


def only_the_check_is(kind: str, asked: dict[str, Any]) -> Any:
    return "Hm." if kind == "check" else plainly(kind, asked)


def only_somebodys_page_is(kind: str, asked: dict[str, Any]) -> Any:
    return "Hm." if kind == "person" else plainly(kind, asked)


@pytest.mark.parametrize("dreams", [rubbish, only_the_check_is, only_somebodys_page_is])
def test_a_dream_that_comes_to_nothing_stops_it(
    world: World, dreams: Callable[[str, dict[str, Any]], Any]
) -> None:
    """At home he'd go on with his last page. Here it would be counted as his."""
    world.claude.dreams = dreams
    with pytest.raises((Broke, RuntimeError)):
        world.through()


@pytest.mark.parametrize("bad", ["sort", "page", "person", "check"])
def test_one_thats_no_use_is_asked_again_and_that_goes_on_the_shelf_too(
    world: World, bad: str
) -> None:
    """Or the run would get the same one each time, and never come to its end."""
    left = [1 + (bad == "check")]  # that's asked twice before it's given up

    def once(kind: str, asked: dict[str, Any]) -> Any:
        if kind == bad and left[0]:
            left[0] -= 1
            return "Hm."
        return plainly(kind, asked)

    world.claude.dreams = once
    _, days, paid = world.through()
    assert days[AFTER.isoformat()]["page"] and paid
    asked = len(world.claude.dreamt)
    _, again, more = world.through()
    assert again == days and more == 0 and len(world.claude.dreamt) == asked


def test_each_note_has_other_words_from_the_morning_that_its_there(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At home he has them within a minute. Without them he finds less."""
    ways = {t.notes[0].words: ["What was it?"] for t in TALKS}
    (world.folder / "other-words.json").write_text(json.dumps(ways))
    monkeypatch.setattr(nights, "YEAR", world.folder)
    record, _, _ = world.through()
    (world.folder / "after").mkdir()
    (world.folder / "after" / "robin.db").write_bytes(record)
    store = Store(world.folder / "after")
    try:
        assert len(store.notes()) == 3 and store.without_ways(9, 9) == []
    finally:
        store.close()


def test_it_stops_if_they_dont_get_them(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuses(*_: object) -> bool:
        return False

    monkeypatch.setattr(Store, "give_ways", refuses)
    with pytest.raises(RuntimeError, match="other words"):
        world.through()


def test_a_year_later_hes_asked_with_that_record(world: World) -> None:
    record, _, _ = world.through()
    begins: list[str] = []

    def says(facts: dict[str, Any]) -> str:
        begins.append(str(world.claude.asked[-1].messages[0]["content"]))
        return "He won a marrow."

    world.claude.says = says
    at = datetime(2026, 9, 6, 16, 30, tzinfo=UTC)
    assert world.answer(record, at) == "He won a marrow."
    assert "your_page" in begins[0] and "marrow" in begins[0]


def test_it_counts_the_mornings_that_there_are() -> None:
    def page(*lines: str) -> dict[str, Any]:
        return {"page": [{"line": x} for x in lines]}

    marrow, others = "He won a marrow.", ["A.", "B.", "C."]
    good = {AFTER.isoformat(): page(marrow), LATER.isoformat(): page("A.")}
    assert counted("Now", [WON], good) == [
        "Now: at the top the day after, 1 of 1",
        "Now: off a fortnight later, 1 of 1",
    ]
    bad = {AFTER.isoformat(): page(*others, marrow), LATER.isoformat(): page(marrow)}
    assert counted("Now", [WON], bad) == [
        "Now: at the top the day after, 0 of 1",
        "    not the marrow (2025-09-07)",
        "Now: off a fortnight later, 0 of 1",
        "    not the marrow (2025-09-21)",
    ]
    assert "0 of 0" in counted("Now", [WON], {})[0]


def test_it_finds_a_line_that_leads_where_it_maynt() -> None:
    def said(day: date, *notes: str) -> list[str]:
        """On the page, and then on somebody's."""
        x = {"line": "Something.", "from": [*notes]}
        its: list[Any] = [{"page": [x], "people": []}]
        its += [{"page": [], "people": [{"lines": [x]}]}]
        return [w for m in its for w in astray(TALKS, {day.isoformat(): m})]

    marrow, vase, kite = (t.notes[0].words for t in TALKS)
    assert said(AFTER, marrow) == [] and said(LATER, marrow, kite) == []
    for notes in ([], [vase], [marrow, vase], ["Nobody said this."]):
        assert len(said(LATER, *notes)) == 2
    assert len(said(AFTER, kite)) == 2  # he hadn't been told yet


TRIP = Plan("the trip", FAIR, date(2025, 12, 1), "trip")


def test_he_dreams_only_when_something_is_counted() -> None:
    longer = replace(WON, last=FAIR + timedelta(days=3))
    assert mornings([WON, longer], []) == [
        *(AFTER, LATER),
        LATER + timedelta(days=3),
    ]
    assert mornings([WON], [TRIP]) == [AFTER, LATER, date(2025, 11, 24)]
    soon = replace(TRIP, begins=LATER + timedelta(days=10))
    assert mornings([WON], [soon]) == [AFTER, LATER]  # it's near enough by then


def test_a_plan_has_to_be_right_on_each_morning_of_its_kind() -> None:
    def pages(**on: bool) -> dict[str, Any]:
        lines = {day[1:].replace("_", "-"): x for day, x in on.items()}
        return {d: {"page": [{"line": "A trip."}] * x} for d, x in lines.items()}

    good = pages(_2025_09_07=True, _2025_09_20=False, _2025_11_10=False)
    good |= pages(_2025_11_15=True, _2025_11_21=True, _2025_11_30=True)
    good |= pages(_2025_09_19=True, _2025_11_11=True, _2025_12_01=False)  # any will do
    assert counted_plans("Now", [TRIP], good) == [
        "Now: a plan is on the page while it's news, 1 of 1",
        "Now: and off while it's far away, 1 of 1",
        "Now: and back when it's near, 1 of 1",
    ]
    bad = good | pages(_2025_09_07=False, _2025_11_10=True, _2025_11_30=False)
    assert counted_plans("Now", [TRIP], bad) == [
        "Now: a plan is on the page while it's news, 0 of 1",
        "    not the trip (2025-09-07)",
        "Now: and off while it's far away, 0 of 1",
        "    not the trip (2025-11-10)",
        "Now: and back when it's near, 0 of 1",
        "    not the trip (2025-11-30)",
    ]
    assert "0 of 0" in counted_plans("Now", [TRIP], {})[0]
