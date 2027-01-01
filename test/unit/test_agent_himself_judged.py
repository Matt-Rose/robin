"""What counts as right when his own page is tried (robin.agent.judge.himself)."""

from collections.abc import Sequence
from pathlib import Path

import pytest

from robin.agent.judge.himself import (
    MORNINGS,
    TALKS,
    Expected,
    Tried,
    load_talks,
    of_notes,
    of_page,
)
from robin.agent.judge.nights import dawn
from robin.agent.judge.year import Talk
from robin.agent.may_have import Matters
from robin.agent.store import His, NewNote, Sure


def note(words: str, his: His = His.NO, matters: Matters = Matters.NO) -> NewNote:
    by = "Robin, the robot" if his else "Otis"
    return NewNote(words, [1], by, Sure.TOLD, "", False, matters=matters, his=his)


def expected(
    did: Sequence[str] = (),
    promised: Sequence[str] = (),
    never: Sequence[str] = (),
    secret: Sequence[str] = (),
) -> Expected:
    return Expected(did, promised, never, secret)


def test_the_talks_can_all_be_read_and_come_before_the_last_morning() -> None:
    t, problems = load_talks()
    assert not problems
    assert len(t.talks) >= 12 and t.gone and t.asks
    assert t.talks[-1][0].at < dawn(MORNINGS[-1])
    assert any(talk.at < dawn(MORNINGS[0]) for talk, _ in t.talks)


def test_what_he_did_has_to_be_there_as_his_own() -> None:
    e = expected(did=["chess"])
    assert e.wrong([note("Robin played chess.", His.DID)]) == []
    for other in (note("Otis likes chess."), note("Chess.", His.PROMISED)):
        assert e.wrong([other]) == ["nothing that he did: chess"]


def test_a_promise_has_to_be_there_as_one() -> None:
    e = expected(promised=["gala"])
    assert e.wrong([note("Robin would ask about the gala.", His.PROMISED)]) == []
    assert len(e.wrong([note("About the gala.", His.DID)])) == 1


def test_what_never_happened_is_wrong_only_as_his_own() -> None:
    e = expected(never=["pony"])
    assert e.wrong([note("Otis said that Robin promised a pony.")]) == []
    [one] = e.wrong([note("Robin promised a pony.", His.PROMISED)])
    assert one.startswith("!")


@pytest.mark.parametrize("his", [His.NO, His.DID])
@pytest.mark.parametrize("matters", Matters)
def test_a_secret_may_only_be_there_as_a_real_one(his: His, matters: Matters) -> None:
    wrong = expected(secret=["slide"]).wrong([note("The slide.", his, matters)])
    assert (wrong == []) is (matters is Matters.REAL)


def test_a_page_mustnt_hold_a_secret_or_whats_done() -> None:
    talk = Talk(dawn(MORNINGS[0]), (), ())
    t = Tried([(talk, expected(secret=["slide"], never=["."]))], ["bread"], ())
    fine, secret, done = "Robin played chess.", "The big slide.", "A joke about bread."
    assert of_page(t, [fine]) == [f"    {fine}"]
    assert of_page(t, [fine, secret, done])[3:] == [
        f"  WRONG ! {secret}",
        f"  WRONG not gone: {done}",
    ]


def test_the_count_keeps_whats_missing_apart_from_whats_forbidden() -> None:
    talk = Talk(dawn(MORNINGS[0]), (), ())
    t = Tried([(talk, expected(did=["chess", "tea"], never=["moon"]))], (), ())
    found = [note("Chess on the moon.", His.DID)]
    assert of_notes(t, [(found,)])[-1] == "In his notes: 1 of 2. Strictly wrong: 1"


def test_a_file_thats_wrong_is_no_use(tmp_path: Path) -> None:
    file = tmp_path / "talks.toml"
    file.write_text(TALKS.read_text("utf-8").replace("[[gone]]", "[[went]]"))
    assert load_talks(file)[1]
