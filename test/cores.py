"""How many tests to run at once. Several chats work on one Mac, each running its own,
so this takes half of the cores that nobody is using. It looks once, at the start."""

import psutil


def share(idle: float) -> int:
    return max(1, int(idle / 2))


def workers() -> int:
    cores = psutil.cpu_count() or 1
    idle = cores * (1 - psutil.cpu_percent(interval=2) / 100)
    print(f"{idle:.1f} of {cores} cores are idle, so {share(idle)} at once")
    return share(idle)
