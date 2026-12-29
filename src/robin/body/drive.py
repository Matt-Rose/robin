"""The program that drives him, on the Pi. Design: body/README.md, "Driving".

    python -m robin.body.drive /etc/robin

It alone has the safety controller's port. It's apart from the main program because
that one may stall for as long as the safety controller waits, and so it does nothing
slow. He moves only while both of these are fresh:

    a Drive from the Mac       from when the Mac last saw his wheels
    a Permit from the main     he's awake or out, his eyes are lit, his battery is
    program                    good, and an adult has allowed it

Each lasts LASTS. He slows down in time to be told 0 at its end, and is back at full
speed as soon as there's another. So a hiccup costs him a little speed, and no more.

Whether the wheels may turn is still the safety controller's to say, each time.
"""

import math
import signal
import sys
import termios
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

import serial

from robin.body.around import Sensors, fitted, real
from robin.body.reins import LASTS, NEWS, ORDERS, Post, Socket, orders, tell
from robin.body.shape import BRAKES, FASTEST, TRACK
from robin.body.wire import Arm, Around, Clear, Devices, Drive, Health, Message, Permit
from robin.safety_link import Port, Protocol, Report, State

# s. The safety controller stops him after 0.2 without a word. Not 0.02: the gyro sends
# every 0.01 and the lidar every 0.008, and in step with them this could always hear
# them late by the same. Now some are heard at once, which tells when all were sent.
TICK = 0.019
LATE = 1.0  # s. An Arm or a Clear may be this old: neither moves him
GRACE = 1.0  # s without one, and the motors lose their power too
IDLE = 20.0  # s without moving, likewise
TRIES = 2.0  # s for a Clear to work. The relay has to be seen to open first
REOPEN = 0.5  # s between tries to find the port
BEAT = 0.2  # s. The main program hears from here at least this often
HELD_UP = 0.06  # s between two rounds of this program: too many...
SPARE = 0.08  # ...and he can still slow down gently, if he's no later than this
MOST, SPIN = 2000.0, 20.0  # mm/s and rad/s. Only to keep nonsense out of the sums

NONE = Devices("", "", False)
REPORTS = {
    None: Report.UNKNOWN,
    Health.OK: Report.OK,
    Health.TROUBLE: Report.TROUBLE,
    Health.DOWN: Report.DOWN,
}


class Driver:
    """What to tell the safety controller next. No ports, no files."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self.pico = Protocol(clock)
        self._permit = self._permitted = -math.inf  # until when, and when last
        self._speeds = 0.0, 0.0
        self._until = -math.inf  # when they're too old
        self._armed_until = -math.inf
        self._clear = 0, -math.inf  # which stop, and until when it's tried
        self._boot = 0, -math.inf  # the Pico's, and since when
        self._ordered_at = clock()
        self._told = 0.0  # how fast he was last told to go
        self._look_until = self._allowed_at = -math.inf

    @property
    def looks(self) -> bool:
        """May the lidar turn? While he may drive, so with his eyes lit, and until he
        has stood still for IDLE. A stop doesn't end it: he still has to know where he
        is."""
        now = self._clock()
        return now < self._look_until and now - self._allowed_at <= GRACE

    def lost(self) -> None:
        """The port has gone. What was true of the Pico may not be, next time."""
        self.pico = Protocol(self._clock)
        self._clear = 0, -math.inf

    def feed(self, data: bytes) -> None:
        """What the Pico said."""
        self.pico.feed(data)
        s = self.pico.status
        if s and s.boot != self._boot[0]:
            # It has restarted, and counts its stops from the beginning again.
            self._boot = s.boot, self._clock()
            self._clear = 0, -math.inf

    def _forget(self) -> None:
        self._until = self._armed_until = -math.inf

    def _clears(self, stop: int) -> bool:
        """May this stop be cleared now? As Link.clear() has it, but for overruling,
        which isn't offered: it can drive him over a real edge."""
        s = self.pico.status
        return s is not None and stop == s.stop_id and not s.blocking

    def hear(self, m: Message) -> None:
        now = self._clock()
        match m:
            case Permit():
                self._permit = min(m.until, now + LASTS)
                if m.until:
                    self._allowed_at = now
                else:
                    self._look_until = -math.inf
                self.pico.report(
                    wifi=REPORTS[m.wifi], mac=REPORTS[m.mac], claude=REPORTS[m.claude]
                )
            case Clear():
                late = not 0 <= now - m.seen <= LATE or m.seen < self._boot[1]
                if not late and self._clears(m.stop):
                    self._clear = m.stop, now + TRIES
            case Arm() | Drive():
                if not 0 <= now - m.seen <= LATE or now >= self._permit:
                    return
                if isinstance(m, Drive):
                    speed = max(-MOST, min(MOST, m.speed))
                    turn = max(-SPIN, min(SPIN, m.turn)) * TRACK / 2
                    self._speeds = speed - turn, speed + turn
                    self._until = m.seen + LASTS
                if isinstance(m, Arm) or m.speed or m.turn:
                    self._armed_until = self._look_until = now + IDLE
            case _:
                pass

    def order(self) -> bytes:
        now, s = self._clock(), self.pico.status
        self.pico.tell_ahead = self.looks  # what's in front of him, as the lidar turns
        held_up, self._ordered_at = now - self._ordered_at > HELD_UP, now
        told, self._told = self._told, 0.0
        if s is None or s.state is State.STOPPED:
            self._forget()  # nothing asked before it's cleared counts afterwards
            stop, until = self._clear
            ready = now < until and self._clears(stop)
            return self.pico.command(enable=False, ack=stop if ready else 0)
        self._clear = 0, -math.inf
        if now < self._permit:
            self._permitted = now
        elif now - self._permitted > GRACE:
            self._armed_until = -math.inf
        left = right = 0
        left_over = min(self._until, self._permit) - now
        if held_up and told > BRAKES * (left_over + SPARE):
            self._forget()  # too late to slow down gently. Without power he brakes hard
        # Until RUN they have to be 0: it never starts on a speed from before.
        if left_over > 0 and s.state is State.RUN:
            fastest = max(map(abs, self._speeds))
            share = min(BRAKES * left_over / fastest, 1) if fastest else 0
            left, right = (round(share * v) for v in self._speeds)
            self._told = min(share * fastest, FASTEST)
        return self.pico.command(left, right, enable=now < self._armed_until)


