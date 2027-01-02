"""Every deliberate breakage still has something to break.

Its name must not match the files that the breakages are tried on. There, a breakage has
always just changed the text that this looks for, so this would take the credit."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
from sabotaging_boards import COMPONENTS, Component

ROOT = Path(__file__).parents[2]


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("sabotage", path)
    assert spec is not None and spec.loader is not None
    sabotage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sabotage)
    return sabotage


@pytest.mark.parametrize("name", COMPONENTS)
def test_every_breakage_of_the_boards_and_the_bench_matches_it_once(name: str) -> None:
    it = Component.load(name)
    files = {file: (ROOT / file).read_text() for _, file, *_ in it.rules}
    gone = [what for what, file, old, _ in it.rules if files[file].count(old) != 1]
    assert gone == [] and len({what for what, *_ in it.rules}) == len(it.rules) > 100
    run = {Path(test).name for file in files for test in it.tests_of(ROOT, file)}
    assert run and Path(__file__).name not in run
    assert all((ROOT / "test/unit" / test).exists() for test in run)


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


@pytest.mark.parametrize("name", COMPONENTS)
def test_what_noticed_last_time_can_be_run_again(name: str) -> None:
    """It once named tests in a temporary folder, so none was ever tried first."""
    kept = json.loads((ROOT / name / "noticed.json").read_text())
    files = {name.split("::")[0] for name in kept.values()}
    assert files and all((ROOT / "test/unit" / f).exists() for f in files), files


def test_every_breakage_of_the_pis_side_matches_it_once() -> None:
    body = load(ROOT / "body/sabotage.py")
    # The first one breaks nothing, and counts only if it finds its line too.
    items: list[tuple[str, str, str, str]] = [body.NOTHING, *body.SABOTAGE]
    his = ROOT / "src/robin/body"
    gone = [n for n, file, old, _ in items if (his / file).read_text().count(old) != 1]
    assert gone == [] and len({n for n, *_ in items}) == len(items) > 400
