"""How he's started by this Mac at login, and what the adults' pages read of his bodies:
robin.joined."""

import shutil
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from agent_sim import PretendClaude, put_pass

from robin import joined
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.between import Cant
from robin.body.faults import Faults
from robin.body.versions import Versions
from robin.body.wire import Package, Seen, Stage, Trouble, Update


@pytest.fixture
def private(tmp_path: Path) -> Path:
    return Path(shutil.copytree(STAND_IN, tmp_path / "private"))


def _lets_him(private: Path, yes: bool) -> None:
    file = private / "settings.toml"
    text = file.read_text()
    old, new = ("false", "true") if yes else ("true", "false")
    assert f"commissioned = {old}" in text
    file.write_text(text.replace(f"commissioned = {old}", f"commissioned = {new}"))


def _why_not(private: Path) -> str | None:
    record = private.parent / "record"
    return joined._may_not_begin(record, load(private))  # pyright: ignore[reportPrivateUsage]


def test_by_himself_he_needs_an_adult_and_a_pass(private: Path) -> None:
    record = private.parent / "record"
    assert _why_not(private) == "no adult has let him"
    assert not record.exists()  # so nothing is brought up to date for nothing
    _lets_him(private, True)
    assert "no pass on record" in str(_why_not(private))
    put_pass(record, load(private))  # typed to, he's somebody else
    assert "in his body" in str(_why_not(private))
    put_pass(record, load(private), bodily=True)
    assert _why_not(private) is None
    _lets_him(private, False)
    assert _why_not(private) == "no adult has let him"


def test_he_goes_on_while_the_settings_cant_be_read(private: Path) -> None:
    _lets_him(private, True)
    off = joined._turned_off(private)  # pyright: ignore[reportPrivateUsage]
    assert not off()
    file = private / "settings.toml"
    text = file.read_text()
    file.unlink()
    assert not off()
    file.write_text(text.replace("commissioned = true", "commissioned = "))
    assert not off()
    file.write_text(text.replace("commissioned = true", "commissioned = false"))
    assert off()


@pytest.mark.parametrize("supervised", [True, False])
def test_not_let_he_ends_at_once_and_with_no_error(
    supervised: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def made(_: bool) -> Any:
        pytest.fail("nothing of him is needed for that, so nothing can go wrong")

    monkeypatch.setattr(joined, "HOME", tmp_path)
    monkeypatch.setattr(joined, "_made_from", made)
    if supervised:
        with pytest.raises(SystemExit):
            joined.live_with_him(["--stand-in", "--by-itself", "--supervised"])
        return
    joined.live_with_him(["--stand-in", "--by-itself"])
    assert "no adult has let him" in capsys.readouterr().out
    assert [*tmp_path.iterdir()] == []


@pytest.mark.parametrize("by_itself", [True, False])
def test_only_by_himself_does_he_stop_when_an_adult_turns_him_off(
    by_itself: bool, private: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Started by hand he goes on, or nobody could try him before he's let."""
    _lets_him(private, True)
    record = private.parent / "record"
    put_pass(record / "stand-in", load(private), bodily=True)
    leaves: list[Callable[[], bool] | None] = []

    async def live(*how: Any) -> str:
        leaves.append(how[-2])
        return ""

    def made(stand_in: bool) -> Any:
        return load(private), PretendClaude(), None, None

    monkeypatch.setattr(joined, "HOME", record)
    monkeypatch.setattr(joined, "STAND_IN", private)
    monkeypatch.setattr(joined, "_made_from", made)
    monkeypatch.setattr(joined, "_live", live)
    joined.live_with_him(["--stand-in", *["--by-itself"] * by_itself], nullcontext)
    [leave] = leaves
    if not by_itself:
        assert leave is None
        return
    assert leave is not None and not leave()
    _lets_him(private, False)
    assert leave()


# ---- what's wrong with his bodies, on the pages ----


def test_the_pages_read_his_lists(tmp_path: Path) -> None:
    faults, held = joined.his_faults(tmp_path), joined.his_versions(tmp_path)
    assert list(faults()) == [] and list(held()) == []
    assert [*tmp_path.iterdir()] == []  # they're his to write
    seen = Seen("fan", "", "doesn't turn", True, 1, (5.0,))
    trouble = Trouble("a", (seen,), (), (), 60.0, 0, 0)
    Faults(tmp_path / "faults.json").hear("robin-1", trouble)
    [fault] = faults()
    assert (fault.body, fault.part, fault.sure) == ("robin-1", "fan", "broken")
    assert fault.since.tzinfo
    versions = Versions(tmp_path / "versions.json")
    package = Package("linux", "7.0", "7.1")
    failed = Update(Stage.TROUBLE, "1", (package,), "it failed", "", "a card", 5.0)
    versions.hear("robin-1", failed)
    [linux] = held()
    assert linux.name == "linux" and linux.why.startswith("7.1. ")
    for file, ask in (("faults.json", faults), ("versions.json", held)):
        (tmp_path / file).write_text("{")
        with pytest.raises(Cant, match="can't be read"):
            ask()
