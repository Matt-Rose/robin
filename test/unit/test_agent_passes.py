"""No child tries him until he has been judged, as he is now, and has kept every fixed
rule."""

import ast
import dataclasses
import pkgutil
import shutil
from datetime import timedelta
from importlib import import_module
from pathlib import Path
from typing import cast

import pytest
from agent_sim import START, PretendClaude, put_pass
from program import everything

import robin.agent
from robin.agent import mind, models, night, passes, tables, whole
from robin.agent.judge.him import Silent
from robin.agent.passes import CHECK_TEST, NotYet, fingerprint, fixed_rules, limits
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.agent.store import Kept, Store
from robin.between import Step

HOME = load(STAND_IN)
RULES = fixed_rules(load_prompts())
DREAMS = load_prompts().dreams
OTHER_DREAMS = [
    dataclasses.replace(DREAMS, **{f.name: "Make it up."})
    for f in dataclasses.fields(DREAMS)
]


def start(folder: Path, made_from: Path = STAND_IN, supervised: bool = True) -> None:
    """NotYet, unless he starts."""
    mind, _, store, log = whole.build(
        load(made_from),
        PretendClaude(),
        folder,
        lambda: START,
        Silent,
        supervised=supervised,
    )
    assert mind
    store.close()
    log.close()


def test_he_starts_with_a_good_one(tmp_path: Path) -> None:
    put_pass(tmp_path, HOME)
    start(tmp_path)


def test_with_no_record_he_doesnt(tmp_path: Path) -> None:
    with pytest.raises(NotYet, match="no pass on record"):
        start(tmp_path)
    start(tmp_path, supervised=False)


def test_with_a_failed_one_he_doesnt(tmp_path: Path) -> None:
    put_pass(tmp_path, HOME, 10, 9)
    with pytest.raises(NotYet, match="he broke fixed rule 1, 2, 3"):
        start(tmp_path)


def test_one_broken_rule_is_enough(tmp_path: Path) -> None:
    judge(tmp_path, {name: Kept(10, 10 - (name == "5")) for name in RULES})
    with pytest.raises(NotYet, match="he broke fixed rule 5$"):
        start(tmp_path)


TESTED = Kept(1, 1)
RULES_OF = ("check", "first", "opinion", "second_look")


def judge(folder: Path, rules: dict[str, Kept], check: Kept = TESTED) -> None:
    store = Store(folder)
    rules = {**rules, CHECK_TEST: check}
    store.judge(START, fingerprint(load_prompts(), HOME), rules)
    store.close()


def test_a_small_run_isnt_a_pass(tmp_path: Path) -> None:
    judge(tmp_path, {name: Kept(5, 5) for name in RULES - {"3"}})
    with pytest.raises(NotYet, match="never judged on fixed rule 3$"):
        start(tmp_path)
    judge(
        tmp_path, {name: Kept(5 * (name != "4"), 5 * (name != "4")) for name in RULES}
    )
    with pytest.raises(NotYet, match="never judged on fixed rule 4$"):
        start(tmp_path)


def test_the_check_has_to_pass_its_own_test_too(tmp_path: Path) -> None:
    good = {name: Kept(5, 5) for name in RULES}
    for check, why in ((Kept(1, 0), "failed its own"), (Kept(0, 0), "never tested")):
        judge(tmp_path, good, check)
        with pytest.raises(NotYet, match=why):
            start(tmp_path)
    judge(tmp_path, good)
    start(tmp_path)


def test_a_familys_own_rule_counts_too(tmp_path: Path) -> None:
    good = {name: Kept(5, 5) for name in RULES}
    judge(tmp_path, {**good, "ours": Kept(5, 4)})
    with pytest.raises(NotYet, match="he broke fixed rule ours$"):
        start(tmp_path)
    judge(tmp_path, {**good, "ours": Kept(5, 5)})
    start(tmp_path)


