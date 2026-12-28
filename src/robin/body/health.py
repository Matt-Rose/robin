"""Is the Pi itself all right? Its heat, fan, supply and Wi-Fi, once a second.

    python -m robin.body.health     # on a Pi: each reading, and None if it can't be had

Too hot, he's slow. Too little voltage, and the Pi may restart. With weak Wi-Fi he
doesn't drive. Each looks like something else, so here each gets its name. Nothing here
switches him off: the Pi protects itself. Design: body/README.md, "Is the Pi all right?"
"""

import fcntl
import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from robin.body.symptoms import FAN, HEAT, SPEED, SUPPLY, WIFI, Found, Symptom

EVERY = 1.0  # s between readings. The kernel looks at the supply every 2
OLD = 5.0  # s, and a reading says nothing any more
HOT, LONG = 80.0, 10.0  # degrees C, for so many s
WARM = 55.0  # degrees C. The kernel starts the fan at 50
STARTS = 10.0  # s for the fan to turn, or to be found
WEAK = -75  # dBm. Guess
SLOW = 0.15  # s to the Mac and back. Guess
MINUTE = 60.0  # s of weak Wi-Fi

# The firmware's flags, for this moment
LOW, CAPPED, THROTTLED, TOO_HOT = 1 << 0, 1 << 1, 1 << 2, 1 << 3
_ASK, _FLAGS = 0xC0086400, 0x00030046  # its mailbox, and GET_THROTTLED
_MAIL = struct.Struct("<7I")  # length, code, tag, room, length, value, end
_ANSWERED = 0x80000000


@dataclass(frozen=True)
class Reading:
    """None is always: can't be told."""

    heat: float | None = None  # degrees C
    slowed: bool | None = None  # by the heat, and not by the supply
    cooling: int | None = None  # how fast the kernel wants the fan. 0: not at all
    fan: int | None = None  # turns a minute
    low: bool | None = None  # too little voltage, now or in the last 2 s
    signal: int | None = None  # dBm of the Wi-Fi


def flags(path: Path = Path("/dev/vcio")) -> int:
    """What the Pi's firmware says of its supply and its speed. It answers whoever is in
    the group `video`, as his program is for his eyes."""
    mail = bytearray(_MAIL.pack(_MAIL.size, 0, _FLAGS, 4, 0, 0, 0))
    with path.open("rb") as f:
        fcntl.ioctl(f, _ASK, mail)
    _, code, _, _, _, value, _ = _MAIL.unpack(mail)
    if code != _ANSWERED:
        raise OSError(f"the firmware answered {code:#x}")
    return value


class Linux:
    """`root` is where /proc and /sys are, and `ask` is flags(), for the tests."""

    def __init__(self, root: Path = Path("/"), ask: Callable[[], int] = flags) -> None:
        self._root, self._ask = root, ask

    def read(self) -> Reading:
        heat = self._number("sys/class/thermal/thermal_zone0/temp")
        alarm = self._number(self._sensor("rpi_volt"), "in0_lcrit_alarm")
        try:
            said = self._ask()
        except OSError:
            said = None
        low = [
            x for x in (alarm, None if said is None else said & LOW) if x is not None
        ]
        return Reading(
            None if heat is None else heat / 1000,
            None if said is None else _slowed(said),
            self._number(self._cooler(), "cur_state"),
            self._number(self._sensor("pwmfan"), "fan1_input"),
            any(low) if low else None,
            self._signal(),
        )

    def _number(self, *path: str | None) -> int | None:
        try:
            return int(self._root.joinpath(*(p or "none" for p in path)).read_text())
        except OSError, ValueError:
            return None

    def _named(self, folders: str, file: str, name: str) -> str | None:
        """Their numbers may differ after each start, so go by what they're called."""
        for path in sorted(self._root.glob(f"{folders}/{file}")):
            try:
                if path.read_text().strip() == name:
                    return str(path.parent.relative_to(self._root))
            except OSError:
                pass
        return None

    def _sensor(self, name: str) -> str | None:
        return self._named("sys/class/hwmon/hwmon*", "name", name)

    def _cooler(self) -> str | None:
        return self._named("sys/class/thermal/cooling_device*", "type", "pwm-fan")

    def _signal(self) -> int | None:
        try:
            lines = (self._root / "proc/net/wireless").read_text().splitlines()
            [words] = [x.split() for x in lines if x.strip().startswith("wlan0:")]
            level = int(float(words[3]))
        except OSError, ValueError, IndexError:
            return None
        return level if -120 < level < 0 else None  # -256 or 0: it has joined nothing


def _slowed(said: int) -> bool:
    """With too little voltage it slows down too, and then that's the fault."""
    return bool(said & (CAPPED | THROTTLED | TOO_HOT)) and not said & LOW


class Pi:
    """Reads in a thread: the firmware may take its time to answer."""

    def __init__(
        self,
        linux: Linux,
        clock: Callable[[], float] = time.monotonic,
        every: float = EVERY,
    ) -> None:
        self._linux, self._clock, self._every = linux, clock, every
        self._last = -OLD, Reading()
        self._over = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="health").start()

    def _run(self) -> None:
        self.look()
        while not self._over.wait(self._every):
            self.look()

    def look(self) -> None:
        reading = self._linux.read()
        self._last = self._clock(), reading

    def close(self) -> None:
        self._over.set()

    def read(self) -> Reading:
        at, reading = self._last
        return reading if self._clock() - at < OLD else Reading()


class Judge:
    """What's wrong, from the readings. Each is a part of its own, so that one that
    can't be had doesn't hide what another says."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._since: dict[Symptom, float] = {}  # when each last began to be so

    def look(self, r: Reading, trip: float | None, flat: bool, found: Found) -> None:
        """`trip`: s to the Mac and back. `flat`: is his battery low too?"""
        self._say(found, (HEAT, "", "too hot"), _over(r.heat, HOT), LONG)
        self._say(found, (SPEED, "", "slowed"), r.slowed)
        self._look_at_fan(r, found)
        for what, which in (("low", False), ("low, as is the battery", True)):
            bad = None if r.low is None else r.low and flat is which
            self._say(found, (SUPPLY, "", what), bad)
        weak = None if r.signal is None else r.signal <= WEAK
        if trip is not None and trip > SLOW:
            weak = True
        self._say(found, (WIFI, "", "weak"), weak, MINUTE)

    def _look_at_fan(self, r: Reading, found: Found) -> None:
        """One that needn't turn now may still be broken, so then nobody can tell."""
        warm = _over(r.heat, WARM)
        wanted = r.cooling > 0 if r.cooling is not None else warm
        gone = still = None
        if r.fan is None:
            gone = warm or None
        elif r.fan > 0:
            gone = still = False
        elif wanted:
            gone, still = False, True
        for what, bad in (("gone", gone), ("doesn't turn", still)):
            self._say(found, (FAN, "", what), bad, STARTS)
        if gone or still:  # so it isn't that nobody can tell
            found.unsure.discard(FAN)

    def _say(
        self, found: Found, x: Symptom, bad: bool | None, lasts: float = 0
    ) -> None:
        if bad is None:
            found.unsure.add(x[0])
        elif not bad:
            self._since.pop(x, None)
        elif self._clock() - self._since.setdefault(x, self._clock()) >= lasts:
            found.there.add(x)


def _over(x: float | None, most: float) -> bool | None:
    return None if x is None else x >= most


if __name__ == "__main__":
    print(Linux().read())
