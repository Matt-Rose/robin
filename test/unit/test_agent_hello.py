"""Somebody who's new to him hears first what he is: that's what tells a child that he's
an AI being tried out. The program can't know who it is, so it goes by how he was
started."""

from collections.abc import Callable, Generator
from pathlib import Path

import pytest
from agent_sim import World, fails

from robin.agent.mind import NEW
from robin.agent.private import load
from robin.agent.prompts import STAND_IN, instructions, load_prompts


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


def test_nobody_is_new_unless_whoever_started_him_says_so(
    make: Callable[..., World],
) -> None:
    w = make()
    w.claude.answers("Hello.")
    w.type("hi")
    assert "new_to_you" not in w.sent()


def test_his_instructions_say_what_to_do_about_it() -> None:
    assert "`new_to_you`" in instructions(load_prompts(), load(STAND_IN))
