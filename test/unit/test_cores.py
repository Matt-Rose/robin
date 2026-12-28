"""The tests leave room on the Mac for whoever else is working on it."""

import cores
import psutil
import pytest


@pytest.mark.parametrize(
    ("busy", "at_once"), [(0, 5), (40, 3), (70, 1), (82, 1), (100, 1)]
)
def test_half_of_the_idle_cores(
    busy: float, at_once: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cpu_percent(interval: float) -> float:
        assert interval >= 1, "too short a look tells nothing"
        return busy

    monkeypatch.setattr(psutil, "cpu_count", lambda: 10)
    monkeypatch.setattr(psutil, "cpu_percent", cpu_percent)
    assert cores.workers() == at_once
