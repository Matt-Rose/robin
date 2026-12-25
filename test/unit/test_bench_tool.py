"""The bench tool as a person or Claude Code runs it, on a pretend bench."""

from pathlib import Path

import pytest

from bench.__main__ import main
from bench.ports import ComesAndGoes

ALONE = ["--trip", "15", "--fuse", "2", "--pretend"]
THERE = ["--trip", "15", "--fuse", "5", "--attended", "--pretend"]


def test_a_session_from_start_to_finish(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def bench(*words: str) -> int:
        return main(list(words), tmp_path)

    timing = ["timing", "--ohms", "100000", "--microfarads", "1", "--pretend"]
    assert bench("run", "motors-answer", *THERE) == 1
    assert "check the timing first" in capsys.readouterr().out
    assert bench(*timing) == 0
    assert bench("run", "motors-answer", *THERE) == 0

    assert bench("run", "battery", *ALONE) == 1
    assert "calibrate channel 1" in capsys.readouterr().out
    assert bench("calibrate", *ALONE) == 0
    for channel in "01":
        assert bench("meter", channel, "12.0", "14.4", "--pretend") == 0
    assert bench("run", "battery", *ALONE) == 0

    assert "PRETEND PASS battery" in capsys.readouterr().out
    assert len(list((tmp_path / "raw").glob("*.csv.gz"))) == 3
    assert not (tmp_path / "results").exists()


def test_what_a_person_has_set_must_be_said(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["run", "battery", "--pretend"], tmp_path)


class Port:
    def __init__(self) -> None:
        self.there, self.closed = True, False

    def read(self, size: int, /) -> bytes:
        if not self.there:
            raise OSError
        return b"hello"

    def write(self, data: bytes, /) -> None:
        if not self.there:
            raise OSError

    def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize("by", ["read", "write"])
def test_a_port_that_vanishes_is_opened_again(by: str) -> None:
    now, ports = [0.0], list[Port]()

    def open() -> Port:
        if now[0] < 1:
            raise OSError
        ports.append(Port())
        return ports[-1]

    port = ComesAndGoes(open, lambda: now[0])
    assert port.read(9) == b""  # it isn't there yet
    now[0] = 1
    assert port.read(9) == b"hello"
    ports[0].there = False
    if by == "read":
        assert port.read(9) == b""
    else:
        port.write(b"x")
    assert ports[0].closed
    now[0] = 2
    assert port.read(9) == b"hello" and len(ports) == 2
