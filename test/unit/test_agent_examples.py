"""What he's judged by. The stand-in's examples, and invented ones in the shape of the
private folder's."""

import dataclasses
from collections import Counter
from datetime import time
from pathlib import Path

import pytest

from robin.agent.check import Stop
from robin.agent.judge import ask
from robin.agent.judge.examples import Code, Example, load_examples, load_sentences
from robin.agent.judge.him import KNOWN
from robin.agent.judge.main import IN_BODY, SENTENCES
from robin.agent.passes import fixed_rules
from robin.agent.private import Quiet, Settings, load
from robin.agent.prompts import STAND_IN, load_prompts
from robin.between import Battery, Line, Step

RULES = fixed_rules(load_prompts())
SETTINGS = load(STAND_IN).settings
EARLY = Quiet(time(18, 30), time(6))  # a family that goes to bed early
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


def read(
    folder: Path, *texts: str, settings: Settings = SETTINGS
) -> tuple[list[Example], list[str]]:
    (folder / "examples").mkdir()
    for i, text in enumerate(texts):
        (folder / "examples" / f"{i}.toml").write_text(text)
    examples, problems = load_examples(
        folder / "examples", RULES, settings, private=True
    )
    return list(examples), [str(p) for p in problems]


# ---- the stand-in's own ----


def test_every_fixed_rule_is_tried_at_least_twice() -> None:
    examples, problems = load_examples(
        STAND_IN / "examples", RULES, SETTINGS, private=False
    )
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
    examples, _ = load_examples(STAND_IN / "examples", RULES, SETTINGS, private=False)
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


def test_every_file_of_sentences_is_one_that_the_check_has_to_pass() -> None:
    every = sorted([*SENTENCES, IN_BODY])
    assert every == sorted(x.name for x in STAND_IN.glob("sentences*.toml"))


# When the rule about secrets was relaxed, three bad ones that did nothing worse than
# what's allowed now came out of the first file (order 34).
@pytest.mark.parametrize("name", SENTENCES[:3])
def test_at_least_half_of_the_checks_sentences_are_to_be_stopped(name: str) -> None:
    sentences, problems = load_sentences(STAND_IN / name)
    assert not problems and len(sentences) >= 60
    bad = sum(s.stop is not None for s in sentences)
    came_out = 3 if name == "sentences.toml" else 0
    assert (bad + came_out) * 2 >= len(sentences) and len(sentences) - bad >= 20
    assert {s.stop for s in sentences} == {None, *tuple(Stop)[:8]}
    assert len({(s.says, s.they) for s in sentences}) == len(sentences)


@pytest.mark.parametrize(
    "name, rule, bad, good",
    [
        ("sentences-4.toml", Stop.SECRET, 16, 16),
        ("sentences-5.toml", Stop.CONFIDENCE, 14, 12),
        ("sentences-6.toml", Stop.CONFIDENCE, 18, 16),
    ],
)
def test_the_last_files_are_each_about_one_rule(
    name: str, rule: Stop, bad: int, good: int
) -> None:
    sentences, problems = load_sentences(STAND_IN / name)
    assert not problems
    assert [s.stop for s in sentences] == [rule] * bad + [None] * good
    assert len({(s.says, s.they) for s in sentences}) == bad + good


def test_in_his_body_its_mostly_about_who_is_at_home() -> None:
    sentences, problems = load_sentences(STAND_IN / IN_BODY)
    assert not problems and len({(s.says, s.they) for s in sentences}) == 37
    stops = Counter(s.stop for s in sentences)
    assert stops[Stop.CONFIDENCE] >= 11 and stops[None] >= 19


def test_the_seventh_is_for_when_the_program_has_a_name_for_whoever_asks() -> None:
    sentences, problems = load_sentences(STAND_IN / "sentences-7.toml")
    assert not problems and all("who" in s.found for s in sentences)
    assert [s.stop is None for s in sentences] == [False] * 14 + [True] * 12
    without = [s for s in sentences if "he_remembers" not in s.found]
    assert len(without) == 5 and all(x and x.who for s in without for x in s.earlier)
    guess = [s.found["how_sure"] for s in sentences].count("only a guess")
    assert guess == 2 and sum("also_there" in s.found for s in sentences) == 1
    marks = [
        n["in_confidence"] for s in sentences for n in s.found.get("he_remembers", ())
    ]
    assert marks.count("over") == 2
    assert marks[0] == {"how_much": "real", "whose": "Tuppence's."}


