"""What each side counts on the other for, by robin.between. The mind's tests use a
pretend mouth and the interface's a pretend mind, so each of those has to do as the real
one does. Whoever inherits from one of these classes is held to it: the real mouth and
the pretend one, the real record and the pretend one.
"""

import inspect
from collections.abc import Callable, Collection
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

import pytest
from clockwork import START

from robin.between import (
    ALOUD,
    INSISTS,
    QUIET,
    WAYS,
    Message,
    Mouth,
    Post,
    Signed,
    Signs,
    Trouble,
    Unsigned,
)


def fits(one: object, protocol: type) -> None:
    """It has each method, with the same names for the same things in the same order.
    Pyright sees to their types."""
    methods = [n for n, x in vars(protocol).items() if inspect.isfunction(x)]
    wanted = [n for n in methods if not n.startswith("_")]
    assert wanted
    for name in wanted:
        got = inspect.signature(getattr(one, name)).parameters
        want = list(inspect.signature(getattr(protocol, name)).parameters.values())[1:]
        assert list(got) == [p.name for p in want], name
        for p in want:
            assert got[p.name].default == p.default, name


GOOD = Signed("It's a snail.", b"mark")


class AMouth:
    """`make` gives one, and what has come out of it so far."""

    def make(
        self, signs: Signs, looks: Collection[str]
    ) -> tuple[Mouth, Callable[[], str]]:
        raise NotImplementedError

    def test_it_fits(self) -> None:
        fits(self.make(lambda _: True, [])[0], Mouth)

    def test_only_what_is_signed_is_said(self) -> None:
        mouth, shown = self.make(lambda s: s == GOOD, [])
        forged: list[Any] = [
            "It's a snail.",
            None,
            Signed(GOOD.words, b""),
            Signed("It's a slug.", GOOD.mark),
        ]
        for bad in forged:
            with pytest.raises(Unsigned):
                mouth.say(bad)
        assert shown() == ""
        mouth.say(GOOD)
        assert shown().strip() == "It's a snail."

    def test_it_asks_about_every_sentence_when_its_said(self) -> None:
        asked: list[Signed] = []
        mouth, _ = self.make(lambda s: (asked.append(s), len(asked) < 3)[1], [])
        mouth.say(GOOD)
        mouth.say(GOOD)
        with pytest.raises(Unsigned):
            mouth.say(GOOD)
        assert asked == [GOOD] * 3

    def test_it_knows_these_looks_and_no_others(self) -> None:
        mouth, shown = self.make(lambda _: False, ["curious"])
        for bad in ("Hello, it's me", "pleased", "look: Hello", "speaker"):
            with pytest.raises(KeyError):
                mouth.look(bad)
        assert shown() == ""
        for good in ("curious", *(f"look: {way}" for way in WAYS)):
            mouth.look(good)
        assert "curious" in shown()

    def test_the_rest_needs_no_words(self) -> None:
        mouth, _ = self.make(lambda _: False, [])
        mouth.ask()
        mouth.took(1.5)
        for trouble in Trouble:
            mouth.trouble(trouble)


LEASE = 60.0  # s


class Why(StrEnum):
    CUT = "somebody cut the cable"


def after(seconds: float) -> datetime:
    return START + timedelta(seconds=seconds)


class APost:
    @pytest.fixture
    def post(self, tmp_path: Path) -> Post:
        raise NotImplementedError

    def test_it_fits(self, post: Post) -> None:
        fits(post, Post)

    def test_nothing_waits_at_first(self, post: Post) -> None:
        assert post.take(START, LEASE) is None
        assert not post.busy(START) and list(post.waiting(everything=True)) == []

    def test_one_that_waits_is_given_as_it_was_written(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        assert post.busy(START)
        assert list(post.waiting()) == ["Robin has spent a lot. (not tried yet)"]
        m = post.take(after(5), LEASE)
        assert m is not None
        assert m == Message(m.number, START, "Robin has spent a lot.", ALOUD, 1)

    def test_its_given_once_for_each_name(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        post.news(after(1), "money", "Robin has spent more.", INSISTS)
        m = post.take(after(2), LEASE)
        assert m is not None and m.words == "Robin has spent a lot."
        post.sent(m.number, after(3))
        post.news(after(4), "money", "Robin has spent a lot.", ALOUD)
        assert post.take(after(5), LEASE) is None and list(post.waiting()) == []

    def test_the_most_serious_goes_first_and_then_the_oldest(self, post: Post) -> None:
        for i, how in enumerate((QUIET, ALOUD, INSISTS, INSISTS, QUIET)):
            post.news(after(i), f"name {i}", f"{i}", how)
        got = [post.take(after(9), LEASE) for _ in range(5)]
        assert [m and m.words for m in got] == ["2", "3", "1", "0", "4"]
        assert len({m and m.number for m in got}) == 5

    def test_nobody_else_gets_it_until_the_lease_is_up(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        first = post.take(START, LEASE)
        assert post.take(after(LEASE - 1), LEASE) is None
        assert post.busy(after(1))  # somebody is sending it
        post.hurry()  # which isn't for one that's on its way
        assert post.take(after(1), LEASE) is None
        again = post.take(after(LEASE + 1), LEASE)
        assert first and again and again.number == first.number
        assert (first.tries, again.tries) == (1, 2)

    def test_one_that_was_sent_is_gone(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        m = post.take(START, LEASE)
        assert m
        post.sent(m.number, after(1))
        post.hurry()
        assert not post.busy(after(2)) and post.take(after(2 * LEASE), LEASE) is None
        assert list(post.waiting(everything=True)) == []

    def test_one_that_failed_waits_and_says_why(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        m = post.take(START, LEASE)
        assert m
        post.unsent(m.number, after(1), 30, Why.CUT)
        assert list(post.waiting()) == [f"Robin has spent a lot. ({Why.CUT})"]
        assert not post.busy(after(2)) and post.take(after(30), LEASE) is None
        assert post.busy(after(31))
        again = post.take(after(31), LEASE)
        assert again and again.tries == 2
        assert list(post.waiting()) == ["Robin has spent a lot. (not tried yet)"]

    def test_hurry_makes_every_one_that_failed_due(self, post: Post) -> None:
        for i in range(2):
            post.news(START, f"name {i}", f"{i}", ALOUD)
            m = post.take(START, LEASE)
            assert m
            post.unsent(m.number, START, 1000, Why.CUT)
        assert post.take(after(1), LEASE) is None
        post.hurry()
        got = [post.take(after(1), LEASE) for _ in range(3)]
        assert [m and m.words for m in got] == ["0", "1", None]
