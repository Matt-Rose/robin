"""Each fault that the live fake body knows, by itself: he comes back from it."""

import time
from pathlib import Path

import pytest
from fake_body import LiveWheels
from fake_faults import FAULTS
from fake_room import Room

from robin.head_link import Sign


@pytest.mark.parametrize("name", FAULTS)
def test_he_comes_back_from(name: str, tmp_path: Path) -> None:
    room = Room(tmp_path / "keys", wheels=LiveWheels())

    def well() -> bool:
        told = [n for n in list(room.notes) if "wrong with him" in n]
        return bool(told) and told[-1].endswith("nothing")

    def awake() -> bool:
        return room.shows(Sign.EYES) and room.shows(Sign.EARS)

    try:
        room.until(well, 15)
        room.pressed.append(" ")
        room.until(awake)
        room.fake.faults.begin(name)
        time.sleep(3)
        room.fake.faults.end(name)
        room.until(lambda: well() and room.fake.body.gate.connected, 25)
        for _ in range(5):  # one call may come just as he connects
            if not awake():
                room.pressed.append(" ")
                time.sleep(2)
        assert awake(), room.fake.states()
    finally:
        room.close()