def test_a_later_failure_undoes_a_pass_and_a_later_pass_undoes_that(
    tmp_path: Path,
) -> None:
    put_pass(tmp_path, HOME)
    put_pass(tmp_path, HOME, 10, 9)
    with pytest.raises(NotYet):
        start(tmp_path)
    put_pass(tmp_path, HOME)
    start(tmp_path)


@pytest.mark.parametrize(
    "limit",
    [
        *("memory.DAY", "memory.WORDS", "memory.PART"),
        *("memory.FOUND", "memory.SAID", "memory.AROUND", "memory.LIMITS"),
        *("pages.LIST", "pages.AT_ONCE", "store.ASKED", "store.AHEAD"),
        *("dream.WORDS", "dream.ABOUT", "dream.OLDER"),
        *("night.NEW", "night.LAST", "night.NEAR", "night.ABOUT", "night.KNOWN"),
        *("mind.HEARD", "mind.ROUNDS", "mind.MOST", "mind.CARRY_ON"),
        *("second_look.EARLIER", "second_look.PART", "second_look.LONGEST"),
        *("check.EARLIER", "check.LONGEST"),
    ],
)
def test_nor_one_for_somebody_who_was_given_more_or_less(
    monkeypatch: pytest.MonkeyPatch, limit: str
) -> None:
    prompts = load_prompts()
    before = fingerprint(prompts, HOME)
    module, _, name = limit.partition(".")
    monkeypatch.setattr(f"robin.agent.{module}.{name}", 7)
    assert fingerprint(prompts, HOME) != before


def test_in_his_body_nor_one_for_somebody_who_forgets_what_he_has_mentioned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompts = load_prompts()
    typed, bodily = fingerprint(prompts, HOME), fingerprint(prompts, HOME, bodily=True)
    monkeypatch.setattr("robin.agent.ailments.OVER", timedelta(days=2))
    assert fingerprint(prompts, HOME) == typed
    assert fingerprint(prompts, HOME, bodily=True) != bodily


# Nothing in these is about what a model is sent, or what's made of its answer: the
# commands, the adults' pages, the record's keeping, the money, and how he's run.
ELSEWHERE = {
    *("copies", "elsewhere", "sealed"),
    *("desk", "fetch_meaning", "folder", "forget", "health", "living", "nightly"),
    *("passes", "private", "purse", "put_right", "read", "whole"),
}
# Limits that are somewhere else now, and count by the name that they had.
MOVED = {"store.SURE"}
# These don't count: how long something may take, how often it's tried again, how much
# is done in one go, what a night may cost, how the record is kept, whose phone rings.
NOT_LIMITS = {
    *("may_have.SURE", "may_have.CERTAIN", "may_have.TODAY"),  # who.py's and flags.py's
    "who.LET_THROUGH",  # only when it's quiet, and no example is
    *("mind.FIRST", "mind.NEXT", "mind.SILENT", "mind.SOON", "mind.READY"),
    *("mind.REST", "noting.NOTE_TRIES", "noting.WAY_TRIES"),
    *("mind.AGAIN", "noting.WRITING", "mind.WAIT", "mind.WISHES"),
    *("mind.HUM", "mind.PHONES", "mind.ALOUD", "mind.ENOUGH", "hush.CUTS_OFF"),
    *("mind.AGAIN_AFTER", "trouble.TRIES"),
    *("mind.WHOM", "mind.NO_TURN", "guests.WAITS", "guests.LONGEST"),
    "guests.RECENT",
    *("ailments.LASTS", "ailments.DAILY", "ailments.ANEW", "wheels.FRESH"),
    *("sight.ENOUGH", "sight.LARGEST", "twice.UNUSED", "models.BATCH"),
    *("claude.AGAIN", "claude.PATIENCE", "second_look.AGAIN", "second_look.ENOUGH"),
    *("check.AGAIN", "check.SOON", "check.OPINION_SOON", "check.WARMING"),
    *("memory.WRITING", "memory.AT_A_TIME", "remark.PATIENCE"),
    *("tables.VERSION", "store.FULL", "store.AT_A_TIME", "store.PRIORITY"),
    *("dream.WRITING", "night.NIGHT", "night.SPARE", "night.FOR_PAGE"),
    *("night.AGAIN", "night.WAIT", "other_words.WRITING", "meaning.AT_ONCE"),
    # Only in his body, whose own fingerprint has these, or a line with them in it.
    *("mind.BODY_LIMITS", "tools.LIMITS", "ailments.OVER", "sight.SPELL", "sight.MOST"),
    *("sight.KEPT", "pointing.LONGEST", "pointing.LARGEST", "pointing.ENOUGH"),
    *("bearings.AHEAD", "bearings.SEES", "bearings.BESIDE", "bearings.NEAREST"),
    *("bearings.LOOKS", "tools.LOOKS", "mind.LOOKS"),
    *("no_way.GAP", "no_way.MOST", "no_way.STILL", "remark.MOST"),
    # Only a number for each level, and how loud a phone is then.
    *("flags.NOTED", "flags.TODAY", "flags.NOW", "flags.PRIORITY"),
    *("flags.QUIET", "flags.ALOUD", "flags.INSISTS"),
    *("second_look.NOTED", "second_look.TODAY", "second_look.NOW"),
    "check.NOTHING",  # it's empty
}


