"""How this Mac starts him at login: robin.shared.login. Nothing here asks launchd for
anything: what it does with that file was tried by hand (agent/README.md)."""

import plistlib
from collections.abc import Sequence
from pathlib import Path

import pytest

from robin.shared.login import AGAIN, agent, main, turn

PROGRAM = "/usr/bin/true", "live"
WHAT = agent(
    "one.of.ours", PROGRAM, Path("/somewhere/login.log"), Path("/private/s.toml")
)


class Launchd:
    def __init__(self, refuses: bool = False) -> None:
        self.asked: list[str] = []
        self.refuses = refuses

    def __call__(self, command: Sequence[str]) -> int:
        self.asked.append(command[1])
        return 1 if self.refuses else 0


def test_he_starts_by_himself_and_again_only_if_he_crashes() -> None:
    assert WHAT["ProgramArguments"] == [*PROGRAM]
    assert WHAT["RunAtLoad"] and WHAT["KeepAlive"] == {"SuccessfulExit": False}
    assert WHAT["ThrottleInterval"] == AGAIN == 60
    # An adult turns him on again on the page, and that changes this file.
    assert WHAT["WatchPaths"] == ["/private/s.toml"]


def test_it_is_put_in_place_and_taken_away(tmp_path: Path) -> None:
    launchd, folder = Launchd(), tmp_path / "agents"
    assert "starts him at login" in turn(True, WHAT, folder, launchd)
    [file] = folder.iterdir()
    assert plistlib.loads(file.read_bytes()) == WHAT
    assert launchd.asked == ["bootout", "bootstrap"]
    assert "any more" in turn(False, WHAT, folder, launchd)
    assert [*folder.iterdir()] == [] and launchd.asked[2:] == ["bootout"]


def test_if_launchd_refuses_nothing_is_left(tmp_path: Path) -> None:
    assert "nothing is in place" in turn(True, WHAT, tmp_path, Launchd(refuses=True))
    assert [*tmp_path.iterdir()] == []


def test_unless_somebody_says_on_it_only_shows_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    launchd = Launchd()

    def types(*args: str) -> str:
        main(lambda: WHAT, args, tmp_path / "agents", launchd)
        return capsys.readouterr().out

    assert "Nothing was done" in types() and launchd.asked == []
    assert not (tmp_path / "agents").exists()
    assert "starts him at login" in types("--on")
    assert "any more" in types("--off")
