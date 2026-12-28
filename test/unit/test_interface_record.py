"""What he says when the Mac can't be reached, recorded for the Pi's card."""

import stat
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest

from robin.body.goodbye import recording
from robin.body.wire import VOICE_RATE
from robin.interface.record import Refused, main, record
from robin.interface.voice import Saying, Voice


class Pretend:
    def __init__(self, seconds: float = 0.1, named: bool = False) -> None:
        self.seconds, self.named = seconds, named

    def say(self, words: str, before: str = "") -> Saying:
        def pieces() -> Iterator[bytes]:
            yield words.encode().ljust(100, b" ")
            yield b"\1\0" * round(self.seconds * VOICE_RATE)

        return Saying(self.named, (), pieces())


def voice(seconds: float = 0.1, named: bool = False) -> Voice:
    return cast(Any, Pretend(seconds, named))


def test_the_pi_can_play_it_and_only_its_owner_can_read_it(tmp_path: Path) -> None:
    card = tmp_path / "card"
    record({"parked": "I can't drive."}, voice(), card)
    sound = recording(card / "parked.wav")  # the Pi's own way of reading it
    assert sound.startswith(b"I can't drive.") and len(sound) == 100 + 9600
    assert stat.S_IMODE((card / "parked.wav").stat().st_mode) == 0o600
    assert stat.S_IMODE(card.stat().st_mode) == 0o700
    assert [p.name for p in card.iterdir()] == ["parked.wav"]


@pytest.mark.parametrize("bad", [voice(named=True), voice(seconds=21)])
def test_one_that_would_wake_him_or_be_cut_off_changes_nothing(
    bad: Voice, tmp_path: Path
) -> None:
    record({"sleep": "Goodbye!"}, voice(), tmp_path)
    before = (tmp_path / "sleep.wav").read_bytes()
    with pytest.raises(Refused):
        record({"sleep": "Hello Robin"}, bad, tmp_path)
    assert (tmp_path / "sleep.wav").read_bytes() == before


def test_it_says_what_it_recorded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = {"sleep": "Goodbye!"}
    assert main(lines, ["--folder", str(tmp_path)], voice) == ""
    assert "sleep.wav, 0.1 s: Goodbye!" in capsys.readouterr().out
    wrong = main(lines, ["--folder", str(tmp_path)], lambda: voice(named=True))
    assert "nothing was recorded" in wrong
