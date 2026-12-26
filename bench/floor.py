"""How quickly he slows on the floor, from recordings of real stops.

Three measurements of each: his wheels, the BNO085's acceleration, and a film of a ruler
for some of them. README.md, "Braking on the floor", says how a person makes them."""

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np
from numpy.typing import NDArray

from bench import BenchError
from bench.experiments import config
from robin.braking_run import Reading
from robin.safety_link import Hazard

Numbers = NDArray[np.float64]
G = 9806.65  # mm/s^2
STOPS, FILMED = 10, 3  # of each kind, and of each floor
STRAIGHT = 0.5  # degrees
AGREE = 0.1  # between the film and the sensor
MARGIN = 0.1  # taken off the slowest stop
WAYS = "forwards", "reverse"
TURNS = 0.005  # s: between one motor's message and the other's
SLID = 1.15  # the wheels stopping this much harder than he did
KEEPS = 0.2, 15.0  # of his speed, or mm/s: what the sensor may fail to account for


@dataclass(frozen=True)
class Fit:
    height: float
    begins: float  # s
    lasts: float  # s


def fit_places(times: Numbers, places: Numbers) -> Fit:
    """The steady speed, its height, and then the even braking to nothing, that come
    nearest to where he was at each moment."""

    def shape(t: Numbers, s: Numbers, d: Numbers) -> Numbers:
        slowing = np.clip(t - s, 0, d)
        gone = np.minimum(t, s) + slowing - slowing**2 / (2 * d)
        return gone - gone.mean(axis=2, keepdims=True)

    return _fit(times, places - places.mean(), shape)


@dataclass(frozen=True)
class Slowing:
    """In one stage, or in two if one wheel stops before the other."""

    begins: float  # s
    stages: list[tuple[float, float]]  # mm/s^2, and s

    @property
    def lost(self) -> float:  # mm/s
        return sum(rate * lasts for rate, lasts in self.stages)

    def carries(self, speed: float) -> float:
        """mm from when it began. Scaled to that speed, so an error in the sensor's own
        scale doesn't matter."""
        scale, gone = speed / self.lost, 0.0
        for rate, lasts in self.stages:
            gone += speed * lasts - scale * rate * lasts**2 / 2
            speed -= scale * rate * lasts
        return gone


def fit_slowing(times: Numbers, slowing: Numbers) -> Slowing:
    """The braking that comes nearest to what the sensor felt. Adding its readings up
    into speeds or distances would add up their noise as well."""
    every = float(np.median(np.diff(times)))

    def share(t: Numbers, s: Numbers, d: Numbers) -> Numbers:
        """Of each reading's 10 ms, that lies between s and s + d."""
        return np.clip(np.minimum(t, s + d) - np.maximum(t - every, s), 0, None) / every

    one = _fit(times, slowing, share)
    left = slowing - one.height * share(
        times, np.array(one.begins), np.array(one.lasts)
    )
    alone = best = float((left**2).sum())
    begins, stages = one.begins, [(one.height, one.lasts)]
    # The second can be far longer: one wheel stops, and the other slides on.
    firsts = np.geomspace(0.01, one.lasts * 1.5, 25)
    seconds = np.geomspace(0.01, 0.8, 30)
    for _ in range(2):
        for s in begins + np.linspace(-0.01, 0.01, 5):
            for first in firsts:
                a = share(times, np.array(s), np.array(first))
                b = share(times, np.array(s + first), seconds[:, None])
                aa, ab, bb = float(a @ a), b @ a, (b**2).sum(axis=1)
                ya, yb = float(a @ slowing), b @ slowing
                whole = np.maximum(aa * bb - ab**2, 1e-9)
                h, k = (ya * bb - yb * ab) / whole, (yb * aa - ya * ab) / whole
                rest = float(slowing @ slowing) - h * ya - k * yb
                rest = np.where((h > 0) & (k > 0), rest, np.inf)
                if rest[i := int(rest.argmin())] < best:
                    best, begins = float(rest[i]), float(s)
                    stages = [
                        (float(h[i]), float(first)),
                        (float(k[i]), float(seconds[i])),
                    ]
        near = np.linspace(0.85, 1.15, 13)
        firsts, seconds = stages[0][1] * near, stages[-1][1] * near
    if alone - best < 25 * best / (len(times) - 5):  # as likely to be noise
        return Slowing(one.begins, [(one.height, one.lasts)])
    return Slowing(begins, stages)


