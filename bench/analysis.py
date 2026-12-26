"""Turns a recording into times and speeds. No hardware, so it's easy to test."""

import math
from dataclasses import dataclass
from statistics import linear_regression, median

from bench import BenchError
from bench.pico import Kind, Recording

FRAME = 10  # bytes, both ways on the motors' line
BYTE = 10 / 115200  # s


@dataclass(frozen=True)
class Frame:
    start: float
    data: bytes

    @property
    def end(self) -> float:
        return self.start + FRAME * BYTE

    @property
    def motor(self) -> int:
        return self.data[0]

    @property
    def rpm(self) -> int:
        """Of a reply."""
        return int.from_bytes(self.data[4:6], "big", signed=True)

    @property
    def is_brake(self) -> bool:
        return self.data[1] == 0x64 and self.data[7] == 0xFF


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = crc >> 1 ^ 0x8C if crc & 1 else crc >> 1
    return crc


def frames(recording: Recording, kind: Kind) -> list[Frame]:
    """Whole messages, found by their checksum."""
    line = [(t, v) for t, k, v in recording.events if k == kind]
    found: list[Frame] = []
    i = 0
    while i + FRAME <= len(line):
        data = bytes(v for _, v in line[i : i + FRAME])
        if line[i + FRAME - 1][0] - line[i][0] < 2 * FRAME * BYTE and (
            crc8(data[:-1]) == data[-1]
        ):
            found.append(Frame(line[i][0], data))
            i += FRAME
        else:
            i += 1
    return found


def pulses(recording: Recording) -> list[float]:
    return [t for t, kind, _ in recording.events if kind == Kind.PULSE]


def levels(recording: Recording, channel: int) -> list[tuple[float, int]]:
    return [(t, three[channel]) for t, three in recording.samples]


def falls_below(
    recording: Recording, channel: int, counts: float, after: float
) -> float | None:
    """How long after that moment. None if it never does."""
    line = levels(recording, channel)
    return next((t - after for t, v in line if t > after and v < counts), None)


@dataclass(frozen=True)
class Opening:
    at: float
    falls: float  # as a fraction of the level, each second


def contact_opens(recording: Recording, after: float) -> Opening:
    """When the relay's contact opens, from the motors' supply.

    With nothing drawing on it, the supply may take a second to fall. So this fits a
    line to the first tenth of the fall, and follows it back up to the level before."""
    line = levels(recording, 0)
    level = median(v for t, v in line if after - 0.02 <= t <= after)
    low = next((t for t, v in line if t > after and v < 0.9 * level), None)
    if low is None:
        raise BenchError("the relay never opened")
    high = max(t for t, v in line if after <= t < low and v > 0.98 * level)
    fall = [(t, v) for t, v in line if high < t <= low]
    if len(fall) < 5:
        return Opening(high, math.inf)
    slope, start = linear_regression([t for t, _ in fall], [v for _, v in fall])
    return Opening((level - start) / slope, -slope / level)


def contact_closes(recording: Recording) -> float:
    """When the relay's contact closes for good.

    Arming closes it once as a test, lets it go until the motors' supply has dropped by
    about a volt, and then pulses to hold it. So this is the rise after that dip."""
    edges = pulses(recording)
    starts = [
        b for a, b in zip([-math.inf, *edges], edges, strict=False) if b - a > 0.02
    ]
    if not starts or edges[-1] - starts[-1] < 0.1:
        raise BenchError("the relay was never held closed")
    line = [(t, v) for t, v in levels(recording, 0) if t >= starts[-1]]
    level = median(v for _, v in line[-200:])
    low = min(v for _, v in line)
    if level - low < 40:  # counts, about a quarter of a volt
        raise BenchError("the relay didn't open and close")
    return next(t for t, v in line if v > (low + level) / 2)


def time_constant(recording: Recording) -> float:
    """Of a capacitor discharging on channel 0, from 80% to 20% of where it started."""
    line = levels(recording, 0)
    full = median(v for _, v in line[:50])
    fall = [(t, v) for t, v in line if 0.2 * full < v < 0.8 * full]
    if len(fall) < 50:
        raise BenchError("nothing discharged")
    slope, _ = linear_regression([t for t, _ in fall], [math.log(v) for _, v in fall])
    return -1 / slope


@dataclass(frozen=True)
class Braking:
    delay: float  # s, from the end of the brake frame until it starts to slow
    rate: float  # rpm a second


def _told_to_brake(recording: Recording, motor: int) -> float:
    for f in frames(recording, Kind.TO_MOTORS):
        late_enough = f.start > recording.samples[0][0] + 0.1
        if f.motor == motor and f.is_brake and late_enough:
            return f.end
    raise BenchError("no brake frame was sent")


def time_to_stop(recording: Recording, motor: int) -> float:
    """From the end of the first brake frame. It answers every 10 ms."""
    told = _told_to_brake(recording, motor)
    for f in frames(recording, Kind.FROM_MOTORS):
        if f.motor == motor and f.start >= told and f.rpm == 0:
            return f.start - told
    raise BenchError(f"motor {motor} didn't stop")


def braking(recording: Recording, motor: int) -> Braking:
    told = _told_to_brake(recording, motor)
    replies = [f for f in frames(recording, Kind.FROM_MOTORS) if f.motor == motor]
    before = [abs(f.rpm) for f in replies if told - 0.3 < f.start < told]
    if not before or (steady := median(before)) < 20:
        raise BenchError(f"motor {motor} wasn't running")
    after = [(f.start, abs(f.rpm)) for f in replies if f.start >= told]

    fall = [(t, rpm) for t, rpm in after if 0.1 * steady < rpm < 0.9 * steady]
    if len(fall) < 3:
        return _abrupt(after, steady, told, motor)
    # Speeds come in whole rpm every 10 ms, so the line says when it began, to a few ms.
    slope, start = linear_regression([t for t, _ in fall], [rpm for _, rpm in fall])
    return Braking((steady - start) / slope - told, -slope)


def _abrupt(
    after: list[tuple[float, int]], steady: float, told: float, motor: int
) -> Braking:
    """It stopped between a few replies. So this gives the latest that it can have
    begun, and the slowest that it can have been."""
    stopped = next((t for t, rpm in after if rpm <= 0.1 * steady), None)
    if stopped is None:
        raise BenchError(f"motor {motor} didn't brake")
    still = [t for t, rpm in after if t < stopped and rpm >= 0.9 * steady]
    begun = max(still, default=told)
    seen = min(t for t, _ in after if t > begun)
    return Braking(seen - told, 0.9 * steady / (stopped - begun))
