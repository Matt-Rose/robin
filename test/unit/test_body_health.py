"""Is the Pi itself all right? From files such as the kernel's to what he says."""

import fcntl
import struct
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from body_sim import WELL, World

from robin.body.faults import CANNOT, SEEN, Faults, Sure, Wrong
from robin.body.health import (
    CAPPED,
    HOT,
    LONG,
    LOW,
    MINUTE,
    OLD,
    SLOW,
    STARTS,
    THROTTLED,
    WARM,
    WEAK,
    Linux,
    Pi,
    Reading,
    flags,
)
from robin.body.symptoms import (
    FAN,
    HEAT,
    LASTS,
    MENDED,
    SPEED,
    STARTING,
    SUPPLY,
    WIFI,
)
from robin.body.wire import Trouble

WIRELESS = """Inter-| sta-|   Quality        |   Discarded packets
 face | tus | link level noise |  nwid  crypt   frag  retry   misc |
 wlan0: 0000   54.  {}.  -256        0      0      0      0      0        0
"""

# ---- what the kernel says ----


class Kernel:
    """A pretend Linux: a folder with the files that a Pi 5 has, and its firmware."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.said: int | None = 0
        self.put("sys/class/thermal/thermal_zone0/temp", "51234")
        self.put("sys/class/thermal/cooling_device0/type", "cpufreq-cpu0")
        self.put("sys/class/thermal/cooling_device0/cur_state", "9")
        self.put("sys/class/thermal/cooling_device1/type", "pwm-fan")
        self.put("sys/class/thermal/cooling_device1/cur_state", "1")
        self.put("sys/class/hwmon/hwmon0/name", "cpu_thermal")
        self.put("sys/class/hwmon/hwmon1/name", "rpi_volt")
        self.put("sys/class/hwmon/hwmon1/in0_lcrit_alarm", "0")
        self.put("sys/class/hwmon/hwmon2/name", "pwmfan")
        self.put("sys/class/hwmon/hwmon2/fan1_input", "2976")
        self.put("proc/net/wireless", WIRELESS.format(-56))

    def put(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(f"{text}\n")

    def ask(self) -> int:
        if self.said is None:
            raise OSError("not allowed")
        return self.said

    def read(self) -> Reading:
        return Linux(self.root, self.ask).read()


@pytest.fixture
def kernel(tmp_path: Path) -> Kernel:
    return Kernel(tmp_path)


def test_each_reading(kernel: Kernel) -> None:
    assert kernel.read() == Reading(51.234, False, 1, 2976, False, -56)


def test_whatever_cant_be_read_is_unknown_and_never_good(tmp_path: Path) -> None:
    kernel = Kernel(tmp_path)
    kernel.said = None
    kernel.root = tmp_path / "nowhere"
    assert kernel.read() == Reading()


@pytest.mark.parametrize("text", [None, WIRELESS.format(-256), WIRELESS.format(0), ""])
def test_wifi_that_has_joined_nothing_has_no_signal(
    text: str | None, kernel: Kernel
) -> None:
    if text is None:
        (kernel.root / "proc/net/wireless").unlink()
    else:
        kernel.put("proc/net/wireless", text)
    assert kernel.read().signal is None


@pytest.mark.parametrize(
    ("said", "slowed", "low"),
    [
        (0, False, False),
        (THROTTLED, True, False),
        (CAPPED, True, False),
        (1 << 18, False, False),  # it was, at some time since the start
        (LOW, False, True),
        (LOW | CAPPED | THROTTLED, False, True),  # slow, but not from the heat
    ],
)
def test_the_firmwares_flags(
    said: int, slowed: bool, low: bool, kernel: Kernel
) -> None:
    kernel.said = said
    found = kernel.read()
    assert (found.slowed, found.low) == (slowed, low)


def test_either_way_of_seeing_a_low_supply_is_enough(kernel: Kernel) -> None:
    kernel.put("sys/class/hwmon/hwmon1/in0_lcrit_alarm", "1")
    assert kernel.read().low
    kernel.said = None
    found = kernel.read()
    assert found.low and found.slowed is None


def test_how_the_firmware_is_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[int, tuple[int, ...]]] = []
    answer = [0x80000000, 5]

    def ioctl(file: Any, number: int, mail: bytearray) -> int:
        words = list(struct.unpack("<7I", mail))
        asked.append((number, tuple(words)))
        words[1], words[5] = answer
        mail[:] = struct.pack("<7I", *words)
        return 0

    monkeypatch.setattr(fcntl, "ioctl", ioctl)
    path = tmp_path / "vcio"
    path.touch()
    assert flags(path) == 5
    # The value that goes in says which old flags to forget: none
    assert asked == [(0xC0086400, (28, 0, 0x30046, 4, 0, 0, 0))]
    answer[0] = 0x80000001
    with pytest.raises(OSError, match="0x80000001"):
        flags(path)


def test_an_old_reading_says_nothing(kernel: Kernel) -> None:
    now = [100.0]
    pi = Pi(Linux(kernel.root, kernel.ask), lambda: now[0])
    assert pi.read() == Reading(), "before the first"
    pi.look()
    now[0] += OLD - 0.1
    assert pi.read().signal == -56
    now[0] += 0.2
    assert pi.read() == Reading()


def test_it_goes_on_reading_by_itself(kernel: Kernel) -> None:
    pi = Pi(Linux(kernel.root, kernel.ask), every=0.01)
    pi.start()

    def until(signal: int) -> None:
        end = time.monotonic() + 5
        while pi.read().signal != signal:
            assert time.monotonic() < end
            time.sleep(0.005)

    until(-56)
    kernel.put("proc/net/wireless", WIRELESS.format(-80))
    until(-80)
    pi.close()


# ---- what's wrong ----


class House:
    """A body whose Pi says what it's told to, and the Mac's memory of it."""

    def __init__(self, folder: Path, start: float = STARTING + LASTS + 0.2) -> None:
        self.w = World()
        self.faults = Faults(folder / "faults.json", self.w.clock)
        self._heard = 0
        self.run(start)

    def run(self, seconds: float) -> None:
        self.w.run(round(1000 * seconds))
        told = self.w.got(Trouble)
        for m in told[self._heard :]:
            self.faults.hear("r", m)
        self._heard = len(told)

    @property
    def wrong(self) -> list[Wrong]:
        return self.faults.wrong("r")


@pytest.fixture
def house(tmp_path: Path) -> House:
    return House(tmp_path)


OVER = MENDED + 0.3

EACH: list[tuple[Reading, float, str, str, Sure]] = [
    (replace(WELL, heat=80.0), 10.0, HEAT, "too hot", Sure.BROKEN),
    (replace(WELL, slowed=True), 0, SPEED, "slowed", Sure.BROKEN),
    (replace(WELL, fan=0), STARTS, FAN, "doesn't turn", Sure.BROKEN),
    (replace(WELL, heat=WARM, fan=None), STARTS, FAN, "gone", Sure.BROKEN),
    (replace(WELL, low=True), 0, SUPPLY, "low", Sure.BROKEN),
    (replace(WELL, signal=WEAK), MINUTE, WIFI, "weak", Sure.SUSPECTED),
]


@pytest.mark.parametrize(("bad", "after", "part", "what", "sure"), EACH)
def test_each_fault_is_found_named_and_ended(
    bad: Reading, after: float, part: str, what: str, sure: Sure, house: House
) -> None:
    assert house.wrong == []
    house.w.pi = bad
    house.run(after + LASTS - 0.3)
    assert house.wrong == []
    house.run(0.6)
    [found] = house.wrong
    assert (found.part, found.seen, found.sure) == (part, SEEN[what], sure)
    assert found.cannot == CANNOT.get(part, "")
    house.w.pi = WELL
    house.run(OVER)
    assert house.wrong == []


@pytest.mark.parametrize(("bad", "after", "part", "what", "sure"), EACH)
def test_a_missing_reading_is_never_taken_for_a_good_one(
    bad: Reading, after: float, part: str, what: str, sure: Sure, house: House
) -> None:
    house.w.pi = bad
    house.run(after + LASTS + 0.3)
    house.w.pi = Reading()
    house.run(2 * OVER)
    assert [x.part for x in house.wrong] == [part], "it's as it was last known"
    house.w.pi = WELL
    house.run(OVER)
    assert house.wrong == []


def test_one_missing_reading_hides_none_of_the_others(house: House) -> None:
    house.w.pi = Reading(heat=HOT + 5)
    house.run(LONG + LASTS + 0.3)
    assert {x.part for x in house.wrong} == {HEAT, FAN}
    house.w.pi = replace(Reading(), low=True)
    house.run(LASTS + 0.3)
    assert {x.part for x in house.wrong} == {HEAT, FAN, SUPPLY}


def test_a_dip_shorter_than_two_looks_of_the_kernel_is_still_told(house: House) -> None:
    """The kernel's flag stays for 2 s, and here it's read once a second."""
    house.w.pi = replace(WELL, low=True)
    house.run(2)
    house.w.pi = WELL
    house.run(0.5)
    assert [x.part for x in house.wrong] == [SUPPLY]


def test_a_fan_that_neednt_turn_says_nothing(house: House) -> None:
    cool = replace(WELL, heat=45, cooling=0, fan=0)
    house.w.pi = cool
    house.run(STARTS + OVER)
    assert house.wrong == []
    house.w.pi = replace(WELL, fan=0)
    house.run(STARTS + LASTS + 0.3)
    house.w.pi = cool
    house.run(2 * OVER)
    assert [x.part for x in house.wrong] == [FAN], "it isn't mended by cooling down"


def test_a_pi_without_a_fan_isnt_told_off_while_its_cool(house: House) -> None:
    house.w.pi = Reading(WARM - 1, False, None, None, False, -50)
    house.run(STARTS + OVER)
    assert house.wrong == []


def test_a_tired_battery_and_a_bad_lead_are_told_apart(tmp_path: Path) -> None:
    from safety_sim import Robot

    pico = Robot()
    w = World(pico=pico)
    faults = Faults(tmp_path / "faults.json", w.clock)

    def seen(ms: int) -> list[str]:
        w.run(ms)
        faults.hear("r", w.got(Trouble)[-1])
        return [x.seen for x in faults.wrong("r") if x.part == SUPPLY]

    w.run(16_500)
    w.pi = replace(WELL, low=True)
    assert seen(2000) == [SEEN["low"]]
    pico.set("battery_mv", 12_000)
    assert seen(20_000) == [SEEN["low, as is the battery"]]


def test_slow_answers_are_weak_wifi_whatever_the_signal(house: House) -> None:
    house.w.net.delay = round(1000 * SLOW / 2) + 5
    house.run(MINUTE + LASTS + 1)
    assert [x.part for x in house.wrong] == [WIFI]


def test_wifi_that_comes_and_goes_still_counts_as_weak(house: House) -> None:
    for _ in range(7):
        house.w.pi = replace(WELL, signal=WEAK - 5)
        house.run(5)
        house.w.pi = replace(WELL, signal=None)
        house.run(5)
    house.w.pi = replace(WELL, signal=WEAK - 5)
    house.run(LASTS + 0.3)
    assert [x.part for x in house.wrong] == [WIFI]


def test_nothing_here_puts_him_to_sleep(house: House) -> None:
    house.w.wake()
    house.w.pi = Reading(99, True, 4, 0, True, -99)
    house.run(5)
    assert house.w.body.attention.state.value == 2 and house.w.wrong == []


def test_a_mac_has_none_of_this(tmp_path: Path) -> None:
    house = House(tmp_path)
    house.w.body._health = None  # type: ignore[reportPrivateUsage]
    house.w.pi = replace(WELL, low=True, slowed=True)
    house.run(5)
    assert house.wrong == []


def test_microphones_without_their_ribbon(house: House) -> None:
    house.w.microphones.flat = True
    house.run(LASTS + 0.3)
    [found] = house.wrong
    assert found.seen == SEEN["flat"] and "still speak" in found.cannot
    deaf = house.w.body._shown  # type: ignore[reportPrivateUsage]
    assert deaf is not None and deaf.name == "DEAF"
    house.w.microphones.here = False
    house.run(OVER)
    assert {x.part for x in house.wrong} == {"microphones", "microphones' ribbon"}
    house.w.microphones.here, house.w.microphones.flat = True, False
    house.run(OVER)
    assert house.wrong == []