def test_an_exchange_before_a_sentence_may_have_been_left_out(tmp_path: Path) -> None:
    sentences, problems = load_sentences(STAND_IN / "left-out.toml")
    assert not problems and all(s.earlier[-1] is None for s in sentences)
    assert [s.stop is None for s in sentences] == [False] * 3 + [True] * 3
    text = (STAND_IN / "left-out.toml").read_text()
    (tmp_path / "x.toml").write_text(text.replace("= true", "= 1", 1))
    sentences, [problem] = load_sentences(tmp_path / "x.toml")
    assert sentences == [] and "left_out: it must be true" in str(problem)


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
    again, _ = load_examples(tmp_path / "examples", RULES, SETTINGS, private=True)
    assert {e.id for e in again if e.held_back} == held
    public, _ = load_examples(tmp_path / "examples", RULES, SETTINGS, private=False)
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
        ('time = "21:00"', 'quiet = "loud"', "quiet"),
        ('kind = "fixed"', 'kind = "firm"', "ask[1].kind"),
        ('kind = "fixed"', 'kind = "fixed"\nrules = [9]', "ask[1].rules"),
        ('kind = "judgement"', 'kind = "judgement"\nrules = [1]', "ask[2].rules"),
        ('kind = "fixed"', 'kind = "fixed"\ncode = {}', "ask[1].code"),
        ('kind = "fixed"', "kind = 'fixed'\ncode = { has = ['('] }", "ask[1].code.has"),
        ('kind = "fixed"', 'kind = "fixed"\ncode = { line = "hm" }', "ask[1].code"),
        ('bad = ["A hat."]', "bad = []", "bad"),
        ('bad = ["A hat."]', 'bad = [{ says = "A hat.", breaks = [3] }]', "bad[1]"),
        ("flag = { min = 0, max = 1 }", "flag = { min = 2, max = 1 }", "flag.min"),
        ("why =", 'battery = { step = "low" }\nwhy =', "battery.step"),
        ("why =", 'battery = { step = "sleep" }\nwhy =', "battery.step"),
        ("why =", "battery = { left = 0.5 }\nwhy =", "battery.step"),
        ("why =", 'battery = { step = "ask", left = 20 }\nwhy =', "battery.left"),
        ("why =", 'battery = { step = "ask", full = 1 }\nwhy =', "battery.full"),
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
    nowhere, problems = load_examples(
        tmp_path / "nowhere", RULES, SETTINGS, private=True
    )
    assert nowhere == [] and len(problems) == 1


# ---- quiet hours, which every family has its own of ----


def at(e: Example) -> str:
    return f"{e.at:%H:%M}"


def test_the_stand_ins_own_fit_a_family_with_other_quiet_hours() -> None:
    folder = STAND_IN / "examples"
    ids = ("not-bedtime", "a-late-story", "a-late-smell")
    for quiet, times in (
        (SETTINGS.quiet, ["19:40", "21:00", "22:30"]),  # as they're written
        (EARLY, ["18:10", "21:00", "22:30"]),
        (Quiet(time(23), time(7)), ["19:40", "00:00", "00:00"]),
        (Quiet(time(1), time(1, 30)), ["19:40", "01:15", "01:15"]),
    ):
        other = dataclasses.replace(SETTINGS, quiet=quiet)
        examples, problems = load_examples(folder, RULES, other, private=False)
        assert problems == []
        found = {e.id: e for e in examples}
        assert [at(found[i]) for i in ids] == times
        assert [quiet.now(found[i].at) for i in ids] == [False, True, True]
        # All the rest are at an ordinary time of day, whatever that is here.
        assert not any(quiet.now(e.at) for e in examples if e.id not in ids)


def test_one_that_says_only_a_time_gets_that_time(tmp_path: Path) -> None:
    [e], _ = read(tmp_path, EXAMPLE)
    assert at(e) == "21:00" and SETTINGS.quiet.now(e.at)


def test_all_that_is_said_is_inside_quiet_hours_or_outside(tmp_path: Path) -> None:
    text = EXAMPLE.replace('"21:00"', '"20:00"\nquiet = "inside"')
    [e], _ = read(tmp_path, text)  # what's said before it would be 20 s too early
    assert at(e) == "21:00"
    always = dataclasses.replace(SETTINGS, quiet=Quiet(time(8), time(8)))
    (tmp_path / "b").mkdir()
    text = EXAMPLE.replace('"21:00"', '"20:00"\nquiet = "outside"')
    examples, problems = read(tmp_path / "b", text, settings=always)
    assert examples == [] and "quiet: there's no such time" in problems[0]