class Program:
    def __init__(
        self,
        find: Callable[[], Port],
        post: Post,
        clock: Callable[[], float],
        sensors: Sensors | None = None,
    ) -> None:
        self._find, self._post, self._clock = find, post, clock
        self._sensors = sensors
        self._devices: Devices | None = None  # the last that was told
        self._driver = Driver(clock)
        self._port: Port | None = None
        self._open_at = self._told_at = -math.inf

    def tick(self) -> None:
        now, said = self._clock(), b""
        try:
            if self._port is None and now >= self._open_at:
                self._open_at = now + REOPEN
                self._port = self._find()
            if self._port:
                said = self._port.read(4096)
                self._driver.feed(said)
        except OSError, ValueError:  # it's gone, or says what this has never heard of
            self._drop()
        for m in orders(self._post):
            self._driver.hear(m)
        order = self._driver.order()
        try:
            if self._port:
                self._port.write(order)
        except OSError:
            self._drop()
        # Only now: his wheels wait for nothing.
        around: list[Around | Devices] = []
        devices = NONE
        if self._sensors:
            around += self._sensors.tick(self._driver.looks)
            devices = self._sensors.devices
        if (beat := now >= self._told_at + BEAT) or devices != self._devices:
            around.append(devices)
            self._devices = devices
        if said or around or beat:
            tell(self._post, now, said, around)
        if beat:
            self._told_at = now

    def _drop(self) -> None:
        self._port = None
        self._driver.lost()


def find(path: str) -> Port:
    """Fails if another program has it: two could both give orders to his wheels."""
    try:
        return serial.Serial(
            path, 115200, timeout=0, write_timeout=0.05, exclusive=True
        )
    except termios.error as e:  # pulled out just as it was opened
        raise OSError(*e.args) from e


def run(program: Program, going: Callable[[], bool]) -> None:
    due = time.monotonic()
    while going():
        program.tick()
        due = max(due + TICK, time.monotonic() - TICK)
        time.sleep(max(due - time.monotonic(), 0))


def main(folder: Path, going: Callable[[], bool]) -> None:
    settings = tomllib.loads((folder / "robin.toml").read_text())
    path = settings.get("safety", "/dev/ttyACM0")
    post = Socket(ORDERS, NEWS)
    print("driving program, started", flush=True)
    sensors = real(fitted(folder / "robin.toml"), time.monotonic)
    run(Program(lambda: find(path), post, time.monotonic, sensors), going)


if __name__ == "__main__":
    stopping: list[int] = []
    signal.signal(signal.SIGTERM, lambda number, _: stopping.append(number))
    main(Path(sys.argv[1]), lambda: not stopping)
