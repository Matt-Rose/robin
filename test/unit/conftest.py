"""What every test of the agent gets, asked for or not."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def nobody_home(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> Path | None:
    """The agent's keys, its settings and its records are all in the home folder. So its
    tests have an empty one: even a test that starts the real program, because what
    should have refused was broken, finds no key to pay with."""
    if not request.path.name.startswith("test_agent_"):
        return None
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    return home
