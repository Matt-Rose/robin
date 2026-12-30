"""The tests' own clock."""

import asyncio
import time

import pytest
from clockwork import Stuck, run


def test_waiting_costs_nothing() -> None:
    async def f() -> float:
        await asyncio.sleep(3600)
        return asyncio.get_running_loop().time()

    began = time.monotonic()
    assert run(f()) == pytest.approx(3600)
    assert time.monotonic() - began < 60


def test_while_a_real_thread_is_busy_time_passes_as_it_does() -> None:
    """Otherwise he'd give up on it in a moment."""

    async def f() -> None:
        async def others() -> None:
            while True:
                await asyncio.sleep(0.01)

        busy = asyncio.create_task(others())
        async with asyncio.timeout(30):
            await asyncio.to_thread(time.sleep, 0.1)
        busy.cancel()
        began = asyncio.get_running_loop().time()
        await asyncio.sleep(3600)  # and then it jumps again
        assert asyncio.get_running_loop().time() - began == pytest.approx(3600)

    run(f())


def test_a_wait_for_nothing_is_an_error() -> None:
    async def f() -> None:
        await asyncio.Event().wait()

    with pytest.raises(Stuck):
        run(f())
