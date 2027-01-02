"""The tests leave room on the Mac for whoever else is working on it."""

import threading
import time

import cores
import psutil
import pytest


@pytest.mark.parametrize(
    ("busy", "at_once"), [(0, 5), (20, 4), (40, 3), (70, 3), (100, 3)]
)
def test_half_of_the_idle_cores_but_never_fewer_than_three(
    busy: float, at_once: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With one, all the tests take 24 to 30 minutes, and a commit waits for 30."""

    def cpu_percent(interval: float) -> float:
        assert interval >= 1, "too short a look tells nothing"
        return busy

    monkeypatch.setattr(cores, "CORES", 10)
    monkeypatch.setattr(psutil, "cpu_percent", cpu_percent)
    assert cores.workers() == at_once


def test_its_own_jobs_dont_count_as_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Or a long run would shrink to nothing by itself."""

    def cpu_percent(interval: float | None) -> float:
        assert interval is None, "it mustn't hold up the jobs to look"
        return 70

    monkeypatch.setattr(cores, "CORES", 10)
    monkeypatch.setattr(psutil, "cpu_percent", cpu_percent)
    assert cores.not_others(ours=5) == pytest.approx(8)
    assert cores.not_others(ours=9) == 10, "never more than there are"


class Mac:
    """Ten cores, of which others use some."""

    def __init__(self, others: int) -> None:
        self.others = others
        self.now = self.most = 0
        self._lock = threading.Lock()

    def free(self, ours: int, over: float | None) -> float:
        del ours, over
        return 10 - self.others

    def job(self, n: int) -> int:
        with self._lock:
            self.now += 1
            self.most = max(self.most, self.now)
        time.sleep(0.01)
        with self._lock:
            self.now -= 1
        return n


@pytest.mark.parametrize(("others", "at_once"), [(0, 5), (4, 3), (10, 1)])
def test_a_long_run_keeps_to_its_share(
    others: int, at_once: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cores, "CORES", 10)
    mac = Mac(others)
    answers = cores.side_by_side(mac.job, range(40), mac.free, every=0)
    assert list(answers) == list(range(40)), "all of them, and in order"
    assert mac.most == at_once


def test_a_long_run_makes_room_and_takes_it_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cores, "CORES", 10)
    mac = Mac(0)
    most: list[int] = []
    for n in cores.side_by_side(mac.job, range(180), mac.free, every=0):
        if n in (60, 120):
            mac.others = 8 if n == 60 else 0
        if n in (70, 130):  # those already started have finished by now
            mac.most = 0
        if n in (59, 119, 179):
            most.append(mac.most)
    assert most == [5, 1, 5]


def test_a_job_that_fails_is_heard_of() -> None:
    def fail(n: int) -> int:
        raise ValueError(n)

    with pytest.raises(ValueError, match="1"):
        list(cores.side_by_side(fail, [1, 2], Mac(0).free, every=0))