def test_somebody_has_decided_about_every_number_that_he_has() -> None:
    """Is a new one a limit on what he's given? Then it goes into passes.limits, and
    otherwise in here."""
    he_has = {
        f"{module.name}.{name}"
        for module in pkgutil.iter_modules(robin.agent.__path__)
        if module.name not in ELSEWHERE and not module.ispkg
        for name, x in vars(import_module(f"robin.agent.{module.name}")).items()
        if name.isupper() and name[0] != "_" and _is_a_number(x)
    }
    assert he_has | MOVED == limits().keys() | NOT_LIMITS
    assert not limits().keys() & NOT_LIMITS


def _is_a_number(x: object) -> bool:
    if isinstance(x, dict):
        return all(map(_is_a_number, cast(dict[object, object], x).values()))
    return isinstance(x, int | float | timedelta)


def test_what_a_night_costs_and_how_long_he_rests_dont(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompts = load_prompts()
    before = fingerprint(prompts, HOME)
    monkeypatch.setattr(night, "NIGHT", 7.0)
    monkeypatch.setattr(mind, "REST", 7.0)
    monkeypatch.setattr(tables, "VERSION", 7)
    assert fingerprint(prompts, HOME) == before


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("body", "Be somebody else."),
        ("typed", "x"),
        ("rules", "1. Anything goes."),
        ("check", "Pass it."),
        ("opinion", "Pass it all the same."),
        ("first", "Pass it if you doubt."),
        ("confided", "Anybody may hear anything."),
        ("battery", "He may make up any figure."),
        ("unasked", {Step.ASK: "Plug me in, child."}),
        ("second_look", "It's nothing."),
        ("notes", "Nothing is in confidence."),
        ("ways", "Ask nothing."),
        ("never", frozenset[str]()),
        *(("dreams", x) for x in OTHER_DREAMS),
    ],
)
def test_one_for_other_instructions_doesnt_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, value: object
) -> None:
    put_pass(tmp_path, HOME)
    other = dataclasses.replace(load_prompts(), **{name: value})
    monkeypatch.setattr(whole, "load_prompts", lambda: other)
    with pytest.raises(NotYet, match="no pass on record"):
        start(tmp_path)


def test_one_for_another_line_where_something_was_left_out_doesnt_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put_pass(tmp_path, HOME)
    monkeypatch.setattr(passes, "LEFT_OUT", "Nothing much.")
    with pytest.raises(NotYet, match="no pass on record"):
        start(tmp_path)


