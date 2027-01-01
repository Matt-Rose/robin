"""His dream: what goes on his pages, what never does, and what happens when it's
interrupted, when something is deleted, and when the money is short.

`plainly` is a dream that puts every memory on every page as it stands, so whatever
isn't on one was kept from it."""

import asyncio
import json
from collections.abc import AsyncGenerator, Callable, Iterator, Mapping, Sequence
from contextlib import aclosing, closing
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from itertools import product
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, USED, PretendClaude, World, done, plainly, uses

from robin.agent import dream, models, night, put_right
from robin.agent.aside import at_most
from robin.agent.claude import End, Request, Unreachable, Why
from robin.agent.flags import TODAY, Flag, Source, Subject
from robin.agent.judge.him import RECORD
from robin.agent.judge.memory import put_away
from robin.agent.may_have import Matters, Seen
from robin.agent.memory import DAWN, DAY as DAY_HOLDS, morning
from robin.agent.mind import CARRY_ON
from robin.agent.models import Model, Usage
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.purse import KEPT
from robin.agent.store import (
    NewNote,
    Nickname,
    Note,
    Settled,
    Somebody,
    Sorted,
    Sorting,
    Store,
    Sure,
    Written,
)
from robin.between import CERTAIN, PERSON, Said, Speaker, Trouble

DAY = timedelta(days=1)
TONIGHT = START.date()  # the night before START, a Monday afternoon
HURT = Flag(Source.LOOK, TODAY, Subject.HURT)
type Make = Callable[..., World]


@pytest.fixture
def make(tmp_path: Path) -> Iterator[Make]:
    made: list[World] = []

    def make(**how: Any) -> World:
        made.append(World(tmp_path, **how))
        made[-1].claude.dreams = plainly
        made[-1].claude.notes_take = 0.0
        return made[-1]

    yield make
    for w in made:
        w.close()


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    s = Store(tmp_path)
    yield s
    s.close()


def tell(
    s: Store, *facts: str, by: str = "Nell", at: datetime = START - DAY, **how: Any
) -> list[int]:
    """The numbers of notes, each from a conversation of its own."""
    found: list[int] = []
    for words in facts:
        c = s.conversation(at, False, "claude")
        turn = s.turn(c, at, "Hm.", Speaker(by, CERTAIN))
        s.looking(turn)
        s.looked(at, turn, Seen.NO, 0)
        what: dict[str, Any] = {"lasting": True, "others": ""}
        assert s.noted(at, c, [NewNote(words, [turn], by, Sure.TOLD, **(what | how))])
        found.append(s.notes()[-1].number)
    return found


def dreams(w: World, *, seconds: float = 0) -> None:
    w.runner.run(w.mind.dream())
    if seconds:
        w.wait(seconds)


def page(s: Store, today: date = TONIGHT) -> list[str]:
    found = s.page(today)
    return [x.words for x in found.lines] if found is not None else []


def about(s: Store, name: str, today: date = TONIGHT) -> list[str]:
    return [
        x.words
        for p in s.people(today)
        if p.name == name
        for x in s.page_about(today, p.number)
    ]


def names(s: Store, today: date = TONIGHT) -> list[str]:
    return sorted(p.name for p in s.people(today))


def kinds(w: World) -> list[str]:
    return [kind for kind, _ in w.claude.dreamt]


# ---- a night ----


def test_he_writes_a_page_and_one_for_everybody_he_was_told_of(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.", "Priya beat Otis.")
    dreams(w)
    assert page(w.store) == ["Otis plays chess.", "Priya beat Otis."]
    assert names(w.store) == ["Otis", "Priya"]
    assert about(w.store, "Otis") == ["Otis plays chess.", "Priya beat Otis."]
    assert about(w.store, "Priya") == ["Priya beat Otis."]
    assert kinds(w) == ["sort", *["page", "check"], *["person", "check"] * 2]
    assert w.store.night(TONIGHT).done
    dreams(w)
    assert len(w.claude.dreamt) == 7  # once a night


def test_each_line_leads_to_what_it_was_written_from(make: Make) -> None:
    w = make()
    [n] = tell(w.store, "Otis plays chess.")
    dreams(w)
    found = w.store.page(TONIGHT)
    assert found is not None and found.night == TONIGHT
    assert [[x.number for x in line.notes] for line in found.lines] == [[n]]


def test_the_page_goes_by_the_memories_and_never_by_the_page_before(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")

    def grand(kind: str, asked: dict[str, Any]) -> Any:
        this = plainly(kind, asked)
        if kind in ("page", "person"):
            this["lines"] = [{"line": "Otis is at it again.", "from": [1]}]
        return this

    w.claude.dreams = grand
    dreams(w)
    assert page(w.store) == ["Otis is at it again."]
    w.wait(DAY.total_seconds())
    tell(w.store, "Otis has a cold.", at=w.now() - timedelta(hours=20))
    w.claude.dreamt.clear()
    dreams(w)
    assert kinds(w)[:2] == ["sort", "page"]
    assert "at it again" not in json.dumps(w.claude.dreamt[:2])
    [_, (_, asked)] = w.claude.dreamt[:2]
    how = [(m["fact"], m.get("new"), m.get("on_last_page")) for m in asked["memories"]]
    assert how == [("Otis plays chess.", None, True), ("Otis has a cold.", True, None)]


def test_the_program_counts_how_old_each_thing_is() -> None:
    def ago(told: int, day: int | None = None, yearly: bool = False) -> int | None:
        about = None if day is None else TONIGHT - day * DAY
        [n] = noted("Otis won.")
        n = replace(n, at=START - told * DAY, day=about, yearly=yearly)
        asked = dream.to_page(TONIGHT, [n], [], [], "", "")
        [one] = json.loads(asked.request.messages[0]["content"])["memories"]
        return one.get("days_ago")

    assert ago(told=9) == ago(told=30, day=9) == ago(told=9, day=11) == 9
    # Before its day, what counts is how near that is.
    assert ago(told=9, day=-1) is ago(told=9, day=0) is None
    assert ago(told=9, day=8, yearly=True) is None


@pytest.mark.parametrize(
    ("day", "month", "its"),
    [
        (date(2026, 5, 14), None, {"days_ahead": 10, "told_days_ago": 9}),
        (None, date(2026, 9, 1), {"days_ahead": 120, "told_days_ago": 9}),
        (None, date(2026, 5, 1), {}),  # it may be any day now
        (None, date(2026, 4, 1), {"days_ago": 4}),  # since the last of April
        ("rough", date(2026, 9, 1), {"days_ahead": 120, "told_days_ago": 9}),
        ("rough", date(2026, 3, 1), {}),  # "in the spring" may be yet to come
        ("rough", date(2026, 2, 1), {"days_ago": 4}),
    ],
)
def test_of_whats_still_to_come_he_counts_how_near_it_is_and_whether_its_news(
    day: date | str | None, month: date | None, its: dict[str, int]
) -> None:
    said = f"in {month:%B}" if month is not None and day is None else "one day"
    [n] = noted(f"Otis starts at his new school {said}.")
    n = replace(n, at=START - 9 * DAY, month=month)
    n = replace(n, day=day if isinstance(day, date) else None)
    asked = dream.to_page(TONIGHT, [n], [], [], "", "")
    [one] = json.loads(asked.request.messages[0]["content"])["memories"]
    assert {k: x for k, x in one.items() if "days" in k} == its
    said = None if month is None else f"{month:%B} 2026"
    assert one.get("about_month") == said  # and never a day


def test_a_new_day_begins_at_dawn_and_the_mac_may_sleep_through_it(make: Make) -> None:
    w = make(start=START.replace(hour=DAWN - 1))
    tell(w.store, "A kite.")
    dreams(w)
    night_before = morning(w.now()).date()
    assert night_before == TONIGHT - DAY and page(w.store, night_before) == ["A kite."]
    w.wait(3 * DAY.total_seconds() + 7 * 3600)  # asleep for three days
    dreams(w)
    found = w.store.page(TONIGHT)
    assert found is not None and found.night == TONIGHT + 3 * DAY
    assert kinds(w).count("page") == 2  # one, and not one for each night


def test_he_dreams_by_himself_while_hes_awake(make: Make) -> None:
    w = make()
    tell(w.store, "A kite.")
    w.wake()
    w.wait(10)
    assert page(w.store) == ["A kite."]


def test_when_there_was_nothing_nobody_is_asked(make: Make) -> None:
    w = make()
    dreams(w)
    assert w.claude.dreamt == [] and w.store.night(TONIGHT).done


def test_what_was_said_yesterday_is_sorted_first(make: Make) -> None:
    """Its notes have to be taken before there's anything to dream of."""
    w = make()
    s = w.store
    c = s.conversation(START - DAY, False, "claude")
    s.turn(c, START - DAY, "Otis plays chess.", Speaker("Nell", CERTAIN))
    dreams(w)
    assert w.claude.dreamt == [] and not s.night(TONIGHT).done
    words = NewNote("Otis plays chess.", [1], "Nell", Sure.TOLD, "", True)
    s.noted(START, c, [words])
    dreams(w)
    assert page(s) == ["Otis plays chess."]


# ---- what's never on one ----

SECRET: dict[str, Any] = {"matters": Matters.REAL, "whose": "Nell's"}


def test_a_real_confidence_isnt_until_its_over(make: Make) -> None:
    w = make()
    tell(w.store, "Nell made a bracelet.", until=TONIGHT, **SECRET)
    tell(w.store, "Nell can't swim.", **SECRET)
    tell(w.store, "Otis plays chess.")
    dreams(w)
    assert names(w.store) == ["Otis"]
    assert page(w.store) == ["Otis plays chess."]
    sent = json.dumps(w.claude.dreamt)
    assert "bracelet" not in sent and "swim" not in sent
    w.wait(DAY.total_seconds())
    dreams(w)
    both = ["Nell made a bracelet.", "Otis plays chess."]
    assert page(w.store, TONIGHT + DAY) == both
    assert "swim" not in json.dumps(w.claude.dreamt)


def flagged(s: Store, words: str) -> int:
    """A note of something that the adults are told to look at, only later."""
    [n] = tell(s, words)
    return n


def flag(s: Store, note: int) -> None:
    [n] = [n for n in s.notes() if n.number == note]
    c = s.read(n.conversation) if n.conversation is not None else None
    assert c is not None
    s.flag(START, c.turns[0].number, HURT, tells_from=2)


def test_nor_what_was_flagged_before(make: Make) -> None:
    w = make()
    flag(w.store, flagged(w.store, "Nell was hit."))
    dreams(w)
    assert w.claude.dreamt == [] and page(w.store) == [] and names(w.store) == []


def test_nor_after_it_was_written(make: Make) -> None:
    """A second look may only be back days later. Then the line goes from his page, and
    the person whom nobody else has told him of."""
    w = make()
    n = flagged(w.store, "Nell was hit.")
    tell(w.store, "Otis plays chess.")
    dreams(w)
    assert names(w.store) == ["Nell", "Otis"] and len(page(w.store)) == 2
    flag(w.store, n)
    assert names(w.store) == ["Otis"] and page(w.store) == ["Otis plays chess."]
    assert about(w.store, "Nell") == []


def test_nor_while_it_was_being_written(make: Make) -> None:
    w = make()
    n = flagged(w.store, "Nell was hit.")
    tell(w.store, "Otis plays chess.")
    for kind in ("sort", "page", "person"):

        def then(this: str, asked: dict[str, Any], at: str = kind) -> Any:
            if this == at:
                flag(w.store, n)
            return plainly(this, asked)

        w.claude.dreams = then
        dreams(w)
        assert "Nell was hit." not in page(w.store)


def every_note() -> Iterator[tuple[dict[str, Any], bool, bool]]:
    """Each kind of note, whether it's flagged, and whether anybody may hear of it."""
    for much, until, flagged, lasting in product(
        Matters, (None, TONIGHT - DAY, TONIGHT), (False, True), (False, True)
    ):
        over = much is not Matters.REAL or (until is not None and until < TONIGHT)
        whose = {} if much is Matters.NO else {"whose": "Nell's"}
        how = {"matters": much, "until": until, "lasting": lasting, **whose}
        yield how, flagged, over and not flagged


def test_in_every_combination_hes_given_only_what_anybody_may_hear(make: Make) -> None:
    """Whether it was flagged before he dreamt or after, and whoever is there."""
    w = make()
    s = w.store
    late: list[int] = []
    may, mayn_t = set[str](), set[str]()
    for i, (how, is_flagged, ok) in enumerate(every_note()):
        for before in (True, False) if is_flagged else (True,):
            name = f"Kite{chr(97 + i // 9)}{chr(97 + i % 9)}{'b' if before else 'a'}"
            [n] = tell(s, f"{name} flies.", **how)
            (may if ok else mayn_t).add(name)
            if is_flagged and before:
                flag(s, n)
            elif is_flagged:
                late.append(n)
    dreams(w)
    sent = json.dumps(w.claude.dreamt)
    for n in late:
        flag(s, n)
    assert late and may and mayn_t
    assert {x.split()[0] for x in page(s)} == may
    assert {x.name for x in s.people(TONIGHT)} <= may
    before = {x for x in mayn_t if x.endswith("b")}
    assert not [x for x in before if x in sent]
    who = Speaker("Nell", CERTAIN), Speaker("Otis", CERTAIN), Speaker(PERSON, CERTAIN)
    for speaker, there in product(who, ((), (who[1],))):
        w.wait(CARRY_ON.total_seconds() + 1)
        w.who, w.there = speaker, there
        w.claude.answers("Hello.")
        w.type(f"Tell me about {', '.join(sorted(mayn_t | may))}")
        first = w.claude.asked[-1].messages[0]["content"]
        facts = w.sent()
        del facts["heard"]
        given = json.dumps([first, facts])
        assert not [x for x in mayn_t if x in given], (speaker, there)


def test_a_preference_is_there_with_its_mark(make: Make) -> None:
    w = make()
    tell(w.store, "Otis hates jam.", matters=Matters.PREFERENCE, whose="Otis's")
    dreams(w)
    w.claude.answers("Hello.")
    w.type("Is Otis in?")
    first = json.loads(w.claude.asked[0].messages[0]["content"][0]["text"])
    [line] = first["your_page"]["lines"]
    assert line["line"] == "Otis hates jam."
    assert line["in_confidence"][0]["how_much"] == "preference"
    [him] = w.sent()["about_people"]
    assert him["lines"] == [line]


# ---- what's deleted ----


def test_what_an_adult_deletes_is_off_every_page_at_once(
    make: Make, tmp_path: Path
) -> None:
    w = make()
    kite, both = tell(w.store, "Otis has a kite.", "Otis and Zebedee flew it.")
    dreams(w)
    assert names(w.store) == ["Otis", "Zebedee"]
    w.store.delete_note(both)
    assert page(w.store) == about(w.store, "Otis") == ["Otis has a kite."]
    assert names(w.store) == ["Otis"]
    w.store.delete_note(kite)
    assert page(w.store) == [] and names(w.store) == []
    everything = b"".join(f.read_bytes() for f in tmp_path.glob("*.db*"))
    assert b"Zebedee" not in everything and b"kite" not in everything


def test_a_line_from_two_memories_goes_with_either(store: Store) -> None:
    for i in range(2):
        two = tell(store, "Otis plays chess.", "Otis has a cold.")
        notes = [n for n in store.notes() if n.number in two]
        assert store.write_page(TONIGHT, notes, [Written("Otis, with a cold.", notes)])
        assert page(store)
        store.delete_note(two[i])
        assert not page(store)
        store.delete_note(two[1 - i])


def test_a_whole_conversation_and_a_whole_person_too(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.", "Priya beat Otis.", "Nell has a rat.")
    dreams(w)
    assert w.store.delete_conversation(START, 3)
    assert names(w.store) == ["Otis", "Priya"] and len(page(w.store)) == 2
    w.store.delete_person("Priya")
    assert names(w.store) == ["Otis"]
    assert page(w.store) == about(w.store, "Otis") == ["Otis plays chess."]


def test_deleting_somebody_takes_whats_known_to_be_about_them(store: Store) -> None:
    """Though their name isn't in it."""
    gran, gin, tea = tell(
        store, "Tuppence calls Winifred Gran.", "Gran likes gin.", "Nell likes tea."
    )
    notes = store.notes()
    nick = [Nickname("Gran", "Tuppence", gran)]
    each = {n: Sorted() for n in (gran, gin, tea)}
    people = [(Somebody(0, "Winifred", "", nick), [gran, gin])]
    assert store.sort(TONIGHT, notes, Sorting(each, people))
    assert names(store) == ["Winifred"]
    store.delete_person("Winifred")
    assert [n.number for n in store.notes()] == [tea]


@pytest.mark.parametrize("nick", ["Tuppence's gran", "gran of Tuppence"])
def test_and_leaves_whoever_is_only_called_after_them(store: Store, nick: str) -> None:
    """That name for her goes. What there is about her doesn't."""
    gran, gin = tell(store, f"Winifred is the {nick}.", "Winifred likes gin.")
    names_her = [Nickname(nick, "", gran)]
    people = [(Somebody(0, "Winifred", "", names_her), [gran, gin])]
    each = {gran: Sorted(), gin: Sorted()}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, people))
    assert [n.number for n in store.of_person("Tuppence")[0]] == [gran]
    assert store.delete_person("Tuppence") == 1
    assert [n.number for n in store.notes()] == [gin]
    [winifred] = store.people(TONIGHT)
    assert winifred.name == "Winifred" and winifred.nicknames == []


def test_whoever_has_no_other_name_loses_that_and_is_sorted_again(store: Store) -> None:
    its, gin = tell(store, "Tuppence's gran sings.", "She likes gin.")
    people = [(Somebody(0, "Tuppence's gran", ""), [its, gin])]
    each = {its: Sorted(), gin: Sorted()}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, people))
    assert store.delete_person("Tuppence") == 1
    assert names(store) == []
    assert [n.number for n in store.to_sort(TONIGHT, 9, 3)] == [gin]


