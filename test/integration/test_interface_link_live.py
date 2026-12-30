"""Timing a real connection to the fake body, while it breaks and comes back. It needs
the simulated head, so it isn't among the interface's unit tests."""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fake_body import Fake, keys
from fake_cameras import LooseEyes
from fake_devices import LooseSoundCard, PretendSound
from fake_mac import NAME, Cable

from robin.body.mac import Mac
from robin.body.sound import MAC
from robin.interface import link as links
from robin.interface.link import FILE, LATE, Link, read
from robin.interface.measure_link import measure

START = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)


def test_over_a_real_connection_that_breaks_and_comes_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(links, "EVERY", 0.02)
    said: list[str] = []

    class Phone:
        pulled = blocked = False

        def __init__(self, port: int) -> None:
            self.port = port

    async def visit() -> None:
        mac_id, me = keys(tmp_path / "keys")
        sound, camera = LooseSoundCard(PretendSound(), MAC), LooseEyes()
        link = Link(NAME, tmp_path, asyncio.get_running_loop().time, lambda: START)
        async with Mac(mac_id, {NAME: me.certificate}, 0, "127.0.0.1") as mac:
            cable = Cable(mac.port)
            phone = Phone(await cable.start())
            fake = Fake(sound, camera, phone, me, mac_id.certificate)  # type: ignore[arg-type]

            async def live() -> None:
                while True:
                    fake.look()
                    fake.body.tick()
                    await asyncio.sleep(0.002)

            async def until(done: Callable[[], bool]) -> None:
                async with asyncio.timeout(20):
                    while not done():
                        await asyncio.sleep(0.01)

            living = asyncio.create_task(live())
            measuring = asyncio.create_task(measure(mac, link, said.append))
            try:
                await until(lambda: link.difference() is not None)
                await asyncio.sleep(0.3)
                cable.whole.clear()
                await until(lambda: any("ended" in x for x in said))
                cable.whole.set()
                await until(lambda: sum("He's here" in x for x in said) == 2)
                await asyncio.sleep(0.3)
            finally:
                measuring.cancel()
                await asyncio.gather(measuring, return_exceptions=True)
                living.cancel()
                cable.stop()
                fake.ears.close()
                camera.close()
                sound.close()

    asyncio.run(visit())
    [h] = read(tmp_path)[0]
    assert h.sent > 10 and h.lost > 0 and h.breaks == 1 and h.away
    assert h.middle is not None and h.middle < LATE
    assert json.loads((tmp_path / FILE).read_text())["body"] == NAME