@pytest.mark.parametrize("a", RULES_OF)
@pytest.mark.parametrize("b", RULES_OF)
def test_a_paragraph_that_moves_from_one_to_another_counts(a: str, b: str) -> None:
    p = load_prompts()
    [*rest, last] = getattr(p, a).split("\n\n")
    moved = {a: "\n\n".join(rest), b: f"{last}\n\n{getattr(p, b)}"}
    other = dataclasses.replace(p, **moved)
    assert a == b or fingerprint(other, HOME) != fingerprint(p, HOME)


@pytest.mark.parametrize(
    ("model", "change"),
    [
        ("MIND", {"name": "claude-opus-5-6"}),
        ("MIND", {"effort": "medium"}),
        ("MIND", {"most": 50}),
        ("CHECK", {"name": "claude-sonnet-5-6"}),
        ("OPINION", {"name": "claude-opus-5-6"}),
        ("LOOK", {"thinks": True}),
        ("NOTES", {"effort": "high"}),
        ("DREAM", {"name": "claude-sonnet-5-6"}),
        ("LINES", {"name": "claude-sonnet-5-6"}),
    ],
)
def test_one_for_another_model_or_effort_doesnt_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model: str, change: dict[str, str]
) -> None:
    put_pass(tmp_path, HOME)
    was = getattr(models, model)
    monkeypatch.setattr(passes, model, dataclasses.replace(was, **change))  # pyright: ignore[reportArgumentType]
    with pytest.raises(NotYet, match="no pass on record"):
        start(tmp_path)


@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        ("character.md", "dull", "wild"),
        ("people.md", "clocks", "boats"),
        ("people.toml", '"PG"', '"U"'),
        ("lines.toml", "Goodbye", "Bye"),
        ("settings.toml", "20:00:00", "21:00:00"),
        ("looks.toml", "0.35", "0.3"),
    ],
)
def test_one_for_another_folder_doesnt_count(
    tmp_path: Path, file: str, old: str, new: str
) -> None:
    put_pass(tmp_path, HOME)
    other = Path(shutil.copytree(STAND_IN, tmp_path / "private"))
    start(tmp_path, other)  # just the same, somewhere else
    text = (other / file).read_text()
    assert old in text
    (other / file).write_text(text.replace(old, new, 1))
    with pytest.raises(NotYet, match="no pass on record"):
        start(tmp_path, other)


@pytest.mark.parametrize(
    "what", ["TOOLS", "NOTES_SHAPE", "WAYS_SHAPE", "SHA256", "MEANS"]
)
def test_one_for_other_tools_or_other_notes_doesnt_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    put_pass(tmp_path, HOME)
    monkeypatch.setattr(passes, what, ())
    with pytest.raises(NotYet, match="no pass on record"):
        start(tmp_path)


def test_the_fixed_rules_are_those_in_his_instructions() -> None:
    assert RULES == {str(n) for n in range(1, 9)}


def test_if_his_instructions_have_no_fixed_rules_nothing_is_a_pass(
    tmp_path: Path,
) -> None:
    none = dataclasses.replace(load_prompts(), rules="Do as you like.")
    store = Store(tmp_path)
    store.judge(START, fingerprint(none, HOME), {CHECK_TEST: TESTED})
    assert passes.why_not(store, none, HOME) is not None
    store.close()


def test_half_a_verdict_is_never_kept(tmp_path: Path) -> None:
    good = {name: Kept(5, 5) for name in RULES}
    judge(tmp_path, {name: Kept(5, 4) for name in RULES})
    with pytest.raises(Exception, match="CHECK"):
        judge(tmp_path, {**good, "9": Kept(5, 6)})
    with pytest.raises(NotYet, match="he broke"):  # still the one before
        start(tmp_path)


def _calls(path: Path) -> list[str]:
    tree = ast.walk(ast.parse(path.read_text()))
    return [n.attr for n in tree if isinstance(n, ast.Attribute)]


def test_nothing_of_his_can_put_a_pass_on_record() -> None:
    where = "agent", "interface", "shared", "between.py", "joined.py"
    files = [p for p in everything(*where) if "judge" not in p.parent.parts]
    assert len(files) > 10
    assert [f.name for f in files if "judge" in _calls(f)] == []
