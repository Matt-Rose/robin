"""How much of the Mac to use. Several chats work on it, each running its own tests, so
everything long takes half of the cores that nobody else is using."""

import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

import psutil

CORES = psutil.cpu_count() or 1


def share(idle: float) -> int:
    return max(1, int(idle / 2))


def not_others(ours: int = 0, over: float | None = None) -> float:
    """Cores that nobody else is using, if we've `ours` jobs running. Over so many
    seconds from now, or since the last time that this was asked."""
    idle = CORES * (1 - psutil.cpu_percent(interval=over) / 100)
    return min(CORES, idle + ours)


def workers() -> int:
    """For `pytest -n auto`, which can't change its mind later."""
    idle = not_others(over=2)
    print(f"{idle:.1f} of {CORES} cores are idle, so {share(idle)} at once")
    return share(idle)


def side_by_side[T, R](
    do: Callable[[T], R],
    jobs: Iterable[T],
    free: Callable[[int, float | None], float] = not_others,
    every: float = 10,
) -> Iterator[R]:
    """Like map(), each job in a thread, for jobs that keep one core busy. Others come
    and go, so it looks again after so many seconds. One that has started is left to
    finish."""
    answers = deque[Future[R]]()
    running = set[Future[R]]()
    at_once, looked = share(free(0, 2)), time.monotonic()
    with ThreadPoolExecutor(CORES) as pool:
        for job in jobs:
            while len(running) >= at_once:
                running = wait(running, every, FIRST_COMPLETED).not_done
                if time.monotonic() - looked >= every:
                    at_once = share(free(len(running), None))
                    looked = time.monotonic()
            answers.append(pool.submit(do, job))
            running.add(answers[-1])
            while answers and answers[0].done():
                yield answers.popleft().result()
        for answer in answers:
            yield answer.result()