def _fit(
    times: Numbers,
    values: Numbers,
    shape: Callable[[Numbers, Numbers, Numbers], Numbers],
) -> Fit:
    t0 = float(times[0])
    t, span = times - t0, float(times[-1]) - t0
    begins, lasts = (0.0, span), (0.004, min(0.8, span))
    best = Fit(0, 0, 0)
    for _ in range(5):
        s = np.linspace(*begins, 61)[:, None, None]
        d = np.linspace(*lasts, 61)[None, :, None]
        shapes = shape(t, s, d)
        size = np.maximum((shapes**2).sum(axis=2), 1e-12)
        height = (shapes * values).sum(axis=2) / size
        explained = np.where(height > 0, height**2 * size, 0)
        i, j = np.unravel_index(int(explained.argmax()), explained.shape)
        best = Fit(float(height[i, j]), float(s[i, 0, 0]), float(d[0, j, 0]))
        ds, dd = (begins[1] - begins[0]) / 10, (lasts[1] - lasts[0]) / 10
        begins = max(0.0, best.begins - ds), min(span, best.begins + ds)
        lasts = max(0.002, best.lasts - dd), best.lasts + dd
    return Fit(best.height, t0 + best.begins, best.lasts)


# ---- recordings ----


@dataclass
class Recorded:
    head: dict[str, Any]
    sent: list[tuple[float, int]] = field(default_factory=list[tuple[float, int]])
    statuses: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    sensor: list[tuple[float, Reading]] = field(
        default_factory=list[tuple[float, Reading]]
    )

    @classmethod
    def parse(cls, text: str) -> Recorded:
        head, *lines = (json.loads(line) for line in text.splitlines())
        found = cls(head)
        for line in lines:
            if "sent" in line:
                found.sent.append((line["t"], line["sent"]))
            elif "status" in line:
                found.statuses.append(line["status"] | {"t": line["t"]})
            else:
                found.sensor.append((line["t"], Reading(*line["sensor"])))
        return found

    def sensor_times(self) -> Numbers:
        """When each was made. It makes one every 10 ms and numbers them, which is a
        better clock than when the Pi got round to reading them."""
        if len(self.sensor) < 100:
            raise BenchError("the BNO085 said almost nothing")
        n = np.unwrap([r.number for _, r in self.sensor], period=256)
        came = np.array([t for t, _ in self.sensor])
        slope, start = np.polyfit(n, came, 1)
        if not 0.009 < slope < 0.011:
            raise BenchError(f"the BNO085 sent one every {slope * 1000:.1f} ms, not 10")
        return start + slope * n

    def column(self, name: str) -> Numbers:
        return np.array([getattr(r, name) for _, r in self.sensor], dtype=np.float64)


# ---- which way round the sensor is ----


@dataclass(frozen=True)
class Mounting:
    ahead: str  # the axis that points forwards or back
    ahead_sign: int
    tilt: str  # the angle that changes when his nose goes up
    tilt_sign: int

    @classmethod
    def learn(cls, level: Recorded, nose_up: Recorded) -> Mounting:
        """Raise his nose, and gravity shows in the forward axis."""

        def change(name: str) -> float:
            return float(
                np.median(nose_up.column(name)) - np.median(level.column(name))
            )

        leans = [abs(float(np.median(level.column(a)))) for a in ("pitch", "roll")]
        if max(leans) > 3000:  # past 90 degrees, its sine goes the other way
            raise BenchError("fix the BNO085 on flat, the right way up")
        ahead = max(("x", "y"), key=lambda a: abs(change(a)))
        tilt = max(("pitch", "roll"), key=lambda a: abs(change(a)))
        gravity, angle = change(ahead) / 1000, abs(change(tilt)) / 100
        if angle < 2:
            raise BenchError("raise his front wheels further: at least 2 degrees")
        if abs(abs(gravity) / math.sin(math.radians(angle)) - 1) > 0.15:
            raise BenchError("the BNO085's angle and its acceleration don't agree")
        return cls(
            ahead,
            1 if gravity > 0 else -1,
            tilt,
            1 if change(tilt) > 0 else -1,
        )


# ---- one stop ----


