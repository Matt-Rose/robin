"""What the interface keeps beside his record is saved by a thread of its own."""

import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from threading import Event

import pytest

from robin.body.wire import Charge, Counted, Kept as Share, Step, Trouble
from robin.interface.kept import Writer, open_kept


class SlowDisk:
    def __init__(self) -> None:
        self.goes_on, self.wrote = Event(), list[tuple[str, str]]()

    def __call__(self, file: Path, text: str) -> None:
        assert self.goes_on.wait(20)
        self.wrote.append((file.name, text))


def test_a_slow_disk_holds_nobody_up_and_only_the_newest_text_counts() -> None:
    disk = SlowDisk()
    writer = Writer(disk)
    for i in range(100):
        writer(Path("faults.json"), str(i))
        writer(Path("battery.json"), str(-i))
    assert disk.wrote == []
    disk.goes_on.set()
    writer.close()
    assert ("faults.json", "99") == [x for x in disk.wrote if x[0][0] == "f"][-1]
    assert ("battery.json", "-99") == [x for x in disk.wrote if x[0][0] == "b"][-1]
    assert len(disk.wrote) <= 4


def _save_another(writer: Writer) -> None:
    for _ in range(5000):  # by then the first has failed
        writer(Path("x"), "2")
        time.sleep(0.001)


@pytest.mark.parametrize("then", [_save_another, Writer.close])
def test_if_it_cant_be_saved_thats_heard(then: Callable[[Writer], None]) -> None:
    def full(file: Path, text: str) -> None:
        raise OSError("the disk is full")

    writer = Writer(full)
    writer(Path("x"), "1")
    with pytest.raises(OSError, match="full"):
        then(writer)


def test_his_faults_and_his_battery_are_saved_that_way(tmp_path: Path) -> None:
    disk = SlowDisk()
    kept = open_kept(tmp_path, lambda: datetime.now(UTC), disk)
    share = Share(1, 2, 3, 0.5)
    kept.battery.hear("robin-1", Charge(Step.FINE, 0.5, False, False, share))
    kept.faults.hear("robin-1", Trouble("run", (), (), (), 60.0, 0, 0))
    asking = Charge(Step.FINE, None, False, True, Share(9, 9, None, 0))
    assert kept.battery.hear("robin-1", asking) == Counted(share)  # before it's saved
    assert disk.wrote == []
    disk.goes_on.set()
    kept.writer.close()
    assert sorted(x[0] for x in disk.wrote) == ["battery.json", "faults.json"]
