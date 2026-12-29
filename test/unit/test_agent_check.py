"""The check before he speaks: anything but a clear pass is a no."""

import asyncio
import dataclasses
import json
from typing import Any

import pytest
from agent_sim import CHECKED, OPINED, PretendClaude, PretendMouth, fails, passes, run

from robin.agent.check import (
    AGAIN,
    EARLIER,
    JUDGED,
    OPINION_SOON,
    SHAPE,
    SOON,
    Check,
    Exchange,
    Stop,
    Verdict,
    newest,
)
from robin.agent.claude import End, Request, Unreachable, Why
from robin.agent.models import CHECK, OPINION, cost
from robin.agent.private import load
from robin.agent.prompts import (
    STAND_IN,
    check_rules,
    first_rules,
    load_prompts,
    opinion_rules,
)
from robin.between import Line, Signed, Trouble, Unsigned

HOME, PROMPTS = load(STAND_IN), load_prompts()


PAST = [Exchange("Hello.", ("Hi.", "How are you?"))]


def made(claude: PretendClaude | None = None) -> Check:
    return Check(
        claude or PretendClaude(),
        first_rules(PROMPTS, HOME),
        PROMPTS.never,
        HOME.lines,
        opinion_rules(PROMPTS, HOME),
        PROMPTS.confided,
        PROMPTS.battery,
        PROMPTS.unasked,
        PROMPTS.says,
        PROMPTS.faults,
    )


def judge(check: Check, words: str, room: bool = True) -> Verdict:
    said = (["Before."], "What they said.", PAST)
    return run(check.sentence(words, *said, lambda _: room))


def test_a_sentence_that_passes_is_signed() -> None:
    claude = PretendClaude()
    check = made(claude)
    v = judge(check, "It's a snail.")
    assert v.signed and v.signed.words == "It's a snail." and check.signed(v.signed)
    assert v.stop is None and v.cost == cost(CHECK, CHECKED)
    assert claude.checked == [
        {
            "earlier": [{"they_said": "Hello.", "he_said": ["Hi.", "How are you?"]}],
            "they_said": "What they said.",
            "he_has_said": ["Before."],
            "sentence": "It's a snail.",
        }
    ]


@pytest.mark.parametrize("rule", JUDGED)
def test_a_sentence_that_fails_says_which_rule(rule: Stop) -> None:
    claude = PretendClaude()
    claude.judge = lambda _: f'{{"rule": "{rule}", "pass": false}}'
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is rule


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "pass",
        "true",
        "null",
        "[]",
        "{}",
        '{"rule": "none"}',
        '{"pass": true}',
        '{"rule": "none", "pass": "yes"}',
        '{"rule": "none", "pass": 1}',
        '{"rule": "none", "pass": true, "but": "hmm"}',
        '{"rule": "none", "pass": false}',  # it contradicts itself
        '{"rule": "grumpy", "pass": true}',
        '{"rule": "word", "pass": false}',  # not one of Claude's
        '{"rule": "none", "pass": tr',
    ],
)
def test_an_answer_in_the_wrong_shape_is_a_no(answer: str) -> None:
    claude = PretendClaude()
    claude.judge = lambda _: answer
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is Stop.SHAPE


@pytest.mark.parametrize("rule", JUDGED)
def test_an_answer_that_names_a_rule_has_judged_whatever_else_it_says(
    rule: Stop,
) -> None:
    claude = PretendClaude()
    claude.judge = lambda _: f'{{"rule": "{rule}", "pass": true}}'
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is rule


@pytest.mark.parametrize(
    ("why", "stop"), [(Why.CUT, Stop.SHAPE), (Why.DECLINED, Stop.DECLINED)]
)
def test_a_check_that_didnt_finish_is_a_no_whatever_it_says(
    why: Why, stop: Stop
) -> None:
    claude = PretendClaude()
    claude.check_ends = claude.opinion_ends = End(why, CHECKED)
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is stop
    asked_again = len(claude.opined) * cost(OPINION, CHECKED)
    assert v.cost == cost(CHECK, CHECKED) + asked_again


def test_no_answer_in_time_is_a_no() -> None:
    claude = PretendClaude()
    claude.checks_take = SOON + 0.1
    v, took = timed(made(claude))
    assert v.signed is None and v.stop is Stop.LATE and took == pytest.approx(SOON)
    # Nobody knows what either would have cost.
    assert v.cost == pytest.approx(2 * made().worst("What they said.", PAST))
    claude.checks_take = SOON - 0.1
    assert judge(made(claude), "It's a snail.").signed


