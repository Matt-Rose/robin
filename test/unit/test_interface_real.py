"""What runs him for real: a thread for each part, and a Mac that stays awake."""

import asyncio
import os
import threading
import time
from pathlib import Path

import pytest

from robin.interface.awake import COMMAND, awake
from robin.interface.real import thread


def test_each_part_has_one_thread_and_holds_up_nothing_else() -> None:
    async def f() -> None:
        ears, voice = thread("ears"), thread("voice")
        order: list[int] = []
        answered = threading.Event()

        def slow(n: int) -> str:
            assert answered.wait(20)  # until his voice has had its turn
            order.append(n)
            return threading.current_thread().name

        jobs = asyncio.gather(*(ears(lambda n=n: slow(n)) for n in range(5)))
        name = await voice(lambda: threading.current_thread().name)
        assert name.startswith("voice") and not order
        answered.set()
        assert len({*await jobs}) == 1
        assert order == [0, 1, 2, 3, 4]

    asyncio.run(f())


def test_what_goes_wrong_in_it_comes_back() -> None:
    async def f() -> None:
        with pytest.raises(ZeroDivisionError):
            await thread("ears")(lambda: 1 / 0)

    asyncio.run(f())


def test_the_mac_is_kept_awake_until_he_ends(tmp_path: Path) -> None:
    script = tmp_path / "caffeinate"
    script.write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/given\nexec sleep 60\n')
    script.chmod(0o755)
    with awake([str(script), *COMMAND[1:]]):
        given = tmp_path / "given"
        while not (given.exists() and given.read_text()):
            time.sleep(0.01)
        assert given.read_text().split() == ["-i", "-w", str(os.getpid())]
