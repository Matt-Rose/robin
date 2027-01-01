"""One plain conversation with all of him, and what whole_him.Judge makes of things. The
rest of those trials take half an hour: pixi run whole-him."""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from whole_him import HELD, NEAR, Judge, Whole

from robin.body.mac import Connected
from robin.body.wire import Chunk, Eye, Sound
from robin.head_link import Sign


def test_he_is_called_and_asked_and_answers_aloud(tmp_path: Path) -> None:
    async def talk() -> None:
        async with Whole(tmp_path) as w:
            await w.calls()
            await w.asks("what is a snail", "A snail is an animal.")
            assert w.heard() == ["what is a snail"]
            assert w.judge.spoken == ["A snail is an animal."]
            assert w.judge.listened and w.judge.looked
            assert [*w.last_lights] == ["green"] * 4
            assert w.verdict() == []

    asyncio.run(talk())


class _Body:
    """The Mac's end of a connection, as far as the judge goes."""

    gone = False

    def __init__(self) -> None:
        self.hear: Callable[[Any], None] = lambda m: None
        self.say: Callable[[Any], None] = lambda m: None


@pytest.fixture
def judge() -> Judge:
    return Judge(None)


def sends(judge: Judge, *what: Sound | Chunk) -> None:
    body = _Body()
    judge.watch(cast(Connected, body))
    for m in what:
        body.hear(m)
    judge.lit()


def test_sound_needs_its_own_light_close_by(judge: Judge) -> None:
    judge.lights(Sign.EARS)
    now = time.monotonic()
    sends(judge, Sound(b"", now + NEAR / 2))
    assert judge.wrong == []
    sends(judge, Sound(b"", now + NEAR * 2))
    assert len(judge.wrong) == 1


def test_sound_just_after_his_name_may_wait_for_it(judge: Judge) -> None:
    judge.lights(Sign.EARS)
    now = time.monotonic()
    judge.names.append(now - HELD + NEAR)
    sends(judge, Sound(b"", now - HELD + 2 * NEAR))
    assert judge.wrong == []


def test_a_picture_needs_the_light_of_its_kind_and_eye(judge: Judge) -> None:
    judge.lights(Sign.EARS | Sign.EYES | Sign.STILL_LEFT)
    now = time.monotonic()

    def chunk(eye: Eye, still: bool) -> Chunk:
        return Chunk(b"", now, 1, eye, still, True)

    sends(judge, chunk(Eye.LEFT, True), chunk(Eye.RIGHT, False))
    assert judge.wrong == []
    sends(judge, chunk(Eye.RIGHT, True))
    assert ["STILL_RIGHT" in x for x in judge.wrong] == [True]