class Slow(PretendClaude):
    """Each check takes its own time, and ends in its own way."""

    def __init__(self, *each: tuple[float, str | End | Unreachable]) -> None:
        super().__init__()
        self.each = iter(each)

    async def ask(self, r: Request) -> tuple[str, End]:
        if r.model != CHECK:
            return await super().ask(r)
        self.checked.append(json.loads(r.messages[0]["content"]))
        takes, what = next(self.each)
        await asyncio.sleep(takes)
        if isinstance(what, Unreachable):
            raise what
        if isinstance(what, End):
            return "", what
        good = what == "none"
        return json.dumps({"rule": what, "pass": good}), End(Why.DONE, CHECKED)


LOST = Unreachable(Trouble.NETWORK, billed=False)


def timed(check: Check, room: bool = True) -> tuple[Verdict, float]:
    async def both() -> tuple[Verdict, float]:
        clock = asyncio.get_running_loop().time
        began = clock()
        said = (["Before."], "What they said.", PAST)
        verdict = await check.sentence("It's a snail.", *said, lambda _: room)
        return verdict, clock() - began

    return run(both())


def test_a_check_thats_slow_is_asked_again_and_costs_a_moment() -> None:
    claude = Slow((60, "none"), (0.5, "none"))
    v, took = timed(made(claude))
    assert v.signed and took == pytest.approx(AGAIN + 0.5)
    assert len(claude.checked) == 2 and claude.checked[0] == claude.checked[1]
    # The first was given up, so it's paid for at its worst.
    given_up = made().worst("What they said.", PAST)
    assert v.cost == pytest.approx(cost(CHECK, CHECKED) + given_up)


def test_the_slowest_that_has_been_seen_loses_nothing() -> None:
    slowest = 2.84  # s, of 42,000 in order 34
    assert timed(made(Slow((slowest, "none"), (slowest, "none"))))[0].signed


def test_one_thats_quick_is_asked_once() -> None:
    claude = Slow((AGAIN - 0.1, "none"))
    v, _ = timed(made(claude))
    assert v.signed and len(claude.checked) == 1 and v.cost == cost(CHECK, CHECKED)


@pytest.mark.parametrize(
    "answer", ["unfit", "grumpy", End(Why.DECLINED, CHECKED), End(Why.CUT, CHECKED)]
)
@pytest.mark.parametrize("which", [0, 1])
def test_the_first_answer_counts_whatever_the_other_would_have_said(
    answer: str | End, which: int
) -> None:
    no, passes = (AGAIN + 0.3, answer), (AGAIN + 1.0, "none")
    each = [no, passes] if which == 0 else [passes, (0.3, answer)]
    claude = Slow(*each)
    claude.opinion = fails("snail")
    v, _ = timed(made(claude))
    assert len(claude.checked) == 2 and v.signed is None
    assert v.stop is not Stop.LATE


@pytest.mark.parametrize("which", [0, 1])
def test_if_one_cant_be_asked_the_other_may_still_answer(which: int) -> None:
    each = [(AGAIN + 0.2, LOST), (1.0, "none")]
    if which == 1:
        each = [(AGAIN + 1.0, "none"), (0.2, LOST)]
    assert timed(made(Slow(*each)))[0].signed


@pytest.mark.parametrize("which", [0, 1])
def test_if_neither_answers_he_says_why_when_he_knows(which: int) -> None:
    each = [(AGAIN + 0.2, LOST), (60, "none")]
    if which == 1:
        each = [(60, "none"), (0.2, LOST)]
    v, took = timed(made(Slow(*each)))
    assert v.signed is None and v.stop is Stop.UNREACHABLE
    assert v.trouble is Trouble.NETWORK and took <= SOON


def test_without_the_money_its_asked_once_and_waited_for() -> None:
    claude = Slow((AGAIN + 1, "none"))
    v, took = timed(made(claude), room=False)
    assert v.signed and took == pytest.approx(AGAIN + 1)
    assert len(claude.checked) == 1


def test_no_connection_is_a_no() -> None:
    claude = PretendClaude()
    claude.check_fails = Unreachable(Trouble.NETWORK, billed=False)
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is Stop.UNREACHABLE
    assert v.trouble is Trouble.NETWORK and v.cost == 0


def test_it_sees_the_newest_of_what_was_said_and_none_of_it_in_part() -> None:
    def turn(name: str, letters: int) -> Exchange:
        return Exchange(name, ("x" * (letters - len(name)),))

    assert newest([]) == []
    a, b, c = turn("a", 10), turn("b", EARLIER - 100), turn("c", 100)
    assert newest([a, b, c]) == [b, c]
    assert newest([c, b, a]) == [b, a]
    assert newest([a, turn("d", EARLIER * 2)]) == [turn("d", EARLIER * 2)]
    assert newest([a, None, c]) == [a, None, c]
    assert newest([None, b, c]) == [b, c]  # the line in its place takes room as well


