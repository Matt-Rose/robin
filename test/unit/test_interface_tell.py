"""pixi run interface-tell: messages to the adults' phones, by hand."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest
from clockwork import START
from interface_sim import PretendPhones, PretendPost, Sender

from robin.between import ALOUD, INSISTS, Post
from robin.interface import tell
from robin.interface.pushover import Sent
from robin.shared.log import Log

WORDS = "Robin has spent a lot."


class Command:
    def __init__(
        self,
        folder: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        self.folder, self.patch, self.capsys = folder, monkeypatch, capsys
        self.his: Post | None = None  # what waits in his record, if there's one
        self.spare = PretendPost()

    @contextmanager
    def _open(self, post: Post) -> Generator[tuple[Post, Log]]:
        log = Log(self.folder / "agent.log", lambda: START)
        yield post, log
        log.close()

    def __call__(self, phones: PretendPhones, *args: str) -> str:
        phones.takes = 0

        def load(gives_up: int = 0) -> PretendPhones:
            return phones

        self.patch.setattr(tell, "load_phones", load)
        his = self.his
        opener = None if his is None else lambda: self._open(his)
        try:
            tell.main(opener, lambda: self._open(self.spare), lambda: START, args)
        except SystemExit as e:
            return f"{self.capsys.readouterr().out}{e.code}"
        return self.capsys.readouterr().out


@pytest.fixture
def command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Command:
    return Command(tmp_path, monkeypatch, capsys)


@pytest.mark.parametrize("insist", [False, True])
def test_a_test_says_that_it_is_one_and_touches_no_record(
    command: Command, insist: bool
) -> None:
    command.his = PretendPost()
    command.his.news(START, "money", WORDS, ALOUD)
    phones = PretendPhones()
    said = command(phones, "--test", *["--insist"] * insist)
    [m] = phones.got
    assert "only a test" in m.words and "Nothing is wrong" in m.words
    assert m.priority == (INSISTS if insist else -2)
    assert said == "Pushover has the test.\n"
    assert command.his.waiting() == [f"{WORDS} (not tried yet)"]


def test_a_test_that_fails_says_why(command: Command) -> None:
    said = command(PretendPhones(Sent.REFUSED), "--test")
    assert said.startswith("Not sent:") and "look at the two key files" in said


def test_it_sends_what_was_waiting(command: Command, tmp_path: Path) -> None:
    assert command(PretendPhones()) == "Nothing has been said yet."
    command.his = PretendPost()
    command.his.news(START, "money", WORDS, ALOUD)
    before = Sender(command.his, tmp_path)
    before.run(PretendPhones(*[Sent.NO_ANSWER] * 5))
    before.close()
    phones = PretendPhones()
    assert command(phones) == "Nothing is waiting.\n"
    assert [m.words for m in phones.got] == [WORDS]


def test_what_is_still_there_is_shown_and_why(command: Command) -> None:
    command.his = PretendPost()
    command.his.news(START, "money", WORDS, ALOUD)
    said = command(PretendPhones(Sent.NO_ANSWER))
    assert said == f"Not sent:\n  {WORDS} (no answer from Pushover)"
