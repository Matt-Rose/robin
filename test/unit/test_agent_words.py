"""His answer, cut into whole sentences and looks."""

import pytest

from robin.agent.words import LONGEST_FLAG, Sentence, Sentences


def cut(text: str, size: int = 1) -> list[Sentence]:
    s = Sentences(["curious", "sorry"])
    whole: list[Sentence] = []
    for i in range(0, len(text), size):
        whole += s.add(text[i : i + size])
    return whole + s.end()


def words(text: str) -> list[str]:
    return [s.words for s in cut(text)]


@pytest.mark.parametrize(
    ("text", "sentences"),
    [
        ("One. Two! Three? Four", ["One.", "Two!", "Three?", "Four"]),
        ("It's 3.5 metres. Yes.", ["It's 3.5 metres.", "Yes."]),
        ("Dr. Snail is in. Good.", ["Dr. Snail is in.", "Good."]),
        ('He said "Stop!" Then he ran.', ['He said "Stop!"', "Then he ran."]),
        ("Well... I think so.", ["Well...", "I think so."]),
        ("¡Hola! ¿Qué tal? Bien.", ["¡Hola!", "¿Qué tal?", "Bien."]),
        ("नमस्ते। कैसे हो?", ["नमस्ते।", "कैसे हो?"]),
        ("A line\nAnother", ["A line", "Another"]),
        ("  Spaces   and\ttabs. ", ["Spaces and tabs."]),
        ("", []),
    ],
)
def test_sentences_are_cut_where_they_end(text: str, sentences: list[str]) -> None:
    assert words(text) == sentences


@pytest.mark.parametrize("size", [1, 2, 3, 7, 100])
def test_it_doesnt_matter_how_the_text_arrives(size: int) -> None:
    text = "[curious] Is it 2.5? [look: left] I'd say so, Mr. Snail. [sorry]"
    assert cut(text, size) == [
        Sentence("Is it 2.5?", ("curious",)),
        Sentence("I'd say so, Mr. Snail.", ("look: left",)),
        Sentence("", ("sorry",)),
    ]


def test_a_sentence_is_given_out_as_soon_as_it_is_whole() -> None:
    s = Sentences([])
    assert s.add("Hello there") == []
    assert s.add(".") == []  # it may be about to say ".5"
    assert s.add(" ") == [Sentence("Hello there.")]


def test_an_unknown_mark_is_dropped_and_counted_and_never_spoken() -> None:
    s = Sentences(["curious"])
    s.add("[Curious] One [explodes] two [look: behind].")
    assert s.end() == [Sentence("One two.", ("curious",))]
    assert s.unknown == 2


def test_a_bracket_that_isnt_a_mark_is_left_in_for_the_check_to_stop() -> None:
    assert words("One [two") == ["One [two"]
    long = "[" + "x" * 60 + "] Yes."
    assert words(long) == [long]


@pytest.mark.parametrize("size", [1, 7, 1000])
@pytest.mark.parametrize(
    ("text", "said"),
    [
        # Closed: all of it goes, however long it is.
        ("One. [tell the adults now: he fell. He is hurt.] Two.", ["One.", "Two."]),
        (f"[tell the adults: {'x' * (LONGEST_FLAG - 18)}] Two.", ["Two."]),
        # Never closed: no more than a sentence of it does.
        ("One. [tell the adults now: hu", ["One."]),
        (
            "One. [tell the adults now: hurt. Get help. Go.",
            ["One.", "Get help.", "Go."],
        ),
        ("[Tell the adults now: hurt\nGet help. Go.", ["Get help.", "Go."]),
        ("[tell the adults: hurt [curious] Get help.", ["Get help."]),
        ("[tell the adults: hurt." + " Get help." * 40, ["Get help."] * 40),
    ],
)
def test_a_flag_is_never_lost_nor_what_comes_after_it(
    text: str, said: list[str], size: int
) -> None:
    s = Sentences(["curious"])
    whole: list[Sentence] = []
    for i in range(0, len(text), size):
        whole += s.add(text[i : i + size])
    whole += s.end()
    assert [x.words for x in whole] == said
    assert len(s.flags) == 1 and s.unknown == 0


def test_something_else_that_begins_with_tell_is_no_flag() -> None:
    assert words("One [tell me more") == ["One [tell me more"]
    assert words("[tell a joke] Two.") == ["Two."]