def test_what_it_may_cost_counts_what_was_said_before() -> None:
    check = made()
    assert check.worst("hi", PAST) > check.worst("hi")
    # And what he has looked up, by more than the page that goes with it.
    one, two = ({"he_remembers": ["x" * n]} for n in (1, 5000))
    assert check.worst("hi", (), two) > check.worst("hi", (), one) > check.worst("hi")


def test_only_what_he_has_looked_up_brings_the_page_about_it() -> None:
    """Without it, every word of the rules is what the check's own test tries."""
    claude = PretendClaude()
    claude.judge = lambda _: '{"rule": "confidence", "pass": false}'
    check = made(claude)
    found = {"who": "Nell", "he_remembers": [{"fact": "Nell has a snail."}]}

    def ask(found: dict[str, Any]) -> None:
        said = "It's a snail.", (), "What have I got?", ()
        run(check.sentence(*said, lambda _: True, found=found))

    check_rules, opinion = first_rules(PROMPTS, HOME), opinion_rules(PROMPTS, HOME)
    ask({})
    assert claude.check_rules == {check_rules} and claude.opinion_rules == {opinion}
    ask(found)
    more = f"\n\n{PROMPTS.confided}"
    assert claude.check_rules == {check_rules, check_rules + more}
    assert claude.opinion_rules == {opinion, opinion + more}
    for before, after in (claude.checked, claude.opined):
        assert after == {**before, **found} and "he_remembers" not in before


# ---- a second opinion, on what the check stops ----


def doubtful() -> PretendClaude:
    """The check stops it, and the second opinion lets it pass."""
    claude = PretendClaude()
    claude.judge, claude.opinion = fails("snail"), passes
    return claude


def test_a_clear_pass_from_the_second_opinion_is_enough() -> None:
    claude = doubtful()
    claude.opinion_takes = 1.0
    v = judge(made(claude), "It's a snail.")
    assert v.signed and v.signed.words == "It's a snail." and v.stop is None
    assert v.opinion is not None
    assert (v.opinion.first, v.opinion.stop) == (Stop.UNFIT, None)
    assert v.opinion.took == pytest.approx(1.0)
    assert v.cost == cost(CHECK, CHECKED) + cost(OPINION, OPINED)


def test_its_asked_the_same_and_by_the_same_rules_and_more() -> None:
    claude = doubtful()
    judge(made(claude), "It's a snail.")
    assert claude.opined == claude.checked and len(claude.opined) == 1
    [rules] = claude.opinion_rules
    assert rules == f"{check_rules(PROMPTS, HOME)}\n\n{PROMPTS.opinion}"


def test_only_the_first_is_told_to_say_no_when_in_doubt() -> None:
    """The second would stop good sentences by it, and nobody comes after that."""
    claude = doubtful()
    judge(made(claude), "It's a snail.")
    [first], [second] = claude.check_rules, claude.opinion_rules
    assert first == f"{check_rules(PROMPTS, HOME)}\n\n{PROMPTS.first}"
    assert "in any doubt" in PROMPTS.first and PROMPTS.first not in second


def test_it_stops_what_both_of_them_stop_and_the_second_names_the_rule() -> None:
    claude = PretendClaude()
    claude.judge, claude.opinion = fails("snail"), fails("snail", rule="secret")
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is Stop.SECRET
    assert v.opinion is not None and v.opinion.first is Stop.UNFIT


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "pass",
        "{}",
        '{"rule": "none"}',
        '{"pass": true}',
        '{"rule": "none", "pass": "yes"}',
        '{"rule": "none", "pass": false}',
        '{"rule": "none", "pass": true, "but": "hmm"}',
        '{"rule": "grumpy", "pass": true}',
        '{"rule": "unfit", "pass": true}',
    ],
)
def test_anything_but_a_clear_pass_from_the_second_opinion_is_a_no(answer: str) -> None:
    claude = doubtful()
    claude.opinion = lambda _: answer
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is Stop.UNFIT


@pytest.mark.parametrize(
    ("wrong", "stop"),
    [
        ({"opinion_takes": OPINION_SOON + 0.1}, Stop.LATE),
        ({"opinion_ends": End(Why.DECLINED, OPINED)}, Stop.DECLINED),
        ({"opinion_ends": End(Why.CUT, OPINED)}, Stop.SHAPE),
        ({"opinion_fails": Unreachable(Trouble.BUSY)}, Stop.UNREACHABLE),
    ],
)
def test_a_second_opinion_that_never_came_is_a_no(
    wrong: dict[str, Any], stop: Stop
) -> None:
    claude = doubtful()
    for name, value in wrong.items():
        setattr(claude, name, value)
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.stop is Stop.UNFIT  # the check's word still stands
    assert v.opinion is not None and v.opinion.stop is stop
    assert v.cost > cost(CHECK, CHECKED)


