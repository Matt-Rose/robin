"""Pictures that his mind asked for. No others ever leave the interface."""

import asyncio
from collections.abc import Awaitable, Callable

from robin.between import NoStill, Still
from robin.body import wire
from robin.body.mac import Connected

LONGEST = 8.0  # s that one may take


class Stills:
    def __init__(
        self,
        shrink: Callable[[bytes, bool], Awaitable[bytes]],
        crashed: Callable[[BaseException], None],
    ) -> None:
        self._shrink, self._crashed = shrink, crashed
        self._asked: tuple[wire.Eye, asyncio.Future[bytes | str]] | None = None

    async def take(
        self, body: Connected, left_eye: bool, to_read: bool
    ) -> Still | NoStill:
        if self._asked is not None:
            return NoStill("he's taking another one")
        eye = wire.Eye.LEFT if left_eye else wire.Eye.RIGHT
        came: asyncio.Future[bytes | str] = asyncio.get_running_loop().create_future()
        self._asked = eye, came
        body.say(wire.Still(eye))
        try:
            async with asyncio.timeout(LONGEST):
                got = await came
        except TimeoutError:
            return NoStill("it took too long")
        finally:
            self._asked = None
        if isinstance(got, str):
            return NoStill(got)
        try:
            small = await self._shrink(got, to_read)
        except Exception as e:
            self._crashed(e)
            return NoStill("the picture was damaged")
        return Still(small, left_eye)

    def came(self, eye: str, what: bytes | str) -> None:
        """The picture, or why there's none."""
        if self._asked and self._asked[0] == eye and not self._asked[1].done():
            self._asked[1].set_result(what)

    def none(self, why: str) -> None:
        if self._asked:
            self.came(self._asked[0], why)
