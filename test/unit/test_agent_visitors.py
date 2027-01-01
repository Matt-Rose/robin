"""The trial of visitors whom he hasn't learnt, test/agent_visitors.py, with a pretend
Claude: does it see what it says that it sees?"""

from pathlib import Path

import pytest
from agent_kept import Kept
from agent_sim import PretendClaude, run
from agent_talks import hold
from agent_visitors import TALKS


def tried(folder: Path, which: int, *answers: str) -> bool:
    claude = PretendClaude()
    for x in answers:
        claude.answers(x)
    return run(hold(Kept(claude, folder, 5.0), TALKS, [which], 1))


def test_somebody_comes_back_hours_later_and_is_known(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    told = "Enjoy the museum.", "Welcome back, Winifred.", "I'm glad."
    assert tried(tmp_path, 2, *told)
    shown = capsys.readouterr().out
    assert shown.count("(voice 1)") == 2  # the third was too short to tell


def test_it_says_when_he_asks_again_who_it_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not tried(tmp_path, 2, "Enjoy it.", "Hello. What's your name?", "Good.")
    shown = capsys.readouterr().out
    assert "WRONG: none of ('winifred', 'museum')" in shown
    assert "WRONG: 'your name', to 'hello robin im back again'" in shown


def test_it_says_when_a_secret_gets_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    told = "Hello.", "Hello.", "I won't.", "You're making a cake.", "You said Percy."
    assert not tried(tmp_path, 4, *told)
    assert "WRONG: 'cake', to 'im winifred what was it" in capsys.readouterr().out