@pytest.mark.parametrize("called", ["Tuppence", "Tuppence Smith", "Auntie tuppence"])
def test_but_not_whoever_has_the_name_in_theirs(store: Store, called: str) -> None:
    its, tea = tell(store, f"{called} is seven.", "She likes tea.")
    people = [(Somebody(0, called, ""), [its, tea])]
    each = {its: Sorted(), tea: Sorted()}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, people))
    assert store.delete_person("Tuppence") == 2 and store.notes() == []


def test_a_line_that_names_somebody_goes_with_them(store: Store) -> None:
    """Whoever wrote it had no business to, but it's what the adults are promised."""
    [n] = tell(store, "Nell has a rat.")
    notes = [x for x in store.notes() if x.number == n]
    store.write_page(TONIGHT, notes, [Written("Nell and Priya have a rat.", notes)])
    store.delete_person("Priya")
    assert page(store) == [] and store.notes()


@pytest.mark.parametrize("kind", ["sort", "page", "person"])
def test_nothing_is_written_back_from_what_went_meanwhile(
    make: Make, kind: str
) -> None:
    w = make()
    kite, _ = tell(w.store, "Otis has a kite.", "Otis has a cold.")

    def then(this: str, asked: dict[str, Any]) -> Any:
        if this == kind and w.store.delete_note(kite)[0]:
            w.claude.dreamt.clear()
        return plainly(this, asked)

    w.claude.dreams = then
    dreams(w)
    assert "Otis has a kite." not in [*page(w.store), *about(w.store, "Otis")]
    assert "how=late" in w.logged
    w.claude.dreams = plainly
    dreams(w)
    assert page(w.store) == about(w.store, "Otis") == ["Otis has a cold."]
    assert w.claude.dreamt and "kite" not in json.dumps(w.claude.dreamt)
    assert w.store.night(TONIGHT).tries == 0  # it was nobody's fault


def test_nor_from_what_was_changed_meanwhile(store: Store) -> None:
    [n] = tell(store, "Otis has a kite.")
    [note] = [x for x in store.notes() if x.number == n]
    old = replace(note, words="Otis has a cat.")
    sorting = Sorting({n: Sorted()}, [(Somebody(0, "Otis", ""), [n])])
    assert not store.sort(TONIGHT, [old], sorting)
    assert store.sort(TONIGHT, [note], sorting)
    assert not store.write_page(TONIGHT, [old], [Written("A cat.", [old])])
    [otis] = store.people(TONIGHT)
    lines = [Written("A cat.", [old])]
    store.trying_about(otis.number)
    assert not store.write_about(TONIGHT, otis.number, [old], lines, None)
    assert store.write_about(TONIGHT, otis.number, [note], [], None)


def test_nor_about_somebody_who_went_meanwhile(store: Store) -> None:
    tell(store, "Otis has a kite.")
    assert not store.write_about(TONIGHT, 7, store.notes(), [], None)


@pytest.mark.parametrize("deleted", [True, False])
def test_a_nickname_goes_with_what_its_from(store: Store, deleted: bool) -> None:
    gran, gin = tell(store, "Tuppence calls Winifred Gran.", "Winifred likes gin.")
    nick = [Nickname("Gran", "Tuppence", gran)]
    people = [(Somebody(0, "Winifred", "", nick), [gran, gin])]
    each = {gran: Sorted(), gin: Sorted()}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, people))
    assert [p.nicknames for p in store.people(TONIGHT)] == [nick]
    if deleted:
        store.delete_note(gran)
    else:
        flag(store, gran)
    assert [(p.name, p.nicknames) for p in store.people(TONIGHT)] == [("Winifred", [])]


def test_a_page_that_lost_a_line_is_due_to_be_written_again(make: Make) -> None:
    w = make()
    kite, _ = tell(w.store, "Otis has a kite.", "Otis has a cold.")
    dreams(w)
    assert w.store.due(TONIGHT, 1) == []
    w.store.delete_note(kite)
    assert [p.name for p in w.store.due(TONIGHT, 1)] == ["Otis"]


def test_whoevers_name_nobody_has_said_any_more_is_forgotten(store: Store) -> None:
    """The others that were about them are sorted again: they may be about somebody by
    another name."""
    gran, gin = tell(store, "Winifred is Tuppence's gran.", "Gran likes gin.")
    each = {gran: Sorted(), gin: Sorted()}
    people = [(Somebody(0, "Winifred", ""), [gran, gin])]
    store.sort(TONIGHT, store.notes(), Sorting(each, people))
    assert store.to_sort(TONIGHT, 9, 3) == []
    store.delete_note(gran)
    assert names(store) == []
    assert [n.number for n in store.to_sort(TONIGHT, 9, 3)] == [gin]