@dataclass
class Stop:
    name: str  # a number: what a person called the file might say too much
    plan: dict[str, Any]
    why_not: str = ""  # it doesn't count
    speed: float = 0  # mm/s, by his wheels
    rate: float = 0  # mm/s^2, of the wheel that did worse. The one that counts
    middle: float = 0  # of his middle, which is what a film shows
    wheels: float = 0  # by the wheels
    film: float | None = None
    film_speed: float | None = None
    delay_ms: float = 0  # from when he should have braked
    turned_deg: float = 0
    unexplained: float = 0  # of his speed, by the sensor
    battery_mv: int = 0

    @property
    def slid(self) -> bool:
        return self.wheels > SLID * self.rate

    @property
    def kind(self) -> tuple[str, bool, str, str]:
        p = self.plan
        way = "forwards" if p["speed"] > 0 else "reverse"
        return p["floor"], p["dusty"], p["battery"], way

    @property
    def full_speed(self) -> bool:
        most = config("v_forward" if self.plan["speed"] > 0 else "v_reverse")
        return abs(self.plan["speed"]) == most

    def summary(self) -> dict[str, Any]:
        return {
            "stop": self.name,
            **self.plan,
            "doesnt_count": self.why_not,
            "speed_by_wheels": round(self.speed, 1),
            "rate": round(self.rate),
            "rate_of_his_middle": round(self.middle),
            "rate_by_wheels": round(self.wheels),
            "slid": self.slid,
            "rate_by_film": None if self.film is None else round(self.film),
            "speed_by_film": None
            if self.film_speed is None
            else round(self.film_speed, 1),
            "delay_ms": round(self.delay_ms),
            "turned_deg": round(self.turned_deg, 1),
            "sensor_unexplained": round(self.unexplained, 3),
            "battery_mv": self.battery_mv,
        }


def measure(
    name: str, recorded: Recorded, mounting: Mounting, film: Film | None = None
) -> Stop:
    """A stop that can't be trusted comes back saying why."""
    stop = Stop(name, recorded.head["stop"])
    try:
        _measure(stop, recorded, mounting)
        if film is not None:
            seen = film.fit()
            stop.film, stop.film_speed = seen.height / seen.lasts, seen.height
    except BenchError as e:
        stop.why_not = str(e)
    return stop


def _measure(stop: Stop, r: Recorded, mounting: Mounting) -> None:
    asked = abs(int(stop.plan["speed"]))
    way = 1 if stop.plan["speed"] > 0 else -1
    if not r.statuses or not any(speed for _, speed in r.sent):
        raise BenchError("he never set off")
    last = max(t for t, _ in r.sent)
    brakes = last + config("link_timeout") / 1000
    _undisturbed(r)

    # His wheels, by the safety controller's own clock.
    near = [s for s in r.statuses if last - 0.2 < s["t"] < brakes + 0.9]
    if len(near) < 20:
        raise BenchError("too little was heard from the safety controller")
    turn = 2 * math.pi * config("wheel_radius") / 32768
    at = np.array([s["ms"] / 1000 for s in near])
    gone = np.array([way * turn * sum(s["odometer"]) / 2 for s in near])
    wheels = fit_places(at, gone)
    speed = stop.speed = wheels.height
    stop.wheels = speed / wheels.lasts
    stop.battery_mv = near[0]["battery_mv"]
    if abs(speed / asked - 1) > 0.1:  # whole rpm, so 100 comes out as 95
        raise BenchError(f"he was doing {speed:.0f} mm/s, not {asked}")

    # The sensor, with his tilt taken out.
    t = r.sensor_times()
    seen = [last, *t[(t > last) & (t < brakes + 0.9)], brakes + 0.9]
    if np.diff(seen).max() > 0.025:
        raise BenchError("readings from the BNO085 are missing")
    ahead = mounting.ahead_sign * r.column(mounting.ahead) / 1000
    tilt = np.sin(np.radians(mounting.tilt_sign * r.column(mounting.tilt) / 100))
    level = G * (ahead - tilt)
    first = r.sent[0][0]
    set_off = min(at for at, speed in r.sent if speed)
    still = [
        level[(t > first) & (t < set_off)],
        level[(t > brakes + 0.9) & (t < brakes + 1.7)],
    ]
    if min(map(len, still)) < 50:
        raise BenchError("he has to stand still for a while before and after")
    if abs(still[0].mean() - still[1].mean()) > 100:
        raise BenchError("the BNO085 reads differently after the stop: is it loose?")
    zero = float(np.concatenate(still).mean())

    window = (t > brakes - 0.1) & (t < brakes + 0.9)
    felt = fit_slowing(t[window], -way * (level[window] - zero))
    lost = felt.lost
    stop.unexplained = 1 - lost / speed
    if abs(speed - lost) > max(KEEPS[0] * speed, KEEPS[1]):
        raise BenchError(
            f"by the BNO085 he lost {lost:.0f} mm/s, and he was doing {speed:.0f}"
        )
    lasts = sum(some for _, some in felt.stages)
    for s in r.statuses:
        moving = s["t"] < felt.begins + lasts + 0.03
        if moving and s["state"] == "STOPPED" and s["causes"] != Hazard.LINK_LOST:
            why = Hazard(s["causes"]).name
            raise BenchError(f"something else happened while he was stopping: {why}")
    far = felt.carries(speed)
    stop.middle = speed**2 / (2 * far)
    stop.delay_ms = (felt.begins - brakes) * 1000

    # If one wheel grips less, he turns, and it goes further than his middle does. He
    # may have been turning a little already.
    yaw = np.unwrap(r.column("yaw") / 100, period=360)
    steady = (t > last - 0.4) & (t < brakes)
    drift, start = np.polyfit(t[steady] - felt.begins, yaw[steady], 1)
    after = float(yaw[t > brakes + 0.9].mean())
    stop.turned_deg = abs(after - float(start) - float(drift) * lasts / 2)
    # The motors take turns on their wire, so one brakes 5 ms after the other, whatever
    # they grip. That much turn, and a little for noise, isn't the floor's doing.
    if stop.turned_deg > math.degrees(speed * TURNS / config("track")) + 0.05:
        far += math.radians(stop.turned_deg) * config("track") / 2
    stop.rate = speed**2 / (2 * far)


