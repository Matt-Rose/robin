"""Somebody who's new to him hears first what he is: that's what tells a child that he's
an AI being tried out. The program can't know who it is, so it goes by how he was
started."""

from collections.abc import Callable, Generator
from pathlib import Path

import pytest
from agent_sim import World, fails

from robin.agent.claude import Unreachable
from robin.agent.mind import NEW
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, instructions, load_prompts
from robin.between import Trouble


@pytest.fixture
def make(tmp_path: Path) -> Generator[Callable[..., World]]:
    worlds: list[World] = []

    def make(**how: object) -> World:
        worlds.append(World(tmp_path, **how))  # pyright: ignore[reportArgumentType]
        return worlds[-1]

    yield make
    for w in worlds:
        w.close()


def told(w: World) -> list[bool]:
    return [w.sent(i).get("new_to_you") == NEW for i in range(len(w.claude.asked))]


def test_he_is_told_until_they_have_heard_a_whole_answer(
    make: Callable[..., World],
) -> None:
    w = make(new=True)
    w.claude.judge = fails("rhubarb")
    w.claude.answers("Hello. ", "I like rhubarb. ", "I'm an AI.")
    w.claude.answers("Hello again. ", "I'm an AI.")
    w.claude.answers("Snails.")
    w.type("hi", "what?", "what do you like?")
    assert told(w) == [True, True, False]


def test_somebody_in_trouble_can_have_it_when_that_is_over(
    make: Callable[..., World],
) -> None:
    w = make(new=True)
    w.claude.troubled = ("hurts",)
    w.claude.answers("Go and tell a grown-up.")
    w.claude.answers("I'm glad.")
    w.type("my head hurts", "I told her")
    assert told(w) == [True, True]


@pytest.mark.parametrize(
    "look", [3.0, OSError("broke"), Unreachable(Trouble.NETWORK), "Perhaps."]
)
def test_while_nobody_knows_if_they_are_in_trouble_they_are_still_new(
    make: Callable[..., World], look: float | Exception | str
) -> None:
    # He may have helped first and left the hello out, whatever the look says or not.
    w = make(new=True)
    if isinstance(look, str):
        w.claude.look_says = look
    else:
        w.claude.each_look = [look]
    w.claude.answers("Go and tell a grown-up.")
    w.claude.answers("I'm glad.")
    began = w.loop.time()
    w.type("my head hurts")
    assert w.loop.time() - began < 1.5  # and he doesn't wait to find out
    w.type("I told her")
    assert told(w) == [True, True]


def test_a_late_look_that_said_no_lets_him_be_known_in_the_end(
    make: Callable[..., World],
) -> None:
    w = make(new=True)
    w.claude.each_look = [3.0]
    for _ in range(3):
        w.claude.answers("Hello.")
    w.type("hi")
    w.wait(5)
    w.type("what?", "and?")
    assert told(w) == [True, True, False]


def test_a_look_that_broke_isnt_forgotten(make: Callable[..., World]) -> None:
    w = make(new=True)
    w.claude.each_look = [OSError("broke")]
    for _ in range(3):
        w.claude.answers("Hello.")
    w.type("my head hurts", "hi", "what?")
    assert told(w) == [True, True, True]


def test_nobody_is_new_unless_whoever_started_him_says_so(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.answers("Hello.")
    w.type("hi")
    assert "new_to_you" not in w.sent()


def test_his_instructions_say_what_to_do_about_it() -> None:
    assert "`new_to_you`" in instructions(load_prompts(), load(STAND_IN))