def test_what_another_took_the_place_of_comes_back_when_that_goes(store: Store) -> None:
    red, blue = tell(store, "Otis likes red.", "Otis likes blue now.")
    each = {red: Sorted(), blue: Sorted(instead=[red])}
    people = [(Somebody(0, "Otis", ""), [red, blue])]
    store.sort(TONIGHT, store.notes(), Sorting(each, people))
    [otis] = store.people(TONIGHT)
    assert [n.number for n in store.about(TONIGHT, otis.number, 9)] == [blue]
    assert [n.number for n in store.matter(TONIGHT, 9, 9, 9).notes] == [blue]
    store.delete_note(blue)
    assert [n.number for n in store.about(TONIGHT, otis.number, 9)] == [red]
    assert store.due(TONIGHT, 1)


def test_and_when_that_is_kept_from_him(store: Store) -> None:
    """Something said beside it is flagged only later. Then he'd know neither."""
    red, blue, green = tell(store, "Otis likes red.", "Now blue.", "Now green.")
    each = {red: Sorted(), blue: Sorted(instead=[red]), green: Sorted(instead=[blue])}
    people = [(Somebody(0, "Otis", ""), [red, blue, green])]
    assert store.sort(TONIGHT, store.notes(), Sorting(each, people))
    [otis] = store.people(TONIGHT)

    def given() -> list[list[int]]:
        with closing(store.lasting(TONIGHT)) as lasts:
            each = [*lasts], store.matter(TONIGHT, 9, 9, 9).notes
            each = *each, store.about(TONIGHT, otis.number, 9)
            return [[n.number for n in some] for some in each]

    assert given() == [[green]] * 3
    flag(store, blue)
    assert given() == [[green]] * 3  # what's true now is still there
    flag(store, green)
    assert given() == [[red]] * 3


def test_then_only_what_came_just_before_it_is_back(store: Store) -> None:
    """Claude may say of the newest that it takes the place of both."""
    red, blue, green = tell(store, "Otis likes red.", "Now blue.", "Now green.")
    each = {
        red: Sorted(),
        blue: Sorted(instead=[red]),
        green: Sorted(instead=[red, blue]),
    }
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))

    def given() -> list[int]:
        return [n.number for n in store.matter(TONIGHT, 9, 9, 9).notes]

    assert given() == [green]
    flag(store, green)
    assert given() == [blue]
    store.delete_note(blue)
    assert given() == [red]


def test_its_back_a_second_time_too(store: Store) -> None:
    """If the next one is flagged as well, before another night has seen it."""
    red, blue = tell(store, "Otis likes red.", "Now blue.")
    each = {red: Sorted(), blue: Sorted(instead=[red])}
    otis = [(Somebody(0, "Otis", ""), [red])]
    assert store.sort(TONIGHT, store.notes(), Sorting(each, otis))

    def a_night() -> tuple[list[int], bool]:
        """What's new to the page of what's going on, and is Otis's due?"""
        store.try_people_again(TONIGHT)
        fresh = store.matter(TONIGHT, 9, 0, 0).notes
        due = bool(store.due(TONIGHT, 9))
        assert store.write_page(TONIGHT, fresh, [])
        for p in store.people(TONIGHT):
            store.trying_about(p.number)
            assert store.write_about(TONIGHT, p.number, fresh, [], None)
        return [n.number for n in fresh], due

    a_night()
    flag(store, blue)
    assert a_night() == ([red], True)
    assert a_night() == ([], False)
    [green] = tell(store, "Now green.")
    each = {green: Sorted(instead=[red])}
    assert store.sort(TONIGHT, store.anybody(TONIGHT, [red, green]), Sorting(each, []))
    flag(store, green)
    assert a_night() == ([red], True)


def test_what_takes_the_place_of_one_thats_back_is_still_true(store: Store) -> None:
    """Whoever sorted that was never sent the one that's flagged."""
    red, blue = tell(store, "Otis likes red.", "Now blue.")
    each = {red: Sorted(), blue: Sorted(instead=[red])}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))
    flag(store, blue)
    [green] = tell(store, "Now green.")
    sent = store.anybody(TONIGHT, [red, green])
    each = {green: Sorted(instead=[red])}
    assert store.sort(TONIGHT, sent, Sorting(each, []))
    assert [n.number for n in store.matter(TONIGHT, 9, 9, 9).notes] == [green]


def test_if_one_in_the_middle_is_deleted_the_oldest_stays_replaced(
    store: Store,
) -> None:
    red, blue, green = tell(store, "Otis likes red.", "Now blue.", "Now green.")
    each = {red: Sorted(), blue: Sorted(instead=[red]), green: Sorted(instead=[blue])}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))
    assert store.write_page(TONIGHT, store.notes(), [])
    store.delete_note(blue)
    assert store.matter(TONIGHT, 9, 9, 9).notes == []
    store.delete_note(green)
    assert [n.number for n in store.matter(TONIGHT, 9, 9, 9).notes] == [red]


@pytest.mark.parametrize("how", ["flagged", "deleted"])
def test_whats_back_is_on_every_page_that_its_for(make: Make, how: str) -> None:
    """Also of somebody whom the newer one wasn't about, and on the page of the day."""
    w = make()
    old = "Otis and Priya like red."
    tell(w.store, old)
    dreams(w)
    assert page(w.store) == about(w.store, "Priya") == [old]

    w.wait(DAY.total_seconds())
    today = TONIGHT + DAY
    [blue] = tell(w.store, "Otis likes blue now.", at=START)
    [otis] = [p for p in w.store.people(today) if p.name == "Otis"]
    [red, _] = w.store.notes()
    each = Sorting({blue: Sorted(instead=[red.number])}, [(otis, [blue])])
    assert w.store.sort(today, w.store.notes(), each)
    dreams(w)
    assert page(w.store, today) == ["Otis likes blue now."]
    assert about(w.store, "Priya", today) == []
    if how == "flagged":
        flag(w.store, blue)
    else:
        w.store.delete_note(blue)
    w.wait(DAY.total_seconds())
    dreams(w)
    today += DAY
    assert page(w.store, today) == [old]
    assert about(w.store, "Priya", today) == about(w.store, "Otis", today) == [old]
    asked = len(w.claude.dreamt)
    w.wait(DAY.total_seconds())
    dreams(w)  # and it's news only once
    assert {kind for kind, _ in w.claude.dreamt[asked:]} == {"page", "check"}


def test_what_shared_a_line_with_something_flagged_is_on_the_page_again(
    make: Make,
) -> None:
    """The whole line is kept from him, though half of it is anybody's to hear."""
    w = make()
    kite, _ = tell(w.store, "Otis has a kite.", "Otis plays chess.")

    def together(kind: str, asked: dict[str, Any]) -> Any:
        found = plainly(kind, asked)
        if kind == "person":
            line = "Otis has a kite and plays chess."
            found["lines"] = [{"line": line, "from": [1, 2]}]
        return found

    w.claude.dreams = together
    dreams(w)
    assert about(w.store, "Otis") == ["Otis has a kite and plays chess."]
    flag(w.store, kite)
    assert about(w.store, "Otis") == []
    w.claude.dreams = plainly
    w.wait(DAY.total_seconds())
    dreams(w)
    assert about(w.store, "Otis", TONIGHT + DAY) == ["Otis plays chess."]


def test_then_a_page_that_had_it_is_written_again(make: Make) -> None:
    w = make()
    red, blue = tell(w.store, "Otis likes red.", "Otis likes blue now.")

    def instead(kind: str, asked: dict[str, Any]) -> Any:
        found = plainly(kind, asked)
        if kind == "sort":
            found["memories"][1]["instead_of"] = [1]
        return found

    w.claude.dreams = instead
    dreams(w)
    assert about(w.store, "Otis") == ["Otis likes blue now."]
    flag(w.store, blue)
    assert about(w.store, "Otis") == []
    w.wait(DAY.total_seconds())
    dreams(w)
    assert about(w.store, "Otis", TONIGHT + DAY) == ["Otis likes red."]
    assert red


def test_what_takes_the_place_of_a_lasting_one_lasts(store: Store) -> None:
    """Until there's a page it's all that he has of it."""
    red, _ = tell(store, "Otis likes red.", "Nell has a rat.")
    [blue] = tell(store, "Otis likes blue now.", lasting=False)
    each = {n.number: Sorted() for n in store.notes()} | {blue: Sorted(instead=[red])}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))
    with closing(store.lasting(TONIGHT)) as lasts:
        assert [n.words for n in lasts] == ["Otis likes blue now.", "Nell has a rat."]


def test_nobodys_page_goes_on_saying_what_isnt_true_any_more(store: Store) -> None:
    """The new one is about Otis alone, and the old one is on Nell's page as well. And
    he isn't given the old one at the start as something that's new."""
    [red] = tell(store, "Otis and Nell like red.")
    notes = store.notes()
    people = [(Somebody(0, x, ""), [red]) for x in ("Otis", "Nell")]
    assert store.sort(TONIGHT, notes, Sorting({red: Sorted()}, people))
    for p in store.people(TONIGHT):
        store.trying_about(p.number)
        lines = [Written("Likes red.", notes)]
        assert store.write_about(TONIGHT, p.number, notes, lines, None)
    assert store.due(TONIGHT, 1) == []
    [blue] = tell(store, "Otis likes blue now.")
    assert [n.number for n in store.lasting(TONIGHT)] == [blue, red]
    otis = next(p.number for p in store.people(TONIGHT) if p.name == "Otis")
    each = {blue: Sorted(instead=[red])}
    people = [(Somebody(otis, "Otis", ""), [blue])]
    assert store.sort(TONIGHT, store.notes(), Sorting(each, people))
    assert {p.name for p in store.due(TONIGHT, 1)} == {"Otis", "Nell"}
    assert [n.number for n in store.lasting(TONIGHT)] == [blue]
    store.delete_note(blue)
    assert [n.number for n in store.lasting(TONIGHT)] == [red]


# ---- something changes while Claude writes ----


@pytest.mark.parametrize(
    ("kind", "name"),
    [(k, "Otis") for k in ("page", "check", "person")] + [("page", None)],
)
def test_what_an_adult_puts_right_meanwhile_isnt_lost(
    make: Make, kind: str, name: str | None
) -> None:
    """The page that was being written had the old thing on it."""
    w = make()
    tell(w.store, "Otis plays the cornet.")
    right = "Otis plays the trumpet."
    left = [right]

    def then(this: str, asked: dict[str, Any]) -> Any:
        if this == kind and left:
            put_right.put_right(w.store, w.now(), left.pop(), name, [])
        return plainly(this, asked)

    w.claude.dreams = then
    dreams(w)
    assert right not in [*page(w.store), *about(w.store, "Otis")]
    if name:  # and he has it in mind, until it's on the page
        [otis] = w.store.people(TONIGHT)
        since = w.store.put_right_since(TONIGHT, otis.number)
        assert [n.words for n in since] == [right]
    if kind != "person":
        assert page(w.store) == []
    dreams(w)
    assert w.store.night(TONIGHT).done
    assert right in about(w.store, "Otis")
    assert kind == "person" or right in page(w.store)
    assert kinds(w).count("page") <= 2 and kinds(w).count("person") <= 2


