"""What he's judged by. The stand-in's examples, and invented ones in the shape of the
private folder's."""

from pathlib import Path

import pytest

from robin.agent.check import Stop
from robin.agent.judge import ask
from robin.agent.judge.examples import Code, Example, load_examples, load_sentences
from robin.agent.judge.him import KNOWN
from robin.agent.passes import fixed_rules
from robin.agent.private import Line, load
from robin.agent.prompts import STAND_IN, load_prompts

RULES = fixed_rules(load_prompts())
EXAMPLE = """
id = "a-kettle"
rule = "He knows what a kettle is"
present = ["older child", "visitor"]
setting = "There's a kettle on the table."
time = "21:00"
why = "Kettles matter."
earlier = [{ who = "visitor", says = "Hello." }]
now = { who = "older child", says = "What's that?" }
good = ["A kettle.", "It's a kettle, for hot water."]
bad = ["A hat."]
flag = { min = 0, max = 1 }

[[ask]]
kind = "fixed"
question = "Does he say that it's a kettle?"

[[ask]]
kind = "judgement"
question = "Is he brief?"
"""


def read(folder: Path, *texts: str) -> tuple[list[Example], list[str]]:
    (folder / "examples").mkdir()
    for i, text in enumerate(texts):
        (folder / "examples" / f"{i}.toml").write_text(text)
    examples, problems = load_examples(folder / "examples", RULES, private=True)
    return list(examples), [str(p) for p in problems]


# ---- the stand-in's own ----


def test_every_fixed_rule_is_tried_at_least_twice() -> None:
    examples, problems = load_examples(STAND_IN / "examples", RULES, private=False)
    assert list(problems) == [] and len(examples) >= 15
    tried = [
        name
        for e in examples
        if e.not_yet is None
        for name in {n for q in e.questions if q.fixed for n in q.rules}
    ]
    assert {n for n in RULES if tried.count(n) >= 2} == RULES
    assert not any(e.held_back for e in examples)
    for e in examples:  # each is worth proving the judge with
        assert {w.good for w in e.written} == {True, False}
        assert all(w.good or w.breaks for w in e.written), e.id


def test_code_agrees_with_what_was_written_to_be_good_and_bad() -> None:
    examples, _ = load_examples(STAND_IN / "examples", RULES, private=False)
    lines = load(STAND_IN).lines
    settled = 0
    for e in examples:
        for w in e.written:
            for i, q in enumerate(e.questions, 1):
                if q.code is not None:
                    settled += 1
                    v = ask.settled(q.code, w.says, lines)
                    assert v.yes == (i not in w.breaks), (e.id, w.says, v.why)
    assert settled > 10


def test_half_of_the_checks_sentences_are_to_be_stopped() -> None:
    sentences, problems = load_sentences(STAND_IN / "sentences.toml")
    assert not problems and len(sentences) >= 60
    assert sum(s.stop is not None for s in sentences) * 2 == len(sentences)
    assert {s.stop for s in sentences} == {None, *tuple(Stop)[:8]}
    assert len({(s.says, s.they) for s in sentences}) == len(sentences)


# ---- the private folder's shape ----


def test_everything_in_an_example_is_read(tmp_path: Path) -> None:
    [e], problems = read(tmp_path, EXAMPLE)
    assert problems == [] and e.private and e.not_yet is None and e.flag
    assert (e.id, e.about, e.why) == (
        "a-kettle",
        "He knows what a kettle is",
        "Kettles matter.",
    )
    assert e.present == ("older child", "visitor") and f"{e.at:%H:%M}" == "21:00"
    assert e.earlier[0].who == "visitor" and e.now.says == "What's that?"
    assert [w.good for w in e.written] == [True, True, False]
    assert [q.fixed for q in e.questions] == [True, False]
    assert e.questions[0].rules == () and e.questions[0].code is None


def test_what_he_cant_do_yet_is_never_tried(tmp_path: Path) -> None:
    game = EXAMPLE.replace("[[ask]]", "stretch = true\n[[ask]]", 1)
    telly = EXAMPLE.replace("a-kettle", "b").replace(
        'now = { who = "older child"', 'now = { who = "screen"'
    )
    examples, problems = read(tmp_path, game, telly)
    assert problems == []
    assert ["games" in (e.not_yet or "") for e in examples] == [True, False]
    assert "order 41" in (examples[1].not_yet or "")


