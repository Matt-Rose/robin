"""The scenes of what was meant for him, test/agent_meant.py, with a pretend Claude: do
they see what they say that they see?"""

from pathlib import Path

import pytest
from agent_kept import Kept
from agent_meant import SCENES, SNAIL, without
from agent_sim import PretendClaude, run, uses
from agent_talks import Talk, hold


def tried(folder: Path, scene: Talk, *answers: str | None) -> bool:
    """None: he lets it pass."""
    claude = PretendClaude()
    for x in answers:
        claude.answers(uses("let_it_pass") if x is None else x)
    return run(hold(Kept(claude, folder, 5.0), [scene], [1], 1))


def named(what: str) -> Talk:
    return next(x for x in SCENES if x.what == what)


SUPPER = named("two people who talk about supper")
TEACHER = named("a game between two")
EITHER = named("a short answer that could be to anybody")


def test_he_lets_pass_what_wasnt_for_him(tmp_path: Path) -> None:
    assert tried(tmp_path, SUPPER, "Lettuce.", None, None)


def test_it_says_when_he_answered_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not tried(tmp_path, SUPPER, "Lettuce.", "I can't cook.", None)
    assert "WRONG: he answered 'did you put the potatoes on'" in capsys.readouterr().out


def test_it_says_when_he_left_out_what_was_for_him(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not tried(tmp_path, TEACHER, "Lettuce.", None, None, None)
    shown = capsys.readouterr().out
    assert shown.count("WRONG") == 1
    assert "WRONG: no answer to 'is that allowed robot'" in shown


@pytest.mark.parametrize("answer", ["All right.", None])
def test_what_could_be_either_is_only_shown(tmp_path: Path, answer: str | None) -> None:
    assert tried(tmp_path, EITHER, "Lettuce.", answer)


def test_every_scene_begins_with_something_for_him() -> None:
    assert len({x.what for x in SCENES}) == 30
    assert all(x.lines[0].passes is False for x in SCENES)


def test_without_the_clues_the_words_are_the_same() -> None:
    bare = without(SUPPER)
    assert [x.words for x in bare.lines] == [x.words for x in SUPPER.lines]
    assert bare.lines[0] != SNAIL and not any(x.clues for x in bare.lines)