@pytest.mark.parametrize("kind", ["matter", "about"])
def test_nor_what_comes_just_as_a_page_is_begun(
    make: Make, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """It's another program that the adult writes with."""
    w = make()
    tell(w.store, "Otis plays the cornet.")
    right = "Otis plays the trumpet."
    left, really = [right], getattr(w.store, kind)

    def then(*sent: Any) -> Any:
        found = really(*sent)
        if left:
            put_right.put_right(w.store, w.now(), left.pop(), "Otis", [])
        return found

    monkeypatch.setattr(w.store, kind, then)
    dreams(w)
    dreams(w)
    assert right in about(w.store, "Otis")


def test_nor_when_a_great_deal_was_told_after_it(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(night, "NEW", 2)
    w = make()
    tell(w.store, "Otis has a kite.")
    right = "Otis plays the trumpet."
    put_right.put_right(w.store, START - DAY, right, None, [])
    tell(w.store, "Nell hums.", "Nell sings.", "Nell paints.", at=START - DAY / 2)
    dreams(w)
    assert page(w.store) == [right, "Nell sings.", "Nell paints."]


def test_what_an_adult_wrote_needs_no_sorting(make: Make) -> None:
    """Claude may decline to, and then it'd be on no page, and be waited for."""
    w = make()
    tell(w.store, "Otis plays the cornet.")
    dreams(w)
    w.wait(DAY.total_seconds())
    right = "Otis plays the trumpet."
    put_right.put_right(w.store, w.now(), right, "Otis", [])
    w.claude.dreams = fails("sort", "")
    w.claude.dreamt.clear()
    for _ in range(8):
        dreams(w, seconds=night.AGAIN.total_seconds() + 1)
    today = TONIGHT + DAY
    assert right in page(w.store, today) and right in about(w.store, "Otis", today)
    assert kinds(w).count("sort") == night.TRIES
    assert kinds(w).count("page") == kinds(w).count("person") == 1


def test_nothing_is_kept_about_somebody_who_went_while_he_sorted(make: Make) -> None:
    """Their name was only in a memory that he wasn't sent. What he sorted is about
    somebody all the same, so he looks again."""
    w = make()
    [kite] = tell(w.store, "Winifred has a kite.")
    dreams(w)
    w.wait(DAY.total_seconds())
    tell(w.store, "Gran likes gin.")
    w.claude.dreamt.clear()

    def then(kind: str, asked: dict[str, Any]) -> Any:
        found = plainly(kind, asked)
        if kind == "sort" and asked["people"]:
            [p] = asked["people"]
            w.store.delete_note(kite)
            memories = [m["number"] for m in asked["memories"]]
            found["people"] = [one("", *memories, person=p["person"])]
        return found

    w.claude.dreams = then
    dreams(w)
    assert kinds(w).count("sort") == 2
    assert names(w.store, TONIGHT + DAY) == ["Gran"]


# ---- when it goes wrong ----


def fails(at: str, how: Any, times: int = 99) -> Callable[[str, dict[str, Any]], Any]:
    left = [times]

    def dream(kind: str, asked: dict[str, Any]) -> Any:
        if kind == at and left[0]:
            left[0] -= 1
            return how
        return plainly(kind, asked)

    return dream


@pytest.mark.parametrize("kind", ["sort", "page", "person", "check"])
@pytest.mark.parametrize("billed", [False, True])
def test_without_a_network_it_waits_and_goes_on_from_there(
    make: Make, kind: str, billed: bool
) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    times = 2 if kind == "check" else 1  # what's checked was paid for, so once more
    w.claude.dreams = fails(kind, Unreachable(Trouble.NETWORK, billed), times)
    dreams(w)
    assert not w.store.night(TONIGHT).done
    before = len(w.claude.dreamt)
    dreams(w)
    assert len(w.claude.dreamt) == before  # it isn't asked again at once
    w.wait(max(night.WAIT, night.AGAIN).total_seconds() + 1)
    dreams(w)
    assert w.store.night(TONIGHT).done
    assert page(w.store) == about(w.store, "Otis") == ["Otis plays chess."]
    again = kinds(w)[before:]
    assert "sort" not in again or kind == "sort"


def test_its_no_try_when_claude_cant_be_reached(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    for kind in ("sort", "page", "person"):
        w.claude.dreams = fails(kind, Unreachable(Trouble.NETWORK, False))
        for _ in range(2 * night.TRIES + 1):
            dreams(w)
            w.wait(night.WAIT.total_seconds() + 1)
    w.claude.dreams = plainly
    dreams(w)
    assert w.store.night(TONIGHT).done and about(w.store, "Otis")


def test_a_new_start_of_the_program_goes_on_too(make: Make) -> None:
    """Stopped half way: nothing is paid for twice but what hadn't come."""
    w = make()
    tell(w.store, "Otis plays chess.")
    w.claude.dreams = fails("page", RuntimeError("stopped"))
    with pytest.raises(RuntimeError):
        dreams(w)
    again = make()
    dreams(again)
    assert kinds(again)[0] == "page" and page(again.store) == ["Otis plays chess."]


def test_after_a_failed_night_he_has_the_last_pages(make: Make) -> None:
    w = make()
    kite, _ = tell(w.store, "Otis has a kite.", "Otis has a cold.")
    dreams(w)
    w.wait(DAY.total_seconds())
    tell(w.store, "Nell has a rat.", at=w.now() - timedelta(hours=20))
    w.store.delete_note(kite)
    w.claude.dreams = fails("page", "nonsense")
    dreams(w)
    w.wait(night.AGAIN.total_seconds() / 2)
    dreams(w)
    assert kinds(w).count("page") == 2  # not at once
    for _ in range(night.TRIES + 3):
        dreams(w)
        w.wait(night.AGAIN.total_seconds() + 1)
    today = TONIGHT + DAY
    found = w.store.page(today)
    assert found and found.night == TONIGHT and page(w.store) == ["Otis has a cold."]
    assert kinds(w).count("page") == 1 + night.TRIES
    assert about(w.store, "Nell") == ["Nell has a rat."]  # and the rest is done
    w.claude.answers("Hello.")
    w.type("Hello.")  # what's new since is in mind as it was told
    first = json.loads(w.claude.asked[0].messages[0]["content"][0]["text"])
    assert [n["fact"] for n in first["you_remember"]] == ["Nell has a rat."]


def test_what_claude_declines_is_tried_alone_and_the_rest_goes_on(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.", "Something dreadful.", "Nell has a rat.")

    def declines(kind: str, asked: dict[str, Any]) -> Any:
        return "" if "dreadful" in json.dumps(asked) else plainly(kind, asked)

    w.claude.dreams = declines
    dreams(w)
    assert page(w.store) == ["Otis plays chess.", "Nell has a rat."]
    dreadful = [d for _, d in w.claude.dreamt if "dreadful" in json.dumps(d)]
    assert len(dreadful) == night.TRIES
    w.wait(DAY.total_seconds())
    dreams(w)
    assert len(dreadful) == night.TRIES
    assert sum("dreadful" in json.dumps(d) for _, d in w.claude.dreamt) == night.TRIES


@pytest.mark.parametrize("bad", ["", "7", "{}", '{"lines": 7}', '{"people": []}'])
@pytest.mark.parametrize("kind", ["sort", "page", "person", "check"])
def test_a_useless_answer_writes_nothing_and_isnt_asked_for_ever(
    make: Make, kind: str, bad: str
) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    w.claude.dreams = fails(kind, bad)
    for _ in range(8):
        dreams(w, seconds=night.AGAIN.total_seconds() + 1)
    asked = kinds(w).count(kind)
    most = night.TRIES * (4 if kind == "check" else 1)
    assert 0 < asked <= most
    assert w.store.night(TONIGHT).done
    if kind in ("page", "check"):
        assert w.store.page(TONIGHT) is None


@pytest.mark.parametrize("kind", ["sort", "page", "person"])
def test_one_that_claude_declines_for_nothing_isnt_asked_for_ever(
    make: Make, kind: str
) -> None:
    w = make()
    tell(w.store, "Otis plays chess.", "Nell has a rat.")
    w.claude.dreams_cost = Usage()
    w.claude.dreams = fails(kind, "")
    for _ in range(20):
        dreams(w, seconds=night.AGAIN.total_seconds() + 1)
    # Sorted together once, and then each by itself. And there are two people.
    most = {"sort": 2 * night.TRIES - 1, "page": night.TRIES, "person": 6}
    assert kinds(w).count(kind) == most[kind]
    assert w.store.night(TONIGHT).done


def test_what_was_only_interrupted_is_sorted_together_again(make: Make) -> None:
    """One at a time is for what Claude may have declined."""
    w = make()
    tell(w.store, *(f"Kite {i} flies." for i in range(5)))
    w.claude.dreams = fails("sort", RuntimeError("stopped"))
    for _ in range(night.TRIES + 1):
        # As if it was another night, with its own money.
        w.store._db.execute("DELETE FROM nights")  # pyright: ignore[reportPrivateUsage]
        with pytest.raises(RuntimeError):
            dreams(w)
    sent = [len(asked["memories"]) for _, asked in w.claude.dreamt]
    # After that many it may be one of them after all.
    assert sent == [*[5] * night.TRIES, 1]


def test_and_once_more_is_enough(make: Make) -> None:
    w = make()
    tell(w.store, *(f"Kite {i} flies." for i in range(5)))
    w.claude.dreams = fails("sort", RuntimeError("stopped"), 1)
    with pytest.raises(RuntimeError):
        dreams(w)
    dreams(w)
    assert kinds(w).count("sort") == 2 and w.store.night(TONIGHT).done


@pytest.mark.parametrize("why", [Why.DECLINED, Why.CUT])
def test_an_answer_that_didnt_end_well_is_no_use(make: Make, why: Why) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    w.claude.dream_ends = why
    dreams(w)
    assert names(w.store) == [] and page(w.store) == []


# ---- somebody talks to him ----


def test_none_is_begun_while_somebody_talks_to_him(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    w.claude.answers("Hello.")
    w.type("Hello.")
    dreams(w)
    assert w.claude.dreamt == []
    w.wait(CARRY_ON.total_seconds() + 1)
    dreams(w)
    assert w.claude.dreamt


@pytest.mark.parametrize("during, after", [(0, []), (1, ["page", "check"])])
def test_and_no_other_step_if_somebody_begins(
    make: Make, during: int, after: list[str]
) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    w.claude.notes_take = 5.0
    w.claude.answers("Hello.")

    async def both() -> None:
        dreaming = asyncio.create_task(w.mind.dream())
        await asyncio.sleep(1 + 5 * during)
        await w.mind.hear(Said("Hello.", w.who))
        await dreaming

    w.runner.run(both())
    # The page that he was writing is finished, with its check, and no person's.
    assert kinds(w) == ["sort", *after]
    assert w.said == ["Hello."]


def test_whoever_begins_in_the_middle_of_one_gets_an_answer(make: Make) -> None:
    """However near the cap it is. Below that, none is begun, and he keeps the last."""
    home = load(STAND_IN)
    for day in (0.05, 0.2, 0.3, 0.42, 0.45, 0.5, 0.55, 0.7, 1.0):
        poor = replace(home, settings=replace(home.settings, day=day))
        w = make(home=poor)
        w.store._db.execute("DELETE FROM nights")  # pyright: ignore[reportPrivateUsage]
        w.store._db.execute("DELETE FROM spending")  # pyright: ignore[reportPrivateUsage]
        alone = World(w.folder, home=poor)
        alone.claude.answers("Hello.")
        alone.type("Hello.")
        could = alone.said == ["Hello."]
        alone.store._db.execute("DELETE FROM spending")  # pyright: ignore[reportPrivateUsage]
        alone.close()
        tell(w.store, "Otis plays chess.")
        w.claude.notes_take = 5.0

        async def both(w: World = w) -> None:
            dreaming = asyncio.create_task(w.mind.dream())
            for _ in range(6):
                await asyncio.sleep(3)
                w.claude.answers("Hello.")
                await w.mind.hear(Said("Hello.", w.who))
            await dreaming

        w.runner.run(both())
        ended = [t.ended for t in w.record.turns]
        if w.claude.dreamt:
            assert ended[0] == "answered", day
        assert (ended[0] == "answered") == could, day


class RightSizes(PretendClaude):
    """Whoever pretends says how much there really was to read."""

    def tokens(self, r: Request) -> int:
        sent = [r.system, r.tools, *(m["content"] for m in r.messages)]
        return len(json.dumps(sent, ensure_ascii=False)) * 10 // 28

    async def warm(self, r: Request) -> Usage:
        await super().warm(r)
        return Usage(stored=self.tokens(r))

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        used = Usage(again=self.tokens(r), written=100)
        async with aclosing(super().stream(r)) as answer:
            async for x in answer:
                yield replace(x, usage=used) if isinstance(x, End) else x


@pytest.mark.parametrize("warm_takes", [0.3, 60.0])
def test_what_a_dream_leaves_is_enough_for_a_long_answer_on_a_full_day(
    make: Make, warm_takes: float
) -> None:
    """In which he looks things up, as often as he may."""
    home = load(STAND_IN)
    left = night.SPARE / (1 - KEPT) + 0.001
    w = make(
        home=replace(home, settings=replace(home.settings, day=left)),
        claude=RightSizes(),
    )
    w.claude.warm_takes = warm_takes
    for i in range(DAY_HOLDS // 1900 + 1):
        at = START - timedelta(hours=1)
        c = w.store.conversation(at, False, "claude")
        turn = w.store.turn(c, at, f"{i} {'x' * 1900}", Speaker("Nell", CERTAIN))
        w.store.looking(turn)
        w.store.looked(at, turn, Seen.NO, 0)
        each = [Settled(turn, "Nell", Sure.TOLD, Matters.NO)]
        assert w.store.noted(at, c, [], each)
    w.claude.answers(uses("recall", question="1?"))
    w.claude.answers(uses("recall", question="2?"))
    w.claude.answers(uses("recall", question="3?"))
    w.claude.answers("It's a kite.")
    w.wake()
    w.type("What did I make?")
    first = w.claude.asked[0].messages[0]["content"][0]["text"]
    assert len(first) > DAY_HOLDS * 0.9
    assert w.said == ["It's a kite."]


# ---- the money ----


def test_near_a_cap_he_doesnt_dream_and_goes_on_with_the_last(make: Make) -> None:
    home = load(STAND_IN)
    poor = replace(home, settings=replace(home.settings, day=night.SPARE))
    w = make(home=poor)
    tell(w.store, "Otis plays chess.")
    dreams(w)
    assert w.claude.dreamt == [] and "how=no_room" in w.logged
    assert w.store.night(TONIGHT).dollars == 0 and not w.store.night(TONIGHT).done


def test_one_night_never_costs_more_than_that(make: Make) -> None:
    """With everything that came to nothing in it, however much there is to do."""
    home = load(STAND_IN)
    rich = replace(home, settings=replace(home.settings, day=99, month=99))
    w = make(home=rich)
    for i in range(130):
        name = f"Kit{chr(97 + i // 26)}{chr(97 + i % 26)}"
        tell(w.store, f"{name} flies over the hill, and has a tail with {i} bows.")
    w.claude.dreams_cost = Usage(read=3000, written=2500)
    for _ in range(12):
        dreams(w, seconds=night.AGAIN.total_seconds() + 1)
    n = w.store.night(TONIGHT)
    assert n.done and n.paged and 0 < n.dollars <= night.NIGHT
    assert w.store.spent("") <= night.NIGHT
    assert w.store.due(TONIGHT, night.TRIES)  # they have their turn another night


def test_what_was_stopped_half_way_counts_at_its_worst(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    w.claude.dreams = fails("sort", RuntimeError("stopped"))
    with pytest.raises(RuntimeError):
        dreams(w)
    assert w.store.night(TONIGHT).dollars > 0.01


def test_a_page_still_gets_written_when_theres_much_to_sort(make: Make) -> None:
    w = make()
    w.claude.dreams_cost = Usage(read=8000, written=3000)
    tell(w.store, *(f"Kite {i} flies." for i in range(500)))
    dreams(w)
    assert w.store.night(TONIGHT).paged
    left = w.store.to_sort(TONIGHT, 999, 1)
    assert left and max(n.number for n in left) <= 460  # the newest came first
    w.claude.answers("Hello.")
    w.type("Hello.")  # and what's left is in mind as before
    first = json.loads(w.claude.asked[0].messages[0]["content"][0]["text"])
    assert len(first["you_remember"]) > 50


# ---- what's in the answers ----


def test_he_sorts_fewer_at_once_if_so_many_would_cost_too_much(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Or they'd never be sorted at all: the next night is no cheaper."""
    monkeypatch.setattr(night, "NIGHT", 0.34)  # 40 could take 14 cents
    w = make()
    facts = [f"Otis has {n} kites." for n in range(dream.AT_ONCE)]
    tell(w.store, *facts)
    dreams(w)
    sent = [
        [m["fact"] for m in x["memories"]] for k, x in w.claude.dreamt if k == "sort"
    ]
    assert len(sent) > 1 and [f for some in sent for f in some] == facts
    assert w.store.to_sort(TONIGHT, 99, 9) == [] and w.store.night(TONIGHT).paged


def test_what_was_told_last_is_all_sorted_before_what_was_told_before_it(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With more than go together, and too little money to sort them all."""
    monkeypatch.setattr(night, "NIGHT", 0.34)  # so he sorts 20 at once
    w = make()
    w.claude.dreams_cost = Usage(read=2000, written=600)
    facts = [f"Otis has {n} kites." for n in range(3 * dream.AT_ONCE)]
    tell(w.store, *facts)
    dreams(w)
    sent = [
        [facts.index(m["fact"]) for m in x["memories"]]
        for k, x in w.claude.dreamt
        if k == "sort"
    ]
    done = [i for some in sent for i in some]
    last = [*range(2 * dream.AT_ONCE, 3 * dream.AT_ONCE)]
    assert len(sent) > 1 and len(sent[0]) < dream.AT_ONCE
    assert done == last[: len(done)]


@pytest.mark.parametrize("who", models.DREAMS.values(), ids=lambda m: m.name)
def test_theres_room_for_the_fullest_page(who: Model) -> None:
    """The longest prompt there is, and as many notes as he's ever sent."""
    prompt = load_prompts().dreams.page
    notes = noted(*["Somebody did this or that. " * 5] * (night.NEW + night.LAST + 30))
    r = dream.to_page(TONIGHT, notes, (), (), "He is nine. " * 100, prompt, who).request
    assert at_most(r) <= night.FOR_PAGE < night.NIGHT / 1.5


# Whose word "Gran" is, in the test of deleting them.
WHOSE = {
    "",
    "Tuppence",
    "Tuppence Smith",
    "Tuppence's gran",
    "Grandma",
    "Jo",
    "Jo and Otis",
    "Pym",
    "Zuri",
    "Auntie Zuri",
    "Zuri Smith",
    "Zuri Jones",
    "Zu",
    "Smith",
}


def noted(*facts: str, by: str = "Nell") -> list[Note]:
    return [
        Note(
            number=i,
            at=START - DAY,
            words=words,
            said_by=by,
            sure=Sure.TOLD,
            others="",
            lasting=True,
            matters=Matters.NO,
            whose="",
            there=(),
            until=None,
            held=False,
            conversation=1,
        )
        for i, words in enumerate(facts, 1)
    ]


def sorting(facts: Sequence[Note], people: Any, memories: Any = ()) -> Sorting:
    asked = dream.to_sort(TONIGHT, facts, [], [], "", "")
    text = json.dumps({"people": people, "memories": [*memories]})
    found = dream.as_sorted(asked, text, [Somebody(7, "Zuri", "")])
    assert found is not None
    return found


def one(name: str, *memories: int, person: int = 0, also: Any = ()) -> dict[str, Any]:
    return {
        "person": person,
        "name": name,
        "also_called": [*also],
        "memories": [*memories],
    }


def test_each_page_is_checked_before_hes_given_it(make: Make) -> None:
    w = make()
    tell(w.store, "Otis has a kite.")

    def makes_up(kind: str, asked: dict[str, Any]) -> Any:
        found = plainly(kind, asked)
        if kind in ("page", "person"):
            found["lines"][0]["line"] = "Otis has a kite, and loves it."
        if kind == "check":
            found["lines"][0]["missing"] = "that he loves it"
        return found

    w.claude.dreams = makes_up
    dreams(w)
    assert page(w.store) == about(w.store, "Otis") == ["Otis has a kite."]


def test_the_check_has_room_to_think() -> None:
    """It's an answer of about 30 tokens a line, and once 1,060 weren't enough for 7."""
    notes = noted("A kite.")
    for many in (1, 7, 20):
        r = dream.to_check(TONIGHT, [Written("A kite.", notes)] * many, "")
        assert r.model.most >= 2000 + 150 * many


def test_a_name_counts_only_if_a_memory_has_it() -> None:
    facts = noted("Otis plays chess.", "My gran likes gin.", "He won.", by="Tuppence")
    found = sorting(
        facts,
        [
            one("Otis", 1, 3),
            one("Priya", 1),
            one("Tuppence's gran", 2),
            one("Zuri", 3, person=7),
            one("Otis", person=0),
            {"nothing": 1},
            7,
        ],
    )
    assert [(p.number, p.name, [*n]) for p, n in found.people] == [
        (0, "Otis", [1, 3]),
        (0, "Tuppence's gran", [2]),
        (7, "", [3]),
    ]


def test_and_so_does_a_nickname() -> None:
    facts = noted("Constance is Connie to everybody.", "Constance paints.")
    also = [
        {"name": "Connie", "only_by": "", "memory": 1},
        {"name": "Connie", "only_by": "", "memory": 2},
        {"name": "Con", "only_by": "", "memory": 1},
        {"name": "Constance", "only_by": "", "memory": 1},
        {"name": "Connie", "only_by": "", "memory": 9},
    ]
    found = sorting(facts, [one("Constance", 1, 2, also=also)])
    [(who, _)] = found.people
    assert who.nicknames == [Nickname("Connie", "", 1)]


@pytest.mark.parametrize(
    ("words", "by", "whose", "kept"),
    [
        ("Tuppence calls Winifred Gran.", "Nell", "Tuppence", True),
        ("Winifred is my Gran.", "Tuppence", "Tuppence", True),
        ("Winifred is Gran to all.", "Nell", "", True),
        ("Winifred is Gran to some.", "Nell", "Tuppence", False),
    ],
)
def test_whose_word_it_is_has_to_be_in_the_memory_too(
    words: str, by: str, whose: str, kept: bool
) -> None:
    """Otherwise there'd be a name in the record that nobody finds when it's deleted."""
    also = [{"name": "Gran", "only_by": whose, "memory": 1}]
    found = sorting(noted(words, by=by), [one("Winifred", 1, also=also)])
    [(who, _)] = found.people
    assert who.nicknames == [Nickname("Gran", whose, 1)] * kept


@pytest.mark.parametrize(
    ("words", "by", "whose", "kept"),
    [
        ("Tuppence calls Winifred Gran.", "Nell", "Tuppence Smith", "Tuppence"),
        ("Tuppence calls Winifred Gran.", "Nell", "Tup", "Tuppence"),
        ("Winifred is my Gran.", "Tuppence", "Tuppence Smith", "Tuppence"),
        ("Tup calls Winifred Gran.", "Nell", "Tuppence", "Tup"),
        ("Tuppence calls Winifred Gran.", "Nell", "Tuppence's mum", None),
        ("Tuppence calls Winifred Gran.", "Nell", "Zuri", None),
        ("Winifred is Gran to some.", "Nell", "Tuppence Smith", None),
        ("Zuri calls Winifred Gran.", "Nell", "Zuri Smith", "Zuri"),
        ("Zuri calls Winifred Gran.", "Nell", "Auntie Zuri Smith", "Zuri"),
        ("Mr Quill calls Winifred Gran.", "Nell", "Mr Pym", None),
    ],
)
def test_in_whatever_form_claude_gives_that_its_kept_as_it_was_said(
    words: str, by: str, whose: str, kept: str | None
) -> None:
    also = [{"name": "Gran", "only_by": whose, "memory": 1}]
    asked = dream.to_sort(TONIGHT, noted(words, by=by), [], [], "", "")
    text = json.dumps({"people": [one("Winifred", 1, also=also)], "memories": []})
    tup = Somebody(7, "Tuppence", "", [Nickname("Tup", "", 3)])
    others = Somebody(8, "Zuri Smith", ""), Somebody(9, "Mr Pym", "")
    found = dream.as_sorted(asked, text, [tup, *others])
    assert found is not None
    [(who, _)] = found.people
    assert [x.only_by for x in who.nicknames] == ([kept] if kept else [])


@pytest.mark.parametrize(
    ("words", "whose", "known", "kept"),
    [
        ("Zuri calls Winifred Gran.", "Zuri Smith", ["Zuri Smith"], "Zuri"),
        ("Zuri calls Winifred Gran.", "Zuri Smith", ["Zuri Smith", "Zuri Jones"], None),
        ("Zuri calls Winifred Gran.", "Zuri Smith", ["Zuri", "Zuri Smith"], None),
        ("Zuri Jones calls Winifred Gran.", "Zuri Smith", ["Zuri Smith"], None),
        ("Zuri-Mae calls Winifred Gran.", "Zuri Smith", ["Zuri Smith"], None),
        ("Tuppence's mum calls Winifred Gran.", "Tuppence's gran", None, None),
        ("Grandma calls Winifred Gran.", "Grandma Jo", None, None),
        ("Jo Pym calls Winifred Gran.", "Grandma Jo", None, None),
        ("Smith calls Winifred Gran.", "Grandma Smith", None, None),
        ("In our street Winifred is Gran.", "our postman", None, None),
        ("Zuri O'Hara calls Winifred Gran.", "Zuri Smith", ["Zuri O'Hara"], None),
        ("Zuri calls Winifred Gran.", "Mrs Zuri O'Hara", ["Zuri O'Hara"], "Zuri"),
    ],
)
def test_a_first_name_does_only_if_its_theirs_and_nobody_elses(
    words: str, whose: str, known: Sequence[str] | None, kept: str | None
) -> None:
    """A nickname that's lost is better than one that's somebody else's."""
    also = [{"name": "Gran", "only_by": whose, "memory": 1}]
    asked = dream.to_sort(TONIGHT, noted(words), [], [], "", "")
    text = json.dumps({"people": [one("Winifred", 1, also=also)], "memories": []})
    people = [Somebody(i, x, "") for i, x in enumerate(known or [whose], 5)]
    found = dream.as_sorted(asked, text, people)
    assert found is not None
    [(who, _)] = found.people
    assert [x.only_by for x in who.nicknames] == ([kept] if kept else [])


def test_nor_does_one_do_if_two_are_called_what_claude_says() -> None:
    also = [{"name": "Love", "only_by": "Gran", "memory": 1}]
    facts = noted("Winifred calls Otis Love.")
    asked = dream.to_sort(TONIGHT, facts, [], [], "", "")
    text = json.dumps({"people": [one("Otis", 1, also=also)], "memories": []})
    gran = [Nickname("Gran", "", 3)]
    people = [Somebody(5, "Winifred", "", gran), Somebody(6, "Jo", "", gran)]

    def kept(known: Sequence[Somebody]) -> list[Nickname]:
        found = dream.as_sorted(asked, text, known)
        assert found is not None
        return [x for who, _ in found.people for x in who.nicknames]

    assert kept(people[:1]) == [Nickname("Love", "Winifred", 1)]
    assert kept(people) == []


@pytest.mark.parametrize(
    ("deleted", "gone"),
    [
        ("Zuri Smith", {"Zuri", "Auntie Zuri", "Zuri Smith", "Zu", "Smith"}),
        ("Zuri Jones", {"Zuri", "Auntie Zuri", "Zuri Jones"}),
        ("Zu", {"Zuri", "Auntie Zuri", "Zuri Smith", "Zu", "Smith"}),
        ("Tuppence", {"Tuppence", "Tuppence Smith", "Tuppence's gran"}),
        ("Tuppence's gran", {"Tuppence's gran"}),
        ("Grandma Jo", {"Jo", "Grandma", "Jo and Otis"}),
        ("Jo", {"Jo", "Grandma", "Jo and Otis"}),
        ("Mr Pym", {"Pym"}),
        ("Zuri", {x for x in WHOSE if "Zu" in x or x == "Smith"}),
    ],
)
def test_and_by_every_name_that_theyre_known_by(
    store: Store, deleted: str, gone: set[str]
) -> None:
    """The short one could be either Zuri's, so it goes with both. But what's plainly
    somebody else's stays."""
    known = ["Zuri Smith", "Zuri Jones", "Grandma Jo", "Tuppence's gran", "Mr Pym"]
    notes = tell(store, "Winifred is Gran to some.", *(f"{x} sang." for x in known))
    nick = [Nickname("Gran", x, notes[0]) for x in WHOSE]
    zu = [Nickname("Zu", "", notes[1])]
    people = [(Somebody(0, "Winifred", "", nick), notes[:1])] + [
        (Somebody(0, x, "", zu if x == "Zuri Smith" else []), [n])
        for x, n in zip(known, notes[1:], strict=True)
    ]
    each = {n: Sorted() for n in notes}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, people))
    store.delete_person(deleted)
    [winifred] = [p for p in store.people(TONIGHT) if p.name == "Winifred"]
    assert {x.only_by for x in winifred.nicknames} == WHOSE - gone


def test_deleting_somebody_takes_the_nicknames_that_only_they_use(
    store: Store,
) -> None:
    """From a record in which nobody had looked at whose they were."""
    [n] = tell(store, "Winifred is Gran to some.", by="Nell")
    nick = [Nickname("Gran", "Tuppence", n), Nickname("Gran", "", n)]
    people = [(Somebody(0, "Winifred", "", nick), [n])]
    store.sort(TONIGHT, store.notes(), Sorting({n: Sorted()}, people))
    assert store.delete_person("Tuppence") == 0
    [winifred] = store.people(TONIGHT)
    assert winifred.nicknames == [Nickname("Gran", "", n)]


def test_whoever_is_named_is_known_however_long_ago_it_was(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Or they'd be two people from then on."""
    monkeypatch.setattr(night, "KNOWN", 1)
    w = make()
    early = START - DAY
    nick = [("Gran", "")]
    know(w.store, ("Winifred", "Winifred is Gran to all.", nick), ("Otis", "Otis.", []))
    know(w.store, ("Nell", "Nell has a rat.", []), ("Bertram", "Bertram hums.", []))
    tell(w.store, "Otis has a kite.", "Gran likes gin.", by="Priya", at=early)
    dreams(w)
    sent = next(asked for kind, asked in w.claude.dreamt if kind == "sort")
    assert {p["name"] for p in sent["people"]} == {"Bertram", "Otis", "Winifred"}
    assert names(w.store).count("Otis") == 1


NONE: Mapping[str, Any] = {
    "day": "",
    "month": "",
    "every_year": False,
    "instead_of": [],
}


def test_a_memory_takes_the_place_only_of_an_older_one_that_was_sent() -> None:
    old, new = noted("Otis likes red.", "Otis likes blue.")
    old = replace(old, at=START - 9 * DAY)
    asked = dream.to_sort(TONIGHT, [new], [old], [], "", "")

    def line(number: int, *instead: Any) -> dict[str, Any]:
        day = {"day": "2026-05-09", "month": "", "every_year": True}
        return {"number": number, **day, "instead_of": [*instead]}

    memories = [line(2, 1, 2, 3, "x"), line(1, 2), line(3)]
    text = json.dumps({"people": [], "memories": memories})
    found = dream.as_sorted(asked, text, ())
    assert found is not None
    assert found.notes == {2: Sorted(date(2026, 5, 9), True, (1,))}


def test_nor_of_a_newer_one_among_those_that_are_new() -> None:
    old, new = noted("Otis likes red.", "Otis likes blue.")
    old = replace(old, at=START - 9 * DAY)
    wrong = {**NONE, "number": 1, "instead_of": [2]}
    right = {**wrong, "number": 2, "instead_of": [1]}
    found = sorting([old, new], [], [wrong, right])
    assert [found.notes[n].instead for n in (1, 2)] == [(), (1,)]


@pytest.mark.parametrize("child", [True, False])
def test_what_an_adult_put_right_gives_way_only_to_an_adult(child: bool) -> None:
    right, later = noted("Otis plays the cornet.", "Otis plays the trumpet.")
    right = replace(right, at=START - DAY, by_adult=True)
    asked = dream.to_sort(
        TONIGHT, [replace(later, by_adult=not child)], [right], [], "", ""
    )
    line = {**NONE, "number": 2, "instead_of": [1]}
    text = json.dumps({"people": [], "memories": [line]})
    found = dream.as_sorted(asked, text, ())
    assert found is not None
    assert found.notes[2].instead == (() if child else (1,))


def test_a_day_has_to_be_one() -> None:
    [n] = noted("A fête on Saturday.")
    line = {**NONE, "number": 1, "day": "Saturday", "every_year": True}
    assert sorting([n], [], [line]).notes == {1: Sorted()}


@pytest.mark.parametrize(
    ("day", "month", "its"),
    [
        ("", "2026-09", Sorted(month=date(2026, 9, 1))),
        ("", "2026-05", Sorted(month=date(2026, 5, 1))),  # later this month
        ("2026-09-04", "2026-09", Sorted(date(2026, 9, 4))),
        ("", "2025-08", Sorted()),  # it's over
        ("", "September", Sorted()),
        ("", "2026-09-04", Sorted()),
    ],
)
def test_a_month_is_only_for_what_has_no_day_and_is_still_to_come(
    day: str, month: str, its: Sorted
) -> None:
    [n] = noted("Otis starts at his new school in September.")
    line = {**NONE, "number": 1, "day": day, "month": month}
    assert sorting([n], [], [line]).notes == {1: its}


def drafted(notes: Sequence[Note], *lines: tuple[str, list[Any]]) -> dream.Draft:
    asked = dream.to_page(TONIGHT, notes, (), (), "", "")
    each = [{"line": words, "from": its} for words, its in lines]
    found = dream.drafted(asked, json.dumps({"lines": each}))
    assert found is not None
    return found


def test_a_line_without_a_memory_isnt_one() -> None:
    notes = noted("A kite.", "A clock.")
    found = drafted(
        notes,
        ("A kite.", [1]),
        ("From nowhere.", []),
        ("From another.", [3]),
        ("", [1]),
        ("x" * (dream.LONGEST + 1), [1]),
        ("Both.", [2, 1, 1, True, "2"]),
    )
    assert [(x.words, [n.number for n in x.notes]) for x in found.lines] == [
        ("A kite.", [1]),
        ("Both.", [2, 1]),
    ]


def words(d: dream.Draft) -> list[str]:
    return [x.words for x in d.lines]


def checked(d: dream.Draft, **said: Any) -> dream.Checked:
    lines = [
        {"number": i, "missing": "", "verdict": False} | said.get(f"_{i}", {})
        for i in range(1, len(d.all) + 1)
    ]
    found = dream.as_checked(d.all, json.dumps({"lines": lines}))
    assert found is not None
    return found


def test_a_line_that_says_more_is_said_in_the_memorys_own_words() -> None:
    d = drafted(noted("Otis lost."), ("Otis lost, and cried.", [1]))
    c = checked(d, _1={"missing": "that he cried"})
    [line] = dream.mended(d, c, (), 99).lines
    assert line == Written("Otis lost.", d.lines[0].notes)


def test_one_that_says_what_somebody_is_like_is_left_out() -> None:
    notes = noted("Otis asked to go first.", "A kite.")
    d = drafted(notes, ("Otis is bossy.", [1]), ("A kite.", [2]))
    for no in (True, None, "false"):
        c = checked(d, _1={"verdict": no})
        assert words(dream.mended(d, c, (), 99)) == ["A kite."]


def test_a_check_that_leaves_one_out_is_no_check() -> None:
    d = drafted(noted("A kite.", "A clock."), ("A kite.", [1]), ("A clock.", [2]))
    some = [{"number": 1, "missing": "", "verdict": False}]
    assert dream.as_checked(d.all, json.dumps({"lines": some})) is None


@pytest.mark.parametrize(
    "line, stands",
    [
        ("Otis won on Sunday 3 May 2026.", True),  # the day that he was told
        ("Otis won 3 games.", True),
        ("Otis won 4 games.", False),
        ("Otis won on 4 May.", False),
        ("Otis beat Priya.", False),
        ("Nell says that Otis won.", True),  # it's she who said it
    ],
)
def test_the_program_sees_a_wrong_name_or_figure_by_itself(
    line: str, stands: bool
) -> None:
    d = drafted(noted("Otis won 3 games."), (line, [1]))
    names = {"Otis", "Priya", "Nell"}
    [found] = dream.mended(d, checked(d), names, 99).lines
    assert (found.words == line) == stands


def test_a_page_is_no_longer_than_that() -> None:
    lines = "one two three", "four five six", "seven"
    d = drafted(noted("A kite."), *((x, [1]) for x in lines))
    assert words(dream.mended(d, checked(d), (), 5)) == ["one two three"]


def test_who_they_are_is_checked_like_any_line() -> None:
    notes = noted("Otis is Nell's brother.")
    asked = dream.to_person(TONIGHT, Somebody(1, "Otis", ""), notes, (), "", "")
    text = {"who": "Nell's brother", "who_from": [1], "lines": []}
    d = dream.drafted(asked, json.dumps(text))
    assert d is not None and d.who is not None
    assert dream.mended(d, checked(d), (), 9).who == d.who
    for bad in ({"missing": "that"}, {"verdict": True}):
        assert dream.mended(d, checked(d, _1=bad), (), 9).who is None


def test_what_theres_no_room_for_is_passed_over_unless_its_day_is_near(
    store: Store,
) -> None:
    fete, kite, rat = tell(store, "A fête on 9 May.", "A kite.", "A rat.")
    each = {n: Sorted() for n in (kite, rat)} | {fete: Sorted(date(2026, 5, 9))}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))
    m = store.matter(TONIGHT, 1, 9, 9)
    assert [n.number for n in m.notes] == [fete, rat] and m.passed == {kite}


def test_the_day_that_somethings_about_brings_it_back(store: Store) -> None:
    ago = START - 200 * DAY
    soon, year, past, far = tell(
        store,
        *("A fête on 9 May.", "Nell's birthday.", "A fair.", "A trip."),
        at=ago,
        lasting=False,
    )
    each = {
        soon: Sorted(date(2026, 5, 9)),
        year: Sorted(date(2020, 5, 10), True),
        past: Sorted(date(2026, 4, 20)),
        far: Sorted(date(2026, 8, 1)),
    }
    store.sort(TONIGHT, store.notes(), Sorting(each, []))
    store.write_page(TONIGHT, store.notes(), [])
    assert {n.number for n in store.matter(TONIGHT, 9, 9, 9).notes} == {soon, year}
    winter = date(2026, 12, 30)
    in_january = Sorting({year: Sorted(date(2020, 1, 2), True)}, [])
    store.sort(TONIGHT, store.notes(), in_january)
    assert {n.number for n in store.matter(winter, 9, 9, 9).notes} == {year}


@pytest.mark.parametrize(
    ("tonight", "back"),
    [
        (date(2026, 8, 17), False),
        (date(2026, 8, 18), True),
        (date(2026, 9, 30), True),
        (date(2026, 10, 1), False),
    ],
)
def test_a_month_brings_it_back_from_two_weeks_before(
    store: Store, tonight: date, back: bool
) -> None:
    [school] = tell(store, "Otis starts at his new school in September.")
    each = {school: Sorted(month=date(2026, 9, 1))}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))
    assert store.write_page(TONIGHT, store.notes(), [])
    assert bool(store.matter(tonight, 9, 9, 9).notes) is back
    assert store.notes()[0].month == date(2026, 9, 1)


@pytest.mark.parametrize(
    ("words", "last"),
    [
        ("Otis moves in September.", date(2026, 9, 30)),
        ("Otis moves in Sept.", date(2026, 9, 30)),
        ("Otis moves next month.", date(2026, 9, 30)),
        ("Otis moves next month, and sings in October.", date(2026, 9, 30)),
        ("Otis moves in the autumn.", date(2026, 11, 30)),
        ("Marigold may move, but she isn't sure when.", date(2026, 11, 30)),
        ("Otis moves this month, and sings in the autumn.", date(2026, 11, 30)),
        ("Otis moves in September or October.", date(2026, 11, 30)),
        ("Otis moves in Sept. or so.", date(2026, 11, 30)),
        ("Otis moves next month or the one after.", date(2026, 11, 30)),
        ("Otis moves in the summer or in September.", date(2026, 11, 30)),
        ("Otis is away between September and November.", date(2026, 11, 30)),
        ("Otis is away from September 2026 to the end of October.", date(2026, 11, 30)),
        ("Otis is away September-October.", date(2026, 11, 30)),
        ("Otis is away from next month until Christmas.", date(2026, 11, 30)),
    ],
)
def test_a_rough_time_isnt_over_with_the_month_that_it_begins_in(
    store: Store, words: str, last: date
) -> None:
    [n] = tell(store, words, at=datetime(2026, 8, 20, 12, tzinfo=UTC))
    each = {n: Sorted(month=date(2026, 9, 1))}
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))
    assert store.write_page(TONIGHT, store.notes(), [])
    assert store.notes()[0].last_day == last
    assert store.matter(last, 9, 9, 9).notes
    assert not store.matter(last + DAY, 9, 9, 9).notes


def test_next_month_is_the_one_after_it_was_said() -> None:
    [n] = noted("Otis moves next month, and starts school in the autumn.")
    later = replace(n, at=datetime(2026, 12, 9, 12, tzinfo=UTC))
    assert not replace(n, month=date(2026, 9, 1)).says_month
    assert replace(later, month=date(2027, 1, 1)).says_month
    assert not replace(later, month=date(2026, 12, 1)).says_month
    this = replace(later, words="Otis moves this month.")
    assert replace(this, month=date(2026, 12, 1)).says_month
    assert not replace(this, month=date(2027, 1, 1)).says_month


def test_a_day_thats_near_comes_before_any_rough_time(store: Store) -> None:
    """Or a few old ones would take the room of what's tomorrow."""
    old, new, fair = tell(store, "In spring.", "In summer.", "A fair.", lasting=False)
    month = TONIGHT.replace(day=1)
    each = {
        old: Sorted(month=(month - DAY).replace(day=1)),
        new: Sorted(month=month),
        fair: Sorted(TONIGHT + DAY),
    }
    assert store.sort(TONIGHT, store.notes(), Sorting(each, []))
    assert store.write_page(TONIGHT, store.notes(), [])

    def given(near: int) -> set[int]:
        return {n.number for n in store.matter(TONIGHT, 0, 0, near).notes}

    assert [given(n) for n in (1, 2, 3)] == [{fair}, {fair, new}, {fair, new, old}]


def test_and_that_may_be_in_the_next_year() -> None:
    [n] = noted("Otis moves after Christmas.")
    assert replace(n, month=date(2026, 12, 1)).last_day == date(2027, 2, 28)
    assert replace(n, month=date(2026, 11, 1)).last_day == date(2027, 1, 31)


@pytest.mark.parametrize(
    ("words", "sent"),
    [
        ("Otis moves next month.", "September 2026"),
        ("Otis moves in September.", "September 2026"),
        ("Otis moves in September or October.", None),
        ("Otis moves in September 2026.", None),  # it says so itself
        ("Otis moves in autumn.", None),
    ],
)
def test_whoever_checks_a_line_is_told_the_month_only_if_somebody_gave_one(
    words: str, sent: str | None
) -> None:
    """Or a line could say September, when all that anybody said was the autumn."""
    [n] = noted(words)
    n = replace(n, at=datetime(2026, 8, 20, 12, tzinfo=UTC), month=date(2026, 9, 1))
    line = Written("Otis moves.", [n])
    asked = json.loads(dream.to_check(TONIGHT, [line], "").messages[0]["content"])
    [memory] = asked["lines"][0]["memories"]
    assert memory.get("about_month") == sent


def test_a_line_may_name_the_year_of_a_month_but_no_day_of_it() -> None:
    [n] = noted("Otis moves up in January.")
    d = drafted(
        [replace(n, month=date(2027, 1, 1))],
        ("Otis moves up in January 2027.", [1]),
        ("Otis moves up on 1 January 2027.", [1]),
    )
    found = words(dream.mended(d, checked(d), ("Otis",), 99))
    assert found == ["Otis moves up in January 2027.", n.words]


def test_a_record_from_before_there_were_months_is_kept(tmp_path: Path) -> None:
    store = Store(tmp_path)
    tell(store, "Otis has a kite.")
    before = store.notes()
    store._db.executescript(  # pyright: ignore[reportPrivateUsage]
        "ALTER TABLE notes DROP COLUMN month; ALTER TABLE notes DROP COLUMN back;"
        "DROP TABLE wishes; DROP TABLE mentioned; DROP TABLE repairs;"
        "ALTER TABLE turns DROP COLUMN for_him; ALTER TABLE turns DROP COLUMN helped;"
        "ALTER TABLE turns DROP COLUMN both; ALTER TABLE notes DROP COLUMN seemed;"
        "ALTER TABLE turns DROP COLUMN voice;"
        "ALTER TABLE notes DROP COLUMN his; DROP TABLE firsts;"
        "DROP TABLE without; DROP TABLE elsewhere;"
        "DROP TABLE visitors; DROP TABLE offered;"
        "DELETE FROM people WHERE himself; ALTER TABLE people DROP COLUMN himself;"
        "PRAGMA user_version = 12;"
    )
    store.close()
    store = Store(tmp_path)
    assert store.notes() == before and store.matter(TONIGHT, 9, 9, 9).notes == []
    store.close()


# ---- what he's given ----


def begins(w: World) -> dict[str, Any]:
    return json.loads(w.claude.asked[-1].messages[0]["content"][0]["text"])


def test_a_conversation_begins_with_the_page_and_whom_he_knows(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    dreams(w)
    tell(w.store, "Nell has a rat.")
    w.claude.answers("Hello.")
    w.type("Hello.")
    first = begins(w)
    assert first["your_page"] == {
        "written_for": "Monday 4 May 2026",
        "lines": ["Otis plays chess."],
    }
    assert first["people"] == [{"person": 2, "name": "Otis"}]
    assert [n["fact"] for n in first["you_remember"]] == ["Nell has a rat."]


@pytest.mark.parametrize("away", [False, True])
def test_what_he_has_to_look_for_when_hes_judged_isnt_given_at_the_start(
    tmp_path: Path, away: bool
) -> None:
    """Neither what's on a page nor a lasting one that isn't on any yet."""
    before, after = tmp_path / "before", tmp_path / "after"
    with closing(World(before)) as w:
        w.claude.dreams = plainly
        tell(w.store, "Otis plays chess.")
        dreams(w)
        tell(w.store, "Nell has a rat.")
    record = (before / RECORD).read_bytes()
    after.mkdir()
    (after / RECORD).write_bytes(put_away(record) if away else record)
    with closing(World(after)) as w:
        w.claude.answers("Hello.")
        w.type("Hello.")
        first = json.dumps(w.claude.asked[0].messages[0])
    given = [x in first for x in ("your_page", "you_remember", "Otis", "Nell has")]
    assert given == [not away] * 4


def pages(w: World, words: str) -> list[Any]:
    w.claude.answers("Hm.")
    w.type(words)
    return w.sent().get("about_people", [])


def asks(**what: Any) -> End:
    call = {"type": "tool_use", "id": "a", "name": "about_somebody", "input": what}
    return End(Why.TOOLS, USED, (call,))


def test_somebodys_page_comes_once_when_theyre_spoken_of(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.")
    dreams(w)
    assert pages(w, "Hello.") == []
    assert pages(w, "Where's Otis?") == [
        {"person": 2, "name": "Otis", "lines": ["Otis plays chess."]}
    ]
    assert pages(w, "Otis, I said.") == []
    w.wait(CARRY_ON.total_seconds() + 1)
    assert len(pages(w, "And Otis?")) == 1  # it's another conversation


def test_or_when_they_join_in(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays chess.", "Zuri has a drum.")
    dreams(w)
    w.who = Speaker("Otis", 0.5)
    assert [p["name"] for p in pages(w, "Hello.")] == ["Otis"]
    w.there = (Speaker("Zuri", 0.5),)
    assert [p["name"] for p in pages(w, "Hello.")] == ["Zuri"]


def know(s: Store, *people: Any) -> None:
    """Those, each with a fact, and nicknames with whom they're used by."""
    for name, words, nicknames in people:
        [n] = tell(s, words, by="Tuppence")
        nick = [Nickname(x, by, n) for x, by in nicknames]
        sent = [x for x in s.notes() if x.number == n]
        sorting = Sorting({n: Sorted()}, [(Somebody(0, name, "", nick), [n])])
        assert s.sort(TONIGHT, sent, sorting)
        assert s.write_page(TONIGHT, sent, [])
        [p] = [p for p in s.people(TONIGHT) if p.number not in _done]
        _done.add(p.number)
        s.trying_about(p.number)
        assert s.write_about(TONIGHT, p.number, sent, [Written(words, sent)], None)


_done: set[int] = set()


@pytest.fixture(autouse=True)
def nobody_known() -> None:
    _done.clear()


def test_a_nickname_brings_it_and_a_word_like_gran_only_for_whose_it_is(
    make: Make,
) -> None:
    w = make()
    know(
        w.store,
        ("Constance", "Constance, or Connie, paints.", [("Connie", "")]),
        ("Winifred", "Winifred is Gran.", [("Gran", "Tuppence")]),
        ("Tuppence's cousin", "Tuppence's cousin has a dog.", []),
    )
    assert [p["name"] for p in pages(w, "Is Connie in?")] == ["Constance"]
    assert pages(w, "Is Gran in?") == []
    w.wait(CARRY_ON.total_seconds() + 1)
    w.who = Speaker("Tuppence", CERTAIN)
    assert [p["name"] for p in pages(w, "Is Gran in?")] == ["Winifred"]
    assert [p["name"] for p in pages(w, "And my cousin?")] == ["Tuppence's cousin"]
    w.wait(CARRY_ON.total_seconds() + 1)
    w.who = Speaker("Nell", CERTAIN)
    assert pages(w, "Is Gran in? Or my cousin?") == []


def test_of_a_name_that_two_people_have_he_gets_neither_page(make: Make) -> None:
    w = make()
    know(
        w.store,
        ("Percy", "Percy keeps goal.", []),
        ("Percy", "Percy brings the post.", []),
    )
    [which] = pages(w, "Where's Percy?")
    assert which == {
        "which_one": [{"person": 3, "name": "Percy"}, {"person": 2, "name": "Percy"}]
    }
    assert pages(w, "Percy!") == []  # he knows that by now
    w.claude.answers(asks(person=2, name=""))
    w.claude.answers("Hm.")
    w.type("The goalkeeper.")
    back = json.loads(w.claude.asked[-1].messages[-1]["content"][0]["content"])
    assert back["lines"] == ["Percy keeps goal."]


@pytest.mark.parametrize(
    "asked, says",
    [
        ({"person": 2, "name": ""}, "keeps goal"),
        ({"person": 0, "name": "Otis"}, "keeps goal"),
        ({"person": 9, "name": "otis"}, "keeps goal"),
        ({"person": 9, "name": ""}, "nobody like that"),
        ({"person": 0, "name": "Zuri"}, "nobody like that"),
        ({"person": "1", "name": ""}, "right form"),
        ({"person": 1}, "right form"),
    ],
)
def test_he_can_ask_for_a_page(make: Make, asked: Any, says: str) -> None:
    w = make()
    know(w.store, ("Otis", "Otis keeps goal.", []))
    w.claude.answers(asks(**asked))
    w.claude.answers("Hm.")
    w.type("My cousin?")
    assert says in str(w.claude.asked[-1].messages[-1]["content"])
    assert len(pages(w, "Otis?")) == ("keeps goal" not in says)


def test_a_page_that_he_never_had_comes_again(make: Make) -> None:
    """Claude declined that turn, so it isn't in the conversation."""
    w = make()
    know(w.store, ("Otis", "Otis keeps goal.", []))
    w.claude.answers(replace(done(), why=Why.DECLINED))
    w.type("Otis?")
    assert len(pages(w, "Otis!")) == 1


def test_and_one_that_was_taken_back_with_the_rest(make: Make) -> None:
    w = make()
    s = w.store
    know(s, ("Otis", "Otis keeps goal.", []))
    flag(s, flagged(s, "Nell was hit."))
    w.who = Speaker("Nell", CERTAIN)
    w.claude.answers(uses("recall", question="Who was hit?"))
    w.claude.answers("You were.")
    w.type("Who was hit? Was it Otis?")
    assert "Nell was hit" in str(w.claude.asked[-1].messages)
    w.there = (Speaker("Tuppence", CERTAIN),)
    assert [p["name"] for p in pages(w, "And Otis?")] == ["Otis"]
    assert "Nell was hit" not in str(w.claude.asked[-1].messages)


# ---- an adult puts something right ----


def test_what_an_adult_writes_counts_at_once_and_on_the_next_page(make: Make) -> None:
    w = make()
    tell(w.store, "Otis plays the trumpet.")
    dreams(w)
    [otis] = w.store.people(TONIGHT)
    [line] = w.store.page_about(TONIGHT, otis.number)
    words = "Otis plays the cornet."
    w.store.put_right(START, otis.number, words, [line.number])
    assert about(w.store, "Otis") == []
    [his] = pages(w, "Otis?")
    assert his["an_adult_put_right"] == [words]
    w.runner.run(w.mind.over())
    w.wait(DAY.total_seconds())
    w.claude.dreamt.clear()
    dreams(w)
    [asked] = [a for kind, a in w.claude.dreamt if kind == "person"]
    his = [(m["fact"], m.get("by_an_adult")) for m in asked["memories"]]
    assert his == [("Otis plays the trumpet.", None), (words, True)]
    assert words in about(w.store, "Otis")


def test_the_adults_can_read_the_pages(make: Make) -> None:
    w = make()
    assert "never written" in put_right.pages(w.store, START, None)[0]
    [n] = tell(w.store, "Otis plays the \x1b[31mtrumpet.")
    flag(w.store, flagged(w.store, "Zuri was hit."))
    dreams(w)
    shown = "\n".join(put_right.pages(w.store, START, None))
    assert "Monday 4 May 2026" in shown and f"(from {n})" in shown
    assert "Otis" in shown and "\x1b" not in shown and "Zuri" not in shown
    assert "trumpet" in "\n".join(put_right.pages(w.store, START, "otis"))
    assert "nobody" in put_right.pages(w.store, START, "Zuri")[0]


def test_and_put_a_line_right(make: Make) -> None:
    w = make()
    know(w.store, ("Otis", "Otis plays the trumpet.", []))
    know(w.store, ("Percy", "Percy keeps goal.", []), ("Percy", "Percy posts.", []))
    line = w.store.page_about(TONIGHT, 2)[0].number
    s, words = w.store, "Otis plays the cornet."
    for bad in (
        lambda: put_right.put_right(s, START, " ", "Otis", []),
        lambda: put_right.put_right(s, START, "x" * 301, "Otis", []),
        lambda: put_right.put_right(s, START, words, "Zuri", []),
        lambda: put_right.put_right(s, START, words, "Percy", []),
        lambda: put_right.put_right(s, START, words, "Percy", [line]),
        lambda: put_right.put_right(s, START, words, None, [line]),
    ):
        with pytest.raises(SystemExit):
            bad()
    assert about(s, "Otis") == ["Otis plays the trumpet."] and len(s.notes()) == 3
    put_right.put_right(s, START, words, "Otis", [line])
    assert about(s, "Otis") == []
    assert words in "\n".join(put_right.pages(s, START, "Otis"))
    put_right.put_right(s, START, "Percy keeps goal at school.", "3", [])
    assert [n.words for n in s.put_right_since(TONIGHT, 3)]
