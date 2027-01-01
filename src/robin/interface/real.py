"""The real things behind his senses: the models, the clock, and a thread for each.

    parts = real_parts(called, HIS, log.crash)
    senses = HisSenses(parts, ...)

Everything else takes them from outside, so only what runs him for real needs this.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import cache
from typing import Any

from PIL import Image

from robin.between import Called
from robin.interface import faces_models, hearing_models, lens, voice_models
from robin.interface.faces import Look
from robin.interface.glance import Looking
from robin.interface.hearing import Hearing
from robin.interface.say import Apart
from robin.interface.senses import Parts, Sight
from robin.interface.stills import shrink
from robin.interface.voice import Choice


def thread(name: str) -> Apart:
    """One of its own, so that what's slow in it holds nothing else up."""
    pool = ThreadPoolExecutor(1, name)

    async def apart(what: Callable[[], Any]) -> Any:
        return await asyncio.get_running_loop().run_in_executor(pool, what)

    def do(what: Callable[[], Any]) -> Awaitable[Any]:
        return apart(what)

    return do


def real_parts(
    people: Sequence[Called],
    choice: Choice,
    crashed: Callable[[BaseException], None],
) -> Parts:
    names = [x.name for x in people]
    said = {x.name: x.sounds for x in people}
    return Parts(
        ears=lambda: Hearing(hearing_models.load(names), people),
        voice=lambda: voice_models.load_voice(choice, voice_models.load_sounds(said)),
        shrink=shrink,
        apart_ears=thread("ears"),
        apart_voice=thread("voice"),
        apart_eyes=thread("eyes"),
        clock=time.monotonic,
        now=lambda: datetime.now().astimezone(),
        crashed=crashed,
        sight=_sight(),
    )


@cache
def _knower() -> faces_models.Knower:
    """Only once somebody's face has to be known: it takes 260 MB and 2 s."""
    return faces_models.Knower(faces_models.FOLDER.expanduser() / "auraface.onnx")


def _knows(picture: Image.Image, face: faces_models.Found) -> Look:
    return _knower()(faces_models.straight(picture, face.spots))


def _sight() -> Sight | None:
    """None without its model, and then he only goes by ear."""
    model = faces_models.FOLDER.expanduser() / "yunet.onnx"
    knows = model.with_name("auraface.onnx").exists()
    if not model.exists():
        return None
    return Sight(
        load=lambda: Looking(faces_models.Finder(model), _knows if knows else None),
        apart=thread("sight"),
        lenses=lambda body: lens.load(lens.FOLDER.expanduser(), body),
    )