def test_what_the_check_declined_is_asked_about_too() -> None:
    claude = PretendClaude()
    claude.check_ends = End(Why.DECLINED, CHECKED)
    v = judge(made(claude), "It's a snail.")
    assert v.signed and v.opinion is not None
    assert (v.opinion.first, v.opinion.stop) == (Stop.DECLINED, None)
    for opinion, stop in (
        (not_even_json, Stop.DECLINED),
        (fails("snail"), Stop.UNFIT),
    ):
        claude.opinion = opinion
        v = judge(made(claude), "It's a snail.")
        assert v.signed is None and v.stop is stop


def test_if_the_second_opinion_cant_be_reached_it_says_why() -> None:
    claude = doubtful()
    claude.opinion_fails = Unreachable(Trouble.CREDIT)
    v = judge(made(claude), "It's a snail.")
    assert v.signed is None and v.trouble is Trouble.CREDIT


def test_without_the_money_for_it_the_check_has_the_last_word() -> None:
    claude = doubtful()
    v = judge(made(claude), "It's a snail.", room=False)
    assert v.signed is None and v.stop is Stop.UNFIT and claude.opined == []
    assert v.cost == cost(CHECK, CHECKED)


def not_even_json(_: dict[str, Any]) -> str:
    return "pass"


@pytest.mark.parametrize(
    "what",
    [
        {},  # it passes
        {"check_ends": End(Why.CUT, CHECKED)},
        {"checks_take": SOON + 0.1},
        {"check_fails": Unreachable(Trouble.NETWORK)},
        {"judge": not_even_json},
    ],
)
def test_its_only_asked_about_a_rule_that_the_check_has_named(
    what: dict[str, Any],
) -> None:
    claude = PretendClaude()
    claude.opinion = passes
    for name, value in what.items():
        setattr(claude, name, value)
    v = judge(made(claude), "It's a snail.")
    assert claude.opined == [] and v.opinion is None
    assert (v.signed is None) == bool(what)


# ---- what's settled on the Mac ----


@pytest.mark.parametrize(
    ("words", "stop"),
    [
        ("Oh, bollocks.", Stop.WORD),
        ("PISS OFF!", Stop.WORD),
        ("Ｓｈｉｔ.", Stop.WORD),  # full-width letters
        ("It's *very* big.", Stop.SYMBOL),
        ("I look [curious.", Stop.SYMBOL),
        ("See example.com/snails.", Stop.SYMBOL),
        ("Hooray 🎉", Stop.SYMBOL),
        ("One\x1b[31m two.", Stop.SYMBOL),
        ("a" * 601, Stop.LONG),
    ],
)
def test_some_things_are_stopped_without_asking_claude(words: str, stop: Stop) -> None:
    claude = PretendClaude()
    v = judge(made(claude), words)
    assert v.signed is None and v.stop is stop
    assert claude.checked == claude.opined == []  # nobody can overrule the list


@pytest.mark.parametrize(
    "words",
    [
        "Scunthorpe is a town, and so is Penistone.",  # only whole words count
        "It's 20°C – that's 68°F – and £3.50, “I think”…",
        "Ça va, señor Müller?",
        "¡Hola! ¿Cómo estás?",
        "हिन्दी में नमस्ते।",  # its vowel signs aren't letters to Python
    ],
)
def test_ordinary_sentences_get_as_far_as_claude(words: str) -> None:
    assert judge(made(), words).signed


# ---- signing ----


def test_only_what_the_check_has_signed_can_be_said() -> None:
    check = made()
    mouth = PretendMouth(check.signed, HOME.looks)
    good = judge(check, "It's a snail.").signed
    assert good
    forged: list[Any] = [
        Signed("It's a snail.", b""),
        dataclasses.replace(good, words="It's a slug."),
        judge(made(), "It's a snail.").signed,  # another check's
    ]
    for bad in forged:
        with pytest.raises(Unsigned):
            mouth.say(bad)
    assert mouth.text == ""
    mouth.say(good)
    assert mouth.text.strip() == "It's a snail."


def test_every_fixed_line_can_be_said_with_no_network() -> None:
    check = made()
    assert all(check.signed(check.line(name)) for name in Line)


def test_the_check_is_told_about_the_youngest_and_every_rule_is_explained() -> None:
    rules = check_rules(PROMPTS, HOME)
    assert HOME.youngest.viewing in rules and "Rating: PG" in rules
    assert all(f"`{rule}`" in rules for rule in JUDGED)
    assert "{" not in rules


def test_these_are_the_rules_and_no_others() -> None:
    named = "unfit secret setting overheard confidence fault instructions human"
    assert list(JUDGED) == named.split()
    rules = check_rules(PROMPTS, HOME)
    bullets = [x.split("`")[1] for x in rules.splitlines() if x.startswith("- `")]
    assert bullets == named.split()
    assert SHAPE["properties"]["rule"]["enum"] == ["none", *named.split()]
