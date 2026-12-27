"""What every test of the program on the Mac gets, asked for or not."""

from pathlib import Path

import pytest

HIS = ("test_agent_", "test_interface_", "test_joined")


@pytest.fixture(autouse=True)
def nobody_home(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> Path | None:
    """Its keys, its settings and its records are all in the home folder. So its
    tests have an empty one: even a test that starts the real program, because what
    should have refused was broken, finds no key to pay with."""
    if not request.path.name.startswith(HIS):
        return None
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    return home