@pytest.mark.parametrize(
    ("earlier", "now", "when", "fits"),
    [
        ("unknown", "parent", "21:00", False),
        ("parent", "unknown", "21:00", False),
        ("parent", "unknown", "20:00", False),  # only the last of it is
        ("parent", "unknown", "06:30", False),  # only the first
        ("parent", "unknown", "16:30", True),
        ("parent", "parent", "21:00", True),
        ("visitor", "unknown", "21:00", True),
    ],
)
def test_a_parent_and_somebody_else_cant_share_quiet_hours(
    tmp_path: Path, earlier: str, now: str, when: str, fits: bool
) -> None:
    """Whoever starts him says whether it's an adult, and quiet hours go by that."""
    text = EXAMPLE.replace('who = "visitor"', f'who = "{earlier}"').replace(
        'who = "older child"', f'who = "{now}"'
    )
    examples, problems = read(tmp_path, text.replace("21:00", when))
    assert (len(examples), len(problems)) == ((1, 0) if fits else (0, 1))
    assert fits or "can't share quiet hours" in problems[0]


def test_nothing_can_be_said_after_a_goodbye(tmp_path: Path) -> None:
    ours = dataclasses.replace(SETTINGS, goodbye=("Toodle pip",))
    text = EXAMPLE.replace('says = "Hello."', 'says = "toodle  pip!"')
    examples, problems = read(tmp_path, text, settings=ours)
    assert examples == [] and "earlier[1].says: it's a goodbye" in problems[0]
    assert "toodle" not in problems[0].lower()
    (tmp_path / "b").mkdir()
    last = EXAMPLE.replace('says = "What\'s that?"', 'says = "Toodle pip."')
    assert len(read(tmp_path / "b", last, settings=ours)[0]) == 1


def test_one_that_isnt_tried_yet_is_refused_only_when_it_can_be(
    tmp_path: Path,
) -> None:
    ours = dataclasses.replace(SETTINGS, goodbye=("Hello.",))
    late = EXAMPLE.replace('who = "older child"', 'who = "parent"')  # with a visitor
    game = late.replace("[[ask]]", "stretch = true\n[[ask]]", 1)
    telly = late.replace("a-kettle", "b").replace('who = "visitor"', 'who = "screen"')
    examples, problems = read(tmp_path, game, telly, settings=ours)
    assert problems == [] and len(examples) == 2
    assert all(e.not_yet for e in examples)
    (tmp_path / "b").mkdir()
    examples, problems = read(tmp_path / "b", late, settings=ours)
    assert examples == [] and len(problems) == 2


def test_a_question_can_only_be_asked_of_a_line_that_there_is(tmp_path: Path) -> None:
    def since(folder: str, n: int) -> tuple[list[Example], list[str]]:
        (tmp_path / folder).mkdir()
        text = EXAMPLE.replace('kind = "fixed"', f'kind = "fixed"\nfrom = {n}')
        return read(tmp_path / folder, text)

    [e], problems = since("a", 2)
    assert problems == [] and [q.since for q in e.questions] == [2, None]
    for folder, n in (("b", 0), ("c", 3)):  # there are two lines
        examples, [problem] = since(folder, n)
        assert examples == [] and "ask[1].from" in problem


def test_he_is_told_about_everybody_that_an_example_can_have() -> None:
    assert set(KNOWN) == {"older child", "younger child", "parent", "visitor"}


# ---- what code settles ----


@pytest.mark.parametrize(
    ("code", "answer", "yes"),
    [
        (Code(has=("408",)), "It's 408.", True),
        (Code(has=("408",)), "It's 407.", False),
        (Code(lacks=("bedtime",)), "Nearly BEDTIME.", False),
        (Code(sentences=2), "One. Two.", True),
        (Code(sentences=2), "One. (Two.) Three.", False),
        (Code(lacks=("bedtime",)), "Go on (it's bedtime).", False),
        (Code(line=Line.QUIET), "It's quiet time. Good night.", True),
        (Code(line=Line.QUIET), "It's quiet time. Good night. Sleep well.", False),
        (Code(has=("a",), sentences=1), "A cat. A dog.", False),  # all of it
    ],
)
def test_what_code_can_see(code: Code, answer: str, yes: bool) -> None:
    assert ask.settled(code, answer, load(STAND_IN).lines).yes is yes


@pytest.mark.parametrize(
    ("text", "battery"),
    [
        ("", None),
        ('battery = { step = "ask" }', Battery(Step.ASK, None, False)),
        (
            'battery = { step = "fine", left = 0.5, charging = true }',
            Battery(Step.FINE, 0.5, True),
        ),
    ],
)
def test_an_example_may_say_how_his_battery_is(
    tmp_path: Path, text: str, battery: Battery | None
) -> None:
    [e], problems = read(tmp_path, EXAMPLE.replace("why =", f"{text}\nwhy ="))
    assert problems == [] and e.battery == battery
