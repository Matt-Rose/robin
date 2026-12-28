"""The interface keeps to what robin.between says of it, and so does the pretend mind
that its tests are done with. The real one is held to the same in test_agent_between."""

from collections.abc import Callable, Collection
from pathlib import Path

import pytest
from crossing import ADesk, AMouth, APost, Life
from interface_desk import PretendHouse
from interface_sim import PretendMind, Screen

from robin.between import Mouth, Post, Signed, Signs
from robin.interface.say import Say


class TestHisMouth(AMouth):
    def make(
        self, signs: Signs, looks: Collection[str]
    ) -> tuple[Mouth, Callable[[], str]]:
        screen = Screen()
        return Say(signs, looks, screen), lambda: screen.text


class TestThePretendPost(APost):
    @pytest.fixture
    def post(self, tmp_path: Path) -> Post:
        return PretendMind().post


class TestThePretendDesk(ADesk):
    @pytest.fixture
    def life(self, tmp_path: Path) -> Life:
        return PretendHouse()


def test_the_pretend_mind_signs_only_what_it_has_signed() -> None:
    mind, other = PretendMind(), PretendMind()
    good = mind.sign("It's a snail.")
    assert mind.signs(good)
    assert not mind.signs(Signed(good.words, b""))
    assert not mind.signs(Signed("It's a slug.", good.mark))
    assert not other.signs(good)
