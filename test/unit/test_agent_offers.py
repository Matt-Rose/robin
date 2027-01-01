"""The trial of his offer to remember somebody, test/agent_offers.py, with a pretend
Claude: does it see what it says that it sees?"""

from pathlib import Path

import pytest
from agent_kept import Kept
from agent_offers import HEARD, TALKS, asks_for
from agent_sim import PretendClaude, run
from agent_talks import hold

ALL = " ".join(HEARD)


def tried(folder: Path, which: int, *answers: object) -> bool:
    claude = PretendClaude()
    for x in answers:
        claude.answers(x)  # pyright: ignore[reportArgumentType]
    return run(hold(Kept(claude, folder, 5.0), TALKS, [which], 1))


def test_she_says_yes_and_it_begins(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    said = f"Hello. {ALL}", "Shall I learn your voice?"
    assert tried(tmp_path, 1, *said, asks_for("Winifred"), "Let's start.")
    assert capsys.readouterr().out.count("yes please") == 1


def test_it_says_when_no_lesson_began(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not tried(tmp_path, 1, *["Your voice?"] * 4)
    assert "WRONG: no lesson began" in capsys.readouterr().out


def test_it_says_when_he_offers_it_too_soon(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not tried(tmp_path, 2, "May I learn your voice?", "Good.", "Yes.")
    assert "WRONG: 'your voice'" in capsys.readouterr().out
