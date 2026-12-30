"""Where is his Wi-Fi good enough? The tool, against the fake body with a bad network,
in real time, and its sums."""

import asyncio
import json
import random
from collections import deque
from collections.abc import Callable
from pathlib import Path

import pytest
from fake_body import Fake, keys
from fake_cameras import LooseEyes
from fake_devices import LooseSoundCard, PretendSound
from fake_mac import NAME, Cable

from robin.body import wifi
from robin.body.mac import Mac
from robin.body.sound import MAC
from robin.body.wifi import FEW, LATE, TRIPS, Meter, Place, private, walk
from robin.body.wire import Channel, Ping, Pong

type Hold = Callable[[], float]  # s that the next part is held up


class Air(Cable):
    """A cable with the faults of Wi-Fi: what's lost is sent again, so it's late, and
    everything behind it waits."""

    def __init__(self, to: int, hold: Hold) -> None:
        super().__init__(to)
        self.hold = hold

    async def _pass_on(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        waiting: asyncio.Queue[tuple[float, bytes]] = asyncio.Queue()
        now = asyncio.get_running_loop().time

        async def read() -> None:
            due = 0.0
            while data := await r.read(1 << 16):
                due = max(due, now() + self.hold())
                waiting.put_nowait((due, data))
            raise ConnectionResetError("one end has gone")

        async def write() -> None:
            while True:
                due, data = await waiting.get()
                await asyncio.sleep(max(due - now(), 0))
                await self.whole.wait()
                w.write(data)
                await w.drain()

        async with asyncio.TaskGroup() as both:
            both.create_task(read())
            both.create_task(write())


class Phone:
    """Instead of fake_mac's MacSide: only the port to call."""

    pulled = blocked = False

    def __init__(self, port: int) -> None:
        self.port = port


async def visit(
    folder: Path, hold: Hold, names: list[str], cut: float | None = None
) -> tuple[list[Place], list[str]]:
    """`cut`: s after the first name that the network goes, for longer than he waits."""
    mac_id, me = keys(folder / "keys")
    said: list[str] = []
    left = deque(names)
    sound, camera = LooseSoundCard(PretendSound(), MAC), LooseEyes()
    async with Mac(mac_id, {NAME: me.certificate}, 0, "127.0.0.1") as mac:
        air = Air(mac.port, hold)
        phone = Phone(await air.start())
        fake = Fake(sound, camera, phone, me, mac_id.certificate)  # type: ignore[arg-type]

        async def live() -> None:
            while True:
                fake.look()
                fake.body.tick()
                await asyncio.sleep(0.002)

        async def ask() -> str:
            if cut and len(left) == len(names):
                asyncio.get_running_loop().call_later(cut, air.whole.clear)
                asyncio.get_running_loop().call_later(cut + 3, air.whole.set)
            return left.popleft() if left else ""

        try:
            async with asyncio.TaskGroup() as both:  # an error in either ends the other
                living = both.create_task(live())
                found = await walk(mac, ask, said.append, folder / "wifi.jsonl")
                living.cancel()
        finally:
            air.stop()
            fake.ears.close()
            camera.close()
            sound.close()
    return found, said


@pytest.fixture(autouse=True)
def quicker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wifi, "EVERY", 0.01)
    monkeypatch.setattr(wifi, "GIVE_UP", 1.0)


def test_good_wifi(tmp_path: Path) -> None:
    [a, b], said = asyncio.run(
        visit(tmp_path, lambda: 0.005, ["the moon", "a cave", ""])
    )
    assert a.drive and b.drive and (a.name, b.name) == ("the moon", "a cave")
    assert a.slowest is not None and 0.01 < a.slowest < LATE and a.late == 0
    assert a.mbit > 5 and a.signal is None and not a.gone
    assert "the moon: drive here: yes" in "\n".join(said)
    lines = (tmp_path / "wifi.jsonl").read_text().splitlines()
    assert [json.loads(x)["name"] for x in lines] == ["the moon", "a cave"]
    assert json.loads(lines[0])["drive"] is True


def test_wifi_that_loses_a_little_too_often(tmp_path: Path) -> None:
    """Its usual answer is quick. The slow ones are what he'd feel."""
    r = random.Random(1)

    def hold() -> float:
        return 0.3 if r.random() < 0.05 else 0.005

    [a], said = asyncio.run(visit(tmp_path, hold, ["a cave"]))
    assert not a.drive and a.late > FEW
    assert a.slowest is not None and a.slowest > 0.3
    assert "drive here: NO" in "\n".join(said)


def test_a_connection_that_breaks_is_no_place_to_drive(tmp_path: Path) -> None:
    names = ["a cave", "the moon"]
    [a, b], said = asyncio.run(visit(tmp_path, lambda: 0.002, names, cut=0.5))
    assert not a.drive and a.gone and "The connection broke" in "\n".join(said)
    assert b.drive, "and it goes on once he has called again"


def place(late: int = 0, mbit: float = 25, gone: str = "") -> Place:
    return Place("a cave", -60, 0.1, late, mbit, gone)


def test_the_slowest_answers_decide() -> None:
    assert place(FEW).drive and not place(FEW + 1).drive
    assert FEW == 0.03 * TRIPS, "more than a few in a hundred"
    assert not place(gone="it hung up").drive
    assert place(mbit=1).drive, "little video isn't a reason not to"


@pytest.mark.parametrize(("lost", "drive"), [(FEW, True), (FEW + 1, False)])
def test_an_answer_that_never_came_is_late(lost: int, drive: bool) -> None:
    now = 0.0

    class Forgetful:
        gone = ""

        def ping(self, m: Ping, channel: Channel) -> None:
            if m.number > lost:
                meter.hear(Pong(m.number, 0, -70 - (m.number == 50)))

    async def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    meter = Meter(Forgetful(), lambda: now)  # type: ignore[arg-type]
    found = asyncio.run(meter.measure("a cave", sleep))
    assert (found.late, found.slowest, found.drive) == (lost, None, drive)
    assert found.signal == -71, "the weakest"


def test_how_much_video_fits() -> None:
    assert [place(mbit=x).pictures for x in (90, 25, 12.6, 1)] == [10, 10, 5, 0]


def test_the_names_of_rooms_never_go_in_this_repository(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="never go in this repository"):
        private(wifi.ROOT / "rooms")
    assert private(tmp_path / "rooms").is_dir()
