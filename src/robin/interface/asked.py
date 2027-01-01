"""Pictures that his mind asked for. No others ever leave the interface."""

import asyncio
from collections.abc import Awaitable, Callable

from robin.between import NoStill, Still
from robin.body import wire
from robin.body.gate import Picture
from robin.body.mac import Connected

LONGEST = 8.0  # s that one may take

# What Still says of a picture, as it came and as the mind gets it: its number, how far
# his head was turned, and its size.
type Notes = Callable[[Picture, bytes], tuple[int, float | None, tuple[int, int]]]


class Stills:
    def __init__(
        self,
        shrink: Callable[[bytes, bool], Awaitable[bytes]],
        crashed: Callable[[BaseException], None],
    ) -> None:
        self._shrink, self._crashed = shrink, crashed
        self._asked: tuple[wire.Eye, asyncio.Future[Picture | str]] | None = None

    @property
    def busy(self) -> bool:
        return self._asked is not None

    async def take(
        self,
        body: Connected,
        left_eye: bool,
        to_read: bool,
        first: Callable[[], Awaitable[None]],  # turns his head, say
        notes: Notes,
    ) -> Still | NoStill:
        if self._asked is not None:
            return NoStill("he's taking another one")
        eye = wire.Eye.LEFT if left_eye else wire.Eye.RIGHT
        came: asyncio.Future[Picture | str] = asyncio.get_running_loop().create_future()
        self._asked = eye, came
        try:
            await first()
            if not came.done():
                body.say(wire.Still(eye))
            async with asyncio.timeout(LONGEST):
                got = await came
        except TimeoutError:
            return NoStill("it took too long")
        finally:
            self._asked = None
        if isinstance(got, str):
            return NoStill(got)
        try:
            small = await self._shrink(got.jpeg, to_read)
        except Exception as e:
            self._crashed(e)
            return NoStill("the picture was damaged")
        return Still(small, left_eye, *notes(got, small))

    def came(self, eye: str, what: Picture | str) -> None:
        """The picture, or why there's none."""
        if self._asked and self._asked[0] == eye and not self._asked[1].done():
            self._asked[1].set_result(what)

    def none(self, why: str) -> None:
        if self._asked:
            self.came(self._asked[0], why)
