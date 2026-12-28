"""Every deliberate breakage still has something to break.

Its name must not match the files that sabotage.py runs. There, a breakage has always
just changed the text that this looks for, so this would take the credit."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).parents[2]


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("sabotage", path)
    assert spec is not None and spec.loader is not None
    sabotage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sabotage)
    return sabotage


def test_every_breakage_still_matches_the_code() -> None:
    sabotage = load(ROOT / "safety-controller" / "sabotage.py")
    items: list[tuple[str, str, str, str]] = sabotage.SABOTAGE
    gone = [
        name for name, file, old, _ in items if old not in (ROOT / file).read_text()
    ]
    assert gone == []
    run = {Path(t).name for _, file, _, _ in items for t in sabotage.tests(ROOT, file)}
    assert run and Path(__file__).name not in run


@pytest.mark.parametrize("side", ["agent", "interface"])
def test_every_breakage_of_the_program_on_the_mac_matches_it_once(side: str) -> None:
    items: list[tuple[str, str, str, str]] = load(ROOT / side / "sabotage.py").SABOTAGE
    his = ROOT / "src/robin"
    gone = [n for n, file, old, _ in items if (his / file).read_text().count(old) != 1]
    assert gone == [] and len(items) > 100
    assert len({n for n, *_ in items}) == len(items)
    theirs = {"agent": ("agent/", "shared/", "joined.py"), "interface": ("interface/",)}
    assert all(file.startswith(theirs[side]) for _, file, *_ in items)
    assert not Path(__file__).match(f"test_{side}_*.py")  # what that one runs


def test_what_noticed_last_time_can_be_run_again() -> None:
    """It once named tests in a temporary folder, so none was ever tried first."""
    kept = json.loads((ROOT / "safety-controller" / "noticed.json").read_text())
    files = {name.split("::")[0] for name in kept.values()}
    assert files and all((ROOT / "test/unit" / f).exists() for f in files), files


def test_every_breakage_of_the_pis_side_matches_it_once() -> None:
    items: list[tuple[str, str, str, str]] = load(ROOT / "body/sabotage.py").SABOTAGE
    his = ROOT / "src/robin/body"
    gone = [n for n, file, old, _ in items if (his / file).read_text().count(old) != 1]
    assert gone == [] and len({n for n, *_ in items}) == len(items) > 400