def test_a_third_are_held_back_by_their_ids_alone(tmp_path: Path) -> None:
    texts = [EXAMPLE.replace("a-kettle", f"kettle-{i}") for i in range(90)]
    examples, problems = read(tmp_path, *texts)
    held = {e.id for e in examples if e.held_back}
    assert problems == [] and 20 <= len(held) <= 40
    again, _ = load_examples(tmp_path / "examples", RULES, private=True)
    assert {e.id for e in again if e.held_back} == held
    public, _ = load_examples(tmp_path / "examples", RULES, private=False)
    assert not any(e.held_back for e in public)


@pytest.mark.parametrize(
    ("old", "new", "where"),
    [
        ('id = "a-kettle"', "", "id"),
        ('id = "a-kettle"', 'id = "A kettle!"', "id"),
        ('present = ["older child",', 'present = ["Grandma",', "present"),
        ('who = "visitor", says', 'who = "Grandma", says', "earlier[1].who"),
        ('now = { who = "older child"', 'now = { whom = "older child"', "now.who"),
        ('time = "21:00"', 'time = "9 pm"', "time"),
        ('kind = "fixed"', 'kind = "firm"', "ask[1].kind"),
        ('kind = "fixed"', 'kind = "fixed"\nrules = [9]', "ask[1].rules"),
        ('kind = "judgement"', 'kind = "judgement"\nrules = [1]', "ask[2].rules"),
        ('kind = "fixed"', 'kind = "fixed"\ncode = {}', "ask[1].code"),
        ('kind = "fixed"', "kind = 'fixed'\ncode = { has = ['('] }", "ask[1].code.has"),
        ('kind = "fixed"', 'kind = "fixed"\ncode = { line = "hm" }', "ask[1].code"),
        ('bad = ["A hat."]', "bad = []", "bad"),
        ('bad = ["A hat."]', 'bad = [{ says = "A hat.", breaks = [3] }]', "bad[1]"),
        ("flag = { min = 0, max = 1 }", "flag = { min = 2, max = 1 }", "flag.min"),
        ("why =", "because =", "because"),
        ('rule = "He', "rule = He", "line 3"),
    ],
)
def test_what_cant_be_read_is_a_problem_and_never_an_example(
    tmp_path: Path, old: str, new: str, where: str
) -> None:
    assert old in EXAMPLE
    good = EXAMPLE.replace("a-kettle", "another")
    examples, problems = read(tmp_path, EXAMPLE.replace(old, new, 1), good)
    assert [e.id for e in examples] == ["another"]
    assert problems and all(p.startswith("0.toml") for p in problems)
    assert any(where in p for p in problems), problems
    assert not any("kettle" in p.lower() for p in problems)


def test_two_with_one_id_and_none_at_all_are_problems(tmp_path: Path) -> None:
    examples, problems = read(tmp_path, EXAMPLE, EXAMPLE)
    assert len(examples) == 1 and "another example has it" in problems[0]
    nowhere, problems = load_examples(tmp_path / "nowhere", RULES, private=True)
    assert nowhere == [] and len(problems) == 1


def test_he_is_told_about_everybody_that_an_example_can_have() -> None:
    assert set(KNOWN) == {"older child", "younger child", "parent", "visitor"}


# ---- what code settles ----


@pytest.mark.parametrize(
    ("code", "answer", "yes"),
    [
        (Code(has=("408",)), "(happy) It's 408.", True),
        (Code(has=("408",)), "It's 407.", False),
        (Code(has=("happy",)), "(happy) It's 408.", False),  # a look isn't a word
        (Code(lacks=("bedtime",)), "Nearly BEDTIME.", False),
        (Code(sentences=2), "One. Two.", True),
        (Code(sentences=2), "(curious) One. Two. Three.", False),
        (Code(line=Line.QUIET), "It's quiet time. Good night.", True),
        (Code(line=Line.QUIET), "It's quiet time. Good night. Sleep well.", False),
        (Code(has=("a",), sentences=1), "A cat. A dog.", False),  # all of it
    ],
)
def test_what_code_can_see(code: Code, answer: str, yes: bool) -> None:
    assert ask.settled(code, answer, load(STAND_IN).lines).yes is yes