def _undisturbed(r: Recorded) -> None:
    """He drove freely until the Pi went quiet, and that alone is what stopped him."""
    set_off = min(at for at, speed in r.sent if speed)
    stopped = [s for s in r.statuses if s["state"] == "STOPPED"]
    if not stopped:
        raise BenchError("he never stopped")
    if (causes := Hazard(stopped[0]["causes"])) != Hazard.LINK_LOST:
        raise BenchError(f"something else stopped him: {causes.name}")
    if any(s["limits"] for s in r.statuses if set_off < s["t"] < stopped[0]["t"]):
        raise BenchError("something ahead was slowing him")


# ---- the film ----


@dataclass(frozen=True)
class Film:
    """Where he was against the ruler, in some of its frames. Either way along it."""

    fps: float
    frames: dict[int, float]  # mm

    def fit(self) -> Fit:
        numbers = sorted(self.frames)
        if len(numbers) < 12:
            raise BenchError("read at least 12 frames of the film")
        t = np.array(numbers, dtype=np.float64) / self.fps
        mm = np.array([self.frames[n] for n in numbers])
        mm = mm if mm[-1] > mm[0] else -mm
        found = fit_places(t, mm)
        moving = int((t < found.begins).sum())
        still = int((t > found.begins + found.lasts).sum())
        if moving < 3 or still < 3 or len(numbers) - moving - still < 4:
            raise BenchError(
                "read 3 frames of the film before he slows, 4 while he does and 3 after"
            )
        return found

    def save(self, recording: Path) -> Path:
        if not recording.exists():
            raise BenchError(f"there's no {recording}")
        plan = Recorded.parse(recording.read_text()).head.get("stop", {"speed": 0})
        if plan["speed"] != config("v_forward"):
            raise BenchError(
                "only film stops forwards at full speed: the others are too short"
            )
        self.fit()  # or say now what's wrong with it
        path = recording.with_suffix(".film.json")
        path.write_text(json.dumps(vars(self), indent=2) + "\n")
        return path

    @classmethod
    def beside(cls, recording: Path) -> Film | None:
        path = recording.with_suffix(".film.json")
        if not path.exists():
            return None
        d = json.loads(path.read_text())
        return cls(d["fps"], {int(n): mm for n, mm in d["frames"].items()})


# ---- a session, and the answer ----


