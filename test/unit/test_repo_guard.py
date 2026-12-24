"""The guard against private words. Every term here is invented."""

import io
from pathlib import Path

import pytest
from repo_guard import (
    BROKEN,
    CLEAN,
    FOUND,
    Hit,
    Text,
    compile_term,
    parse_terms,
    run,
    scan,
)

TERM = "Zanzibarra"
OTHER = "Quillfeather"


def one(name: str, text: str) -> list[Text]:
    return [Text(name, text.encode())]


# ---------------------------------------------------------------- what it must catch


def test_a_term_in_a_file_with_its_line() -> None:
    assert scan(one("a.md", f"x\ny {TERM}\n"), [TERM]) == [Hit("a.md", 2, 1)]


def test_a_term_in_a_files_name_without_repeating_it() -> None:
    hits = scan(one(f"docs/{TERM.lower()}_plan.md", ""), [TERM])
    assert hits == [Hit("docs/[redacted]_plan.md", None, 1)]


@pytest.mark.parametrize(
    "text", [TERM.upper(), f"{TERM}_notes", f"x-{TERM}.md", f"{TERM}'s", f"({TERM})"]
)
def test_any_case_and_any_punctuation(text: str) -> None:
    assert scan(one("a", text), [TERM])


def test_a_term_of_two_words_across_a_line_break() -> None:
    assert scan(one("a", "x Old\n  Mill x"), ["Old Mill"]) == [Hit("a", 1, 1)]


def test_an_accent_written_either_way() -> None:
    joined, split = "Zo\u00eblle", "Zoe\u0308lle"
    assert scan(one("a", split), [joined]) and scan(one("a", joined), [split])


def test_text_that_is_not_utf8() -> None:
    assert scan([Text("a", b"\xff\xfe " + TERM.encode())], [TERM])


def test_the_name_of_a_binary_file() -> None:
    picture = Text(f"{TERM}.png", b"\x89PNG\0" + TERM.encode())
    assert scan([picture], [TERM]) == [Hit("[redacted].png", None, 1)]


def test_says_which_term_by_its_number_in_the_list() -> None:
    hits = scan(one("a", f"{OTHER}\n{TERM}"), [TERM, OTHER])
    assert {(h.term, h.line) for h in hits} == {(1, 2), (2, 1)}


# ---------------------------------------------------------------- what it must not


@pytest.mark.parametrize("text", [f"{TERM}n", f"Super{TERM}", f"{TERM}2", "a clean x"])
def test_leaves_longer_words_alone(text: str) -> None:
    assert scan(one("a", text), [TERM]) == []


def test_terms_are_words_and_not_patterns() -> None:
    assert not scan(one("a", "a.b"), ["a+b"]) and scan(one("a", "x a+b"), ["a+b"])


def test_the_list_may_have_comments_and_gaps() -> None:
    assert parse_terms(f"# x\n\n  {TERM} \n\t# y\n{OTHER}\n") == [TERM, OTHER]
    with pytest.raises(ValueError):
        compile_term("  ")


# ---------------------------------------------------------------- passing and failing


def judge(terms: Path | None, strict: bool, text: str = TERM) -> tuple[int, str]:
    out = io.StringIO()
    where = None if terms is None else str(terms)
    code = run(where, strict, lambda: one(f"{TERM}.md", text), out)
    return code, out.getvalue()


@pytest.mark.parametrize("strict", [False, True])
def test_a_find_fails_and_never_prints_the_term_or_the_path(
    tmp_path: Path, strict: bool
) -> None:
    terms = tmp_path / "secret-place"
    terms.write_text(f"{TERM}\n")
    code, said = judge(terms, strict)
    assert code == FOUND and "[redacted].md:1: private term #1" in said
    assert TERM.lower() not in said.lower() and "secret-place" not in said


def test_a_clean_file_passes_when_strict(tmp_path: Path) -> None:
    terms = tmp_path / "terms"
    terms.write_text(f"{OTHER}\n")
    assert judge(terms, strict=True) == (CLEAN, "repo-guard: OK (1 terms, 1 texts)\n")


@pytest.mark.parametrize("strict,code", [(False, CLEAN), (True, BROKEN)])
def test_no_list_or_an_empty_one_fails_only_when_strict(
    tmp_path: Path, strict: bool, code: int
) -> None:
    empty = tmp_path / "terms"
    empty.write_text("# nothing yet\n")
    for terms in (None, empty):
        got, said = judge(terms, strict)
        assert got == code and ("ERROR" if strict else "NOT CHECKED") in said


@pytest.mark.parametrize("strict", [False, True])
def test_a_list_that_should_be_there_and_is_not_always_fails(
    tmp_path: Path, strict: bool
) -> None:
    code, said = judge(tmp_path / "secret-place", strict)
    assert code == BROKEN and "secret-place" not in said
    (tmp_path / ".secret-place.icloud").write_text("")
    assert "iCloud" in judge(tmp_path / "secret-place", strict)[1]
