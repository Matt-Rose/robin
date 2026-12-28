"""Lets `pytest -n auto`, which `pixi run test` uses, go by how busy the Mac is."""

from cores import workers


def pytest_xdist_auto_num_workers() -> int:
    return workers()