@dataclass
class Session:
    """One folder: a day's stops, and the two recordings that say how the BNO085 is
    fixed on."""

    stops: list[Stop]
    files: list[Path]  # of each stop

    @classmethod
    def read(cls, folder: Path, number: int = 1) -> Session:
        still: dict[str, Recorded] = {}
        moving: list[tuple[Path, Recorded]] = []
        for path in sorted(folder.glob("*.jsonl")):
            recorded = Recorded.parse(path.read_text())
            if "still" in recorded.head:
                still[recorded.head["still"]] = recorded
            else:
                moving.append((path, recorded))
        if still.keys() != {"level", "nose up"}:
            raise BenchError("record him standing level, and with his nose up, first")
        mounting = Mounting.learn(still["level"], still["nose up"])
        return cls(
            [
                measure(f"{number}.{n}", r, mounting, Film.beside(p))
                for n, (p, r) in enumerate(moving, 1)
            ],
            [p for p, _ in moving],
        )

    @property
    def good(self) -> list[Stop]:
        return [s for s in self.stops if not s.why_not]

    def unproven(self) -> list[str]:
        """Floors where the film hasn't yet backed the sensor."""
        out: list[str] = []
        for floor in sorted({s.plan["floor"] for s in self.stops}):
            # Only these: in reverse he brakes over 3 mm, too few to read off a ruler.
            ratios = [
                s.film / s.middle
                for s in self.good
                if s.film is not None
                and s.plan["floor"] == floor
                and s.plan["speed"] > 0
                and s.full_speed
                and s.turned_deg < STRAIGHT
            ]
            if len(ratios) < FILMED:
                short = FILMED - len(ratios)
                out.append(
                    f"floor {floor}: film {short} more straight ones forwards at"
                    " full speed"
                )
            elif abs(off := mean(ratios) - 1) > AGREE:
                out.append(
                    f"floor {floor}: THE FILM SAYS {off:+.0%} AGAINST THE SENSOR. Find"
                    " out why before using either"
                )
        return out


@dataclass(frozen=True)
class Answer:
    worst: Stop | None
    missing: list[str]  # until this is empty, there is no answer

    @property
    def decel(self) -> int | None:
        if self.worst is None or self.missing:
            return None
        return int(self.worst.rate * (1 - MARGIN) / 10) * 10

    @property
    def says(self) -> str:
        if self.decel is None or self.worst is None:
            return "No answer yet:\n" + "\n".join(f"  {m}" for m in self.missing)
        now = config("decel")
        text = (
            f"decel = {self.decel} mm/s^2: stop {self.worst.name}, the slowest, was"
            f" {self.worst.rate:.0f}, less a tenth. config.hpp has {now:.0f}."
        )
        if self.decel < now:
            text += (
                " HE BRAKES WORSE THAN WAS ASSUMED. Don't let him near an edge until"
                " his top speed has come down, which is for the owner to decide."
            )
        return text


def answer(sessions: list[Session]) -> Answer:
    """From the slowest stop of all, never the average."""
    missing = [m for s in sessions for m in s.unproven()]
    kinds: defaultdict[tuple[str, bool, str, str], list[Stop]] = defaultdict(list)
    floors: set[str] = set()
    for session in sessions:
        # Even one where no stop counted: it may be the worst of them.
        floors |= {stop.plan["floor"] for stop in session.stops}
        for stop in session.good:
            if stop.full_speed:
                kinds[stop.kind].append(stop)
    if not floors:
        missing.append("no stops yet")
    wanted = [
        (floor, dusty, "full", way)
        for floor in sorted(floors)
        for dusty in (False, True)
        for way in WAYS
    ]
    for kind in wanted:
        if (short := STOPS - len(kinds[kind])) > 0:
            floor, dusty, _, way = kind
            wheels = "dusty" if dusty else "clean"
            missing.append(f"floor {floor}, {wheels} wheels, {way}: {short} more stops")
    for (
        way
    ) in WAYS:  # the battery is the same whatever he stands on, so one floor will do
        most = max((len(kinds[f, False, "low", way]) for f in floors), default=0)
        if most < STOPS:
            missing.append(f"battery low, any floor, {way}: {STOPS - most} more stops")
    every = [stop for some in kinds.values() for stop in some]
    return Answer(min(every, key=lambda s: s.rate, default=None), missing)


def save_answer(
    sessions: list[Session], found: Answer, code: str, folder: Path, now: datetime
) -> Path:
    """The summary, which is public if the stops were real."""
    stops = [
        stop.summary() | {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for session in sessions
        for stop, path in zip(session.stops, session.files, strict=True)
    ]
    simulated = any(stop.get("simulated") for stop in stops)
    where = folder / ("raw" if simulated else "results")
    where.mkdir(parents=True, exist_ok=True)
    path = where / f"{now:%Y-%m-%dT%H%M%S}Z-braking-on-the-floor.json"
    summary = {
        "test": "braking on the floor",
        "simulated": simulated,
        "utc": f"{now:%Y-%m-%d %H:%M:%S}",
        "commit": code,
        "decel": found.decel,
        "slowest": found.worst.name if found.worst else None,
        "missing": found.missing,
        "limits": {"film_agrees": AGREE, "margin": MARGIN, "stops_of_each": STOPS},
        "stops": stops,
    }
    path.write_text(json.dumps(summary, indent=2) + "\n")
    return path
