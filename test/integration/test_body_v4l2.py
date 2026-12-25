"""The calls to Linux's cameras, on a real kernel, with the kernel's own test camera.

`pixi run try-card` runs it in its Linux machine. Anywhere else it's skipped: it wants
root, and `modprobe vivid`. That camera can't make JPEGs, so it's asked for YUYV, and it
stamps its pictures with a time that is still to come."""

import os
import time
from pathlib import Path

import pytest

from robin.body.v4l2 import Camera, Linux, sizes

DRIVER = Path("/sys/bus/platform/drivers/vivid")
if not (DRIVER / "vivid.0").exists():
    pytest.skip("only where Linux's test camera is", allow_module_level=True)

YUYV = int.from_bytes(b"YUYV", "little")
SIZE = (1280, 720)


def open_videos() -> list[str]:
    """Every camera that this program still holds, as a file or in memory."""
    files = [os.path.realpath(f) for f in Path("/proc/self/fd").iterdir()]
    maps = Path("/proc/self/maps").read_text().splitlines()
    return [x for x in files + maps if "/dev/video" in x]


def camera() -> str:
    linux = Linux()
    [path] = [p for p in linux.cameras() if SIZE in sizes(linux, p, YUYV)]
    return path


def test_pictures_come_and_closing_leaves_nothing_open() -> None:
    path = camera()
    for _ in range(3):
        c = Camera(Linux(), path, SIZE, focus=True, packed=YUYV)
        for _ in range(10):
            f = c.frame(1)
            assert f and len(f.jpeg) == SIZE[0] * SIZE[1] * 2
            assert abs(f.stamp - time.monotonic()) < 1
        assert open_videos()
        c.close()
        assert not open_videos()


def test_a_format_that_it_cannot_make_is_refused() -> None:
    path = camera()
    assert sizes(Linux(), path) == set()
    with pytest.raises(OSError, match="1280 x 720"):
        Camera(Linux(), path, SIZE)
    assert not open_videos()


def test_unplugging_it_is_noticed_at_once() -> None:
    path = camera()
    c = Camera(Linux(), path, SIZE, packed=YUYV)
    assert c.frame(1)
    (DRIVER / "unbind").write_text("vivid.0")
    try:
        began = time.monotonic()
        with pytest.raises(OSError):
            while time.monotonic() < began + 5:
                c.frame(0.02)
        assert time.monotonic() - began < 1
        c.close()
        assert path not in Linux().cameras()
    finally:
        (DRIVER / "bind").write_text("vivid.0")
    end = time.monotonic() + 5
    while path not in Linux().cameras() and time.monotonic() < end:
        time.sleep(0.05)
    assert sizes(Linux(), camera(), YUYV)
