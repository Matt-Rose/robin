"""The interface keeps to what robin.between says of it, and so does the pretend mind
that its tests are done with. The real one is held to the same in test_agent_between."""

from collections.abc import Callable, Collection
from pathlib import Path

import pytest
from crossing import ADesk, AMouth, APost, Around, ASenses, Happens, Life
from interface_desk import PretendHouse
from interface_senses import Trial, trial
from interface_sim import PretendMind, Screen

from robin.between import (
    Mouth,
    News,
    Post,
    Said,
    Senses,
    Signed,
    Signs,
    Spoken,
    Unwell,
    Woken,
)
from robin.body.wire import Look, Move, Wish
from robin.interface.lines import Made
from robin.interface.say import LOOKING, Aloud, Say


class TestHisMouth(AMouth):
    def make(
        self, signs: Signs, looks: Collection[str]
    ) -> tuple[Mouth, Callable[[], str]]:
        screen = Screen()
        return Say(signs, looks, screen), lambda: screen.text


class TestHisVoice(AMouth):
    """What it takes comes back as Spoken, whether or not anybody could hear it."""

    def make(
        self, signs: Signs, looks: Collection[str]
    ) -> tuple[Mouth, Callable[[], str]]:
        shown: list[str] = []
        named = {n: Look(pace=i) for i, n in enumerate(looks, 1)}

        class Body:
            def say(self, m: Wish) -> None:
                match m:
                    case Look():
                        shown.extend(n for n, x in named.items() if x == m)
                    case Move():
                        shown.append("look: somewhere")
                    case _:
                        pass

        def told(x: Spoken | Unwell) -> None:
            if isinstance(x, Spoken):
                shown.append(x.sentence.words)

        async def never(_: object) -> None:
            raise AssertionError

        def no_voice() -> None:
            raise AssertionError

        aloud = Aloud(
            signs,
            named,
            no_voice,  # pyright: ignore[reportArgumentType]
            {"It's a snail.": Made("It's a snail.", False, b"\x01\x00")},
            never,
            lambda: 0.0,
            lambda: False,
            told,
            lambda: None,
            lambda _: None,
        )
        aloud.here(Body())

        def out() -> str:
            aloud.ask()
            aloud.hush()
            return " ".join(shown)

        return aloud, out


def test_every_look_of_the_program_is_a_way() -> None:
    assert all(x.startswith("look: ") for x in LOOKING)


class _Around:
    """A Trial whose mind does nothing by itself."""

    def __init__(self, t: Trial) -> None:
        self._t = t
        self.senses: Senses = t.senses
        self.mouth: Mouth = t.talker.mouth
        self.sign = t.mind.sign
        t.talker.answer = lambda _: []
        t.talker.asks = False
        self.news: list[News] = t.talker.each

    async def until(self, what: Callable[[], object]) -> None:
        await self._t.until(what)

    def name(self) -> None:
        self._t.body.call()

    async def called(self) -> None:
        n = len(self.news)
        self.name()
        await self.until(lambda: any(isinstance(x, Woken) for x in self.news[n:]))

    async def says(self, words: str) -> None:
        n = len(self.news)
        self._t.ears.ends.add(words.split()[-1])
        self._t.body.hear(words)
        await self.until(lambda: any(isinstance(x, Said) for x in self.news[n:]))

    async def goes_on(self, words: str) -> None:
        await self.says(words)

    async def vanishes(self) -> None:
        self._t.body.vanish()


class TestHisSenses(ASenses):
    def life(self, folder: Path, what: Happens) -> None:
        async def f(t: Trial) -> None:
            around: Around = _Around(t)
            await what(around)

        trial(folder, f)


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
