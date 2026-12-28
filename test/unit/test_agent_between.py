"""The mind keeps to what robin.between says of it, and so does the pretend mouth that
its tests use. The real mouth is held to the same in test_interface_between."""

from collections.abc import Callable, Collection
from pathlib import Path

import pytest
from agent_sim import PretendMouth
from crossing import GOOD, ADesk, AMouth, APost, Life, fits
from desk_sim import RealLife

from robin.agent.judge.him import Silent
from robin.agent.store import Store
from robin.between import Mouth, Post, Signed, Signs, Unsigned


class TestTheRecord(APost):
    @pytest.fixture
    def post(self, tmp_path: Path) -> Post:
        return Store(tmp_path)

    def test_it_all_waits_in_the_file(self, tmp_path: Path) -> None:
        """So a crash loses none, and two programs don't both send it."""
        one, two = Store(tmp_path), Store(tmp_path)
        self.test_nobody_else_gets_it_until_the_lease_is_up(one)
        assert two.waiting() == one.waiting() != []


class TestTheDesk(ADesk):
    @pytest.fixture
    def life(self, tmp_path: Path) -> Life:
        return RealLife(tmp_path)


class TestThePretendMouth(AMouth):
    def make(
        self, signs: Signs, looks: Collection[str]
    ) -> tuple[Mouth, Callable[[], str]]:
        mouth = PretendMouth(signs, looks)
        return mouth, lambda: mouth.text


def test_the_judges_mouth_refuses_what_the_real_one_would() -> None:
    """Nobody hears it. But he's judged by what he'd really have said."""
    mouth = Silent(lambda s: s == GOOD, ["curious"])
    fits(mouth, Mouth)
    mouth.say(GOOD)
    mouth.look("curious")
    mouth.look("look: up")
    with pytest.raises(Unsigned):
        mouth.say(Signed(GOOD.words, b""))
    with pytest.raises(KeyError):
        mouth.look("Hello, it's me")
