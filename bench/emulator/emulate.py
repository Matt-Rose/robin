"""Run the bench Pico's real program on an emulated board, and check what its pins did.

The pretend bench tests the decisions. This tests the wiring of them: the supply's
relay, each output, the three channels, the times it gives to what it hears, and the
watchdog.

    pixi run emulate-bench             # needs arm-none-eabi-gcc, and Node 22.18+
    pixi run emulate-bench --sabotage  # breaks the wiring, to test the checks
"""

import json
import subprocess
import sys
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from bench import BenchError
from bench.analysis import crc8
from bench.pico import HEALTHY, BenchPico, Flag, Kind, Output, Pulse, Recording, Turn

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
MAIN = HERE.parent / "firmware" / "bench.cpp"
NODE = HERE.parents[1] / "safety-controller" / "emulator"  # the emulator, from npm

POWER, LED, TIMING = 18, 25, 20
LEFT, RIGHT, STOP, CHARGER, RUN, PULSE = 10, 11, 12, 13, 14, 9
WIRE, COIL, BUTTON = 16, 17, 19
TO_MOTORS, FROM_MOTORS = 1, 5
DRIVE = 2  # high while this Pico talks to a motor that's alone
HELD = (LEFT, RIGHT, STOP, CHARGER, RUN)  # held low or let go
# What each bit of the outputs does to its pin: when it's set, and when it's clear.
PINS = {
    Output.STOP_RELEASED: (STOP, "low", "free"),
    Output.LEFT_RELEASED: (LEFT, "low", "free"),
    Output.RIGHT_RELEASED: (RIGHT, "low", "free"),
    Output.CHARGER_PIN_CLEAR: (CHARGER, "free", "low"),
    Output.CHARGER_WIRE_CLEAR: (WIRE, "high", "low"),
    Output.COIL_CONTACT: (COIL, "high", "low"),
    Output.RUNNING: (RUN, "free", "low"),
    Output.TIMING_CHECK: (TIMING, "high", "free"),
}
SAFETY_BOARD, ROBOT, ALONE = 0, 1, 2

# ms. Each part of the script starts at one of these.
WALK, ON, RECORD, STEP, RECORDED = 500, 900, 950, 1050, 1200
OVER_1, AGAIN, OVER_0 = 1250, 1400, 1500
MOVES, PRESS, PRESSED = 1650, 1850, 1950
SILENCE, MOTOR, WOKEN, ASKED = 2100, 3300, 3450, 3550
TURNS, TOO_FAST, BRAKED, AGAIN_48 = 3650, 3800, 3900, 4000
LAST_WORD, BACK = 4100, 4600
PULSES, STICKS, RUNS, HANG = 4750, 4850, 4950, 5050
ONCE_MORE, STALL, END = 5300, 5450, 5650  # the converter stops
Seen = dict[str, Any]


class Mac:
    """The Mac's own side of the link, fed with what the emulated board said."""

    def __init__(self) -> None:
        self.sent = b""
        self.waiting = b""
        self.now = 0.0
        self.pico = BenchPico(self, lambda: self.now)

    def read(self, size: int = 1, /) -> bytes:
        data, self.waiting = self.waiting, b""
        return data

    def write(self, data: bytes, /) -> int:
        self.sent += data
        return len(data)

    def say(self) -> str:
        self.pico.send()
        said, self.sent = self.sent, b""
        return said.hex()


def volts(channel: int, v: float) -> int:
    """Counts, with resistors that are exactly right."""
    return round(v * (15 / 115 if channel < 2 else 0.5) / 3.3 * 4095)


def edges() -> list[tuple[float, bool]]:
    """The relay's pulse, 100 Hz, not in step with anything."""
    return [(RECORD + 20.0137 + 5 * i, i % 2 == 0) for i in range(40)]


def message(*start: int) -> bytes:
    body = bytes([*start, *[0] * 9][:9])
    return body + bytes([crc8(body)])


ASK, AT_48 = message(1, 0x74), message(1, 0x64, 0, 48)
BRAKE = message(1, 0x64, 0, 0, 0, 0, 0, 0xFF)
ANSWER = message(1, 2, 6, 102, 0, 48, 25, 7)  # 0.4 A turns it


def line_bytes() -> list[tuple[float, int, int]]:
    """A frame to the motors and one back, every 5 ms: when, on which pin, and what."""
    found: list[tuple[float, int, int]] = []
    for i in range(36):
        for k in range(10):
            at = RECORD + 20.51 + 5 * i + k * 10 / 115.2
            found.append((at, TO_MOTORS, (i + k) & 255))
            found.append((at + 0.9, FROM_MOTORS, (i * 3 + k) & 255))
    return found


def script() -> Seen:
    mac, inputs = Mac(), list[dict[str, Any]]()
    pico = mac.pico

    def at(ms: float, what: str, **more: Any) -> None:
        inputs.append({"ms": ms, "what": what, **more})

    def ask(ms: float, power: bool, profile: int, outputs: Output) -> None:
        pico.power, pico.profile, pico.outputs = power, profile, outputs
        wanted = RECORD <= ms < RECORDED or TURNS - 50 <= ms < TOO_FAST
        wanted = wanted or BACK <= ms < HANG
        pico.recording = Recording() if wanted else None
        at(ms, "mac", hex=mac.say())

    for channel, v in enumerate((10.0, 14.6, 2.0)):
        at(0, "counts", channel=channel, **{"is": volts(channel, v)})
    for i, bit in enumerate(Output):
        ask(WALK + 40 * i, False, SAFETY_BOARD, bit)
    ask(WALK + 40 * len(Output), False, SAFETY_BOARD, HEALTHY)
    for ms in range(ON, MOVES, 50):
        # After each cut, it must ask for no power before it can have it again.
        asks_off = ms in (OVER_1 + 100, OVER_0 + 100)
        ask(ms, not asks_off, SAFETY_BOARD, HEALTHY)
    for ms in range(MOVES, SILENCE, 50):
        pico.batch = 1
        ask(ms, ms >= MOVES + 50 and ms != PRESS + 50, ROBOT, HEALTHY)
    for ms in range(MOTOR, LAST_WORD + 1, 50):
        pico.batch = 2
        for start, turn, rpm in (
            (MOTOR, Turn.NOTHING, 0),
            (ASKED, Turn.ASK, 0),
            (TURNS, Turn.SPEED, 48),
            (TOO_FAST, Turn.SPEED, 120),  # channel 1 is at 14.6 V, or a little over
            (BRAKED, Turn.BRAKE, 0),
            (AGAIN_48, Turn.SPEED, 48),
        ):
            if ms >= start:
                pico.turn, pico.rpm = turn, rpm
        ask(ms, ms >= WOKEN, ALONE, Output(0))
    pico.turn, pico.rpm = Turn.NOTHING, 0
    at(MOTOR + 55, "level", pin=BUTTON, **{"is": False})
    at(MOTOR + 115, "level", pin=BUTTON, **{"is": True})
    for start, end in ((BACK, HANG), (ONCE_MORE, END)):
        for ms in range(start, end, 50):
            pico.pulse = Pulse.LISTEN
            if PULSES <= ms < HANG:  # it goes on asking after it has let him run
                pico.pulse = Pulse.PULSING if ms < STICKS else Pulse.HIGH
            in_reset = PULSES <= ms < RUNS
            ask(ms, ms > start, SAFETY_BOARD, HEALTHY & ~(in_reset * Output.RUNNING))
    at(STALL, "stall")

    at(STEP, "counts", channel=0, **{"is": volts(0, 4)})
    at(STEP + 40, "counts", channel=2, **{"is": volts(2, 4.5)})
    for start, channel, v in ((OVER_1, 1, 14.6), (OVER_0, 0, 4)):
        at(start, "counts", channel=channel, **{"is": volts(channel, 15.0)})
        at(start + 60, "counts", channel=channel, **{"is": volts(channel, v)})
    at(PRESS, "level", pin=BUTTON, **{"is": False})
    at(PRESS + 60, "level", pin=BUTTON, **{"is": True})
    for ms, level in edges():
        at(ms, "level", pin=PULSE, **{"is": level})
    for ms, pin, value in line_bytes():
        at(ms, "byte", pin=pin, **{"is": value})
    outputs = [POWER, LED, WIRE, COIL, TIMING, DRIVE]
    return {
        "inputs": inputs,
        "outputs": outputs,
        "held": [*HELD, PULSE],
        "answer": ANSWER.hex(),
        "hang": HANG,
        "end": END,
    }


def build(broken: dict[str, str] | None = None) -> None:
    folder = BUILD / "broken"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.cpp"):
        if old.stem not in (broken or {}):
            old.unlink()
    for name, text in (broken or {}).items():
        path = folder / f"{name}.cpp"
        if not path.exists() or path.read_text() != text:
            path.write_text(text)
    for command in (["-B", BUILD, "-G", "Ninja", "-S", HERE], ["--build", BUILD]):
        subprocess.run(["cmake", *command], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["npm", "ci", "--silent"], cwd=NODE, check=True)


def emulate(name: str = "emulated") -> Seen:
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump(script(), file)
        file.flush()
        bootrom = BUILD / "_deps" / "rp2040js-src" / "demo" / "bootrom.ts"
        done = subprocess.run(
            ["node", HERE / "bench.mjs", BUILD / f"{name}.bin", bootrom, file.name],
            check=True,
            capture_output=True,
            text=True,
            timeout=400,
        )
    return json.loads(done.stdout)


def level(seen: Seen, pin: int, ms: float) -> str:
    return [c["is"] for c in seen["pins"][str(pin)] if c["ms"] <= ms][-1]


def turned(seen: Seen, pin: int, to: str, after: float) -> float:
    """How long after that the pin next became this, in ms."""
    changes = [c["ms"] for c in seen["pins"][str(pin)] if c["is"] == to]
    return min((ms for ms in changes if ms >= after), default=1e9) - after


def heard(seen: Seen, start: float, end: float, recording: bool = False) -> BenchPico:
    """The Mac's side, after what the board said between those times."""
    mac = Mac()
    if recording:
        mac.pico.recording = Recording()
    for said in seen["usb"]:
        if start <= said["ms"] < end:
            mac.waiting += bytes.fromhex(said["hex"])
            mac.now = said["ms"] / 1000
            mac.pico.poll()
    return mac.pico


def flags(seen: Seen, ms: float) -> Flag:
    state = heard(seen, 0, ms).state
    assert state is not None, "it says how it is"
    return state.flags


def check_power(seen: Seen) -> None:
    assert turned(seen, POWER, "high", 0) >= ON, "nothing until it's asked for"
    assert turned(seen, POWER, "high", ON) < 10
    assert level(seen, POWER, OVER_1) == "high", "14.6 V is allowed"
    assert level(seen, POWER, SILENCE + 900) == "high"
    assert 950 < turned(seen, POWER, "low", SILENCE - 50) < 1100, "off after silence"
    lit = [(c["is"], round(c["ms"])) for c in seen["pins"][str(LED)]]
    power = [(c["is"], round(c["ms"])) for c in seen["pins"][str(POWER)]]
    assert lit == power, "its light says so"


def check_voltage(seen: Seen) -> None:
    for start in (OVER_1, OVER_0):
        assert level(seen, POWER, start) == "high"
        assert 20 < turned(seen, POWER, "low", start) < 26, "over the trip level"
        assert Flag.OVER in flags(seen, start + 100)
        assert level(seen, POWER, start + 95) == "low", "and it stays off"
    assert level(seen, POWER, AGAIN + 20) == "high"


def check_button(seen: Seen) -> None:
    assert level(seen, POWER, PRESS + 45) == "low", "moving needs a press"
    assert Flag.BUTTON in flags(seen, PRESS + 60)
    assert Flag.PERMITTED in flags(seen, PRESSED)
    assert level(seen, POWER, PRESSED + 60) == "high"


def check_outputs(seen: Seen) -> None:
    for i, asked in enumerate(Output):
        for bit, (pin, when_set, when_clear) in PINS.items():
            want = when_set if bit == asked else when_clear
            now = level(seen, pin, WALK + 40 * i + 30)
            assert now == want, f"GP{pin} is {now} when asked for {asked!r}"
    for pin in HELD:
        assert all(c["is"] != "high" for c in seen["pins"][str(pin)]), "never driven"


def check_recording(seen: Seen) -> None:
    pico = heard(seen, 0, OVER_1, recording=True)
    recording = pico.recording
    assert recording is not None and pico.state is not None
    assert pico.state.dropped == 0, "nothing is lost"
    assert pico.ready, "every profile arrives"
    times = [t for t, _ in recording.samples]
    assert abs(len(times) - (RECORDED - RECORD) * 10) < 30, len(times)
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert all(abs(g - 0.0001) < 2e-6 for g in gaps), "10,000 a second, and no holes"
    for t, three in recording.samples:
        ms = t * 1000
        want = (10 if ms < STEP else 4, 14.6, 2 if ms < STEP + 40 else 4.5)
        if min(abs(ms - STEP), abs(ms - STEP - 40)) > 0.06:
            right = [volts(c, v) for c, v in enumerate(want)]
            off = [abs(a - b) for a, b in zip(three, right, strict=True)]
            assert max(off) <= 1, (ms, three)
    # Each reading is a mean, so one that spans the step says when it came to 10 us.
    for channel, at, before, after in ((0, STEP, 10, 4), (2, STEP + 40, 2, 4.5)):
        a, b = volts(channel, before), volts(channel, after)
        late = sum(
            0.1 * (three[channel] - b) / (a - b)
            for t, three in recording.samples
            if abs(t * 1000 - at) < 5
        )
        first = min(t * 1000 for t, _ in recording.samples if t * 1000 > at - 5)
        assert abs(first - 0.05 + late - at) < 0.02, (channel, first + late - at)


def check_times(seen: Seen) -> None:
    recording = heard(seen, 0, OVER_1, recording=True).recording
    assert recording is not None
    kinds = {TO_MOTORS: Kind.TO_MOTORS, FROM_MOTORS: Kind.FROM_MOTORS}
    wanted = {
        Kind.PULSE: [(ms, int(is_high)) for ms, is_high in edges()],
        **{
            kind: [(ms, value) for ms, p, value in line_bytes() if p == pin]
            for pin, kind in kinds.items()
        },
    }
    for kind, want in wanted.items():
        got = [(t * 1000, v) for t, k, v in recording.events if k == kind]
        assert [v for _, v in got] == [v for _, v in want], f"{kind.name}: every one"
        worst = max(abs(a - b) for (a, _), (b, _) in zip(got, want, strict=True))
        assert worst < 0.01, f"{kind.name} is {worst * 1000:.0f} us out"


def check_hang(seen: Seen) -> None:
    assert level(seen, POWER, HANG - 1) == "high"
    assert len(seen["watchdog"]) == 2, "restarted once for each"
    assert 95 < seen["watchdog"][0] - HANG < 106
    for pin in (POWER, *HELD, WIRE, COIL, TIMING):
        assert level(seen, pin, seen["watchdog"][0] + 0.01) == "free", "all let go"
    assert turned(seen, POWER, "high", HANG) >= ONCE_MORE - HANG, "and it stays off"


def check_stall(seen: Seen) -> None:
    """Blind to the voltage, it mustn't go on."""
    assert level(seen, POWER, STALL) == "high"
    assert 95 < seen["watchdog"][1] - STALL < 115
    assert level(seen, POWER, seen["watchdog"][1] + 0.01) == "free"


def check_motor(seen: Seen) -> None:
    """One that's alone on the bench, with this Pico the only one that talks to it."""
    frames = seen["frames"]
    assert frames[0]["ms"] > ASKED, "nothing is said to it as it wakes"
    assert level(seen, POWER, ASKED) == "high"
    for start, end, what in (
        (ASKED, TURNS, ASK),
        (TURNS, TOO_FAST, AT_48),
        (TOO_FAST, AGAIN_48, BRAKE),  # by its own decision, and then when it's told
        (AGAIN_48, LAST_WORD + 300, AT_48),
        (LAST_WORD + 303, BACK, BRAKE),  # the Mac has gone quiet
    ):
        said = [f for f in frames if start + 3 < f["ms"] < end]
        assert {f["hex"] for f in said} == {what.hex()}, (start, said[:3])
        gaps = [b["ms"] - a["ms"] for a, b in zip(said, said[1:], strict=False)]
        assert all(9 < g < 11.5 for g in gaps), (start, max(gaps))
    assert Flag.HELD in flags(seen, BRAKED) and Flag.HELD not in flags(seen, AGAIN_48)
    assert all(f["ms"] < BACK + 3 for f in frames), "and to nothing else"
    assert level(seen, DRIVE, MOTOR) == level(seen, DRIVE, BACK + 10) == "free"
    for f in frames:
        assert 0 <= turned(seen, DRIVE, "low", f["ended"] - 0.001) < 0.03, "let go"
    assert len(seen["answers"]) == len(frames), "none is talked over"

    state = heard(seen, MOTOR, TOO_FAST).state
    assert state is not None
    assert (state.motor.rpm, state.motor.mode, state.motor.errors) == (48, 2, 0)
    assert state.motor.age < 15 and state.motor.ma == 400
    recording = heard(seen, TURNS - 50, BRAKED, recording=True).recording
    assert recording is not None
    for kind, starts, what in (
        (Kind.TO_MOTORS, [f["ms"] for f in frames], AT_48),
        (Kind.FROM_MOTORS, seen["answers"], ANSWER),
    ):
        want = [
            (ms + i * 10 / 115.2, b)
            for ms in starts
            if TURNS + 5 < ms < TOO_FAST - 5
            for i, b in enumerate(what)
        ]
        got = [(t * 1000, v) for t, k, v in recording.events if k == kind]
        got = [(ms, v) for ms, v in got if TURNS + 5 < ms < TOO_FAST - 4]
        assert [v for _, v in got] == [v for _, v in want], f"{kind.name}: every one"
        worst = max(abs(a - b) for (a, _), (b, _) in zip(got, want, strict=True))
        assert worst < 0.01, f"{kind.name} is {worst * 1000:.0f} us out"


def check_pulse(seen: Seen) -> None:
    """It makes the relay's pulse itself, but never while the safety Pico could."""
    line = [c for c in seen["pins"][str(PULSE)] if c["ms"] > 1]
    began, let_go = line[0]["ms"], line[-1]["ms"]
    held = PULSES + turned(seen, RUN, "low", PULSES)
    assert 2.5 < began - held < 5, "only once it's in reset"
    assert line[-1]["is"] == "free" and RUNS < let_go < RUNS + 3
    assert level(seen, RUN, began) == level(seen, RUN, let_go) == "low"
    assert 2.5 < turned(seen, RUN, "free", let_go) < 5, "and before it's let out"
    assert level(seen, PULSE, RUNS - 5) == level(seen, PULSE, STICKS + 15) == "high"
    edges = [c for c in line if c["ms"] < STICKS]
    gaps = [b["ms"] - a["ms"] for a, b in zip(edges[1:], edges[2:], strict=False)]
    assert len(gaps) > 15 and all(3.8 < g < 6.2 for g in gaps), gaps

    recording = heard(seen, BACK, HANG, recording=True).recording
    assert recording is not None
    got = [(t * 1000, v) for t, k, v in recording.events if k == Kind.PULSE]
    ups = [c["ms"] for c in line if c["is"] == "high"]
    assert len(ups) == len([v for _, v in got if v]), "it hears its own"
    for ms, (at, _) in zip(ups, [g for g in got if g[1]], strict=True):
        assert abs(ms - at) < 0.02, (ms, at)


CHECKS: dict[str, Callable[[Seen], None]] = {
    "the supply's relay: only when asked, and off after silence": check_power,
    "too high a voltage on either channel cuts the power": check_voltage,
    "the button": check_button,
    "each output on its own pin, let go or held low": check_outputs,
    "three channels, 10,000 times a second, and none lost": check_recording,
    "every pulse and byte timed to 10 microseconds": check_times,
    "a motor alone: what it's told, when, and what it answers": check_motor,
    "the relay's pulse, made here only with him in reset": check_pulse,
    "a hung program is restarted, with everything let go": check_hang,
    "if its readings stop, so does the power": check_stall,
}

HELD_UP = "held_up"  # not sabotage: it loses readings, and must say so
SABOTAGE = [
    ("power_pin", "kPower = 18", "kPower = 21"),
    ("button_pin", "kButton = 19", "kButton = 22"),
    ("button_upside_down", "!gpio_get(kButton)", "gpio_get(kButton)"),
    ("bumpers_swapped", "kLeft = 10, kRight = 11", "kLeft = 11, kRight = 10"),
    ("stop_pin", "kStop = 12", "kStop = 21"),
    ("run_let_go", "hold_low(kRun, !(on & bench::kRunning));", ""),
    ("charger_backwards", "hold_low(kCharger, !(on", "hold_low(kCharger, (on"),
    ("wire_and_coil", "= 16, kCoilContact = 17", "= 17, kCoilContact = 16"),
    ("driven_high", "{ gpio_set_dir(pin, hold); }",
     "{ gpio_set_dir(pin, true); gpio_put(pin, !hold); }"),
    ("timing_held_low", "gpio_set_dir(kTiming, on", "gpio_put(kTiming, on"),
    ("only_channel_0", "MAX(sums[0], sums[1])", "sums[0]"),
    ("only_channel_1", "MAX(sums[0], sums[1])", "sums[1]"),
    ("no_allowance", "(100 * 1.01f + 15 * 0.99f) / (15 * 0.99f)", "115 / 15"),
    ("one_channel", "adc_set_round_robin(0b111);", ""),
    ("half_the_readings", "static_cast<float>(kDivider - 1)",
     "static_cast<float>(2 * kDivider - 1)"),
    ("never_looks_for_faults", "if (good) watchdog_update();", "watchdog_update();"),
    ("wrong_moment", "* bench::kSampleUs) + 46;", "* bench::kSampleUs);"),
    ("saves_bytes_up", "  uart_set_fifo_enabled(uart, false);", "  //"),
    ("byte_at_its_end", "time_us_32() - kSinceItsStart", "time_us_32()"),
    ("motors_lines_swapped", "hear(uart0, bench::kToMotors); }",
     "hear(uart0, bench::kFromMotors); }"),
    ("pulse_pin", "kPulse = 9", "kPulse = 21"),
    ("only_rising", "irq_enabled(kPulse, GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL",
     "irq_enabled(kPulse, GPIO_IRQ_EDGE_RISE"),
    ("no_watchdog", "  watchdog_enable(kWatchdogMs, false);", "  //"),
    ("no_light", "gpio_put(kLed, power);", ""),
    ("motor_never_let_go",
     "  uart_tx_wait_blocking(uart0);\n  gpio_put(kMotorDrive, false);",
     "  uart_tx_wait_blocking(uart0);"),
    ("motor_cut_short", "  uart_tx_wait_blocking(uart0);", ""),
    ("motor_wire_always", "motor_wire(bench.motor_alone());", "motor_wire(true);"),
    ("motor_unheard", "bench.from_motor(now, &b, 1);", "(void)b;"),
    ("motor_answers_mislabelled", "      kind = bench::kFromMotors;\n", ""),
    ("motor_timed_at_the_end", "note(us + i * 10 * 1'000'000 / kBaud,",
     "note(time_us_32(),"),
    ("pulse_always_driven", "gpio_set_dir(kPulse, drive);",
     "gpio_set_dir(kPulse, true);"),
    ("pulse_never_driven", "gpio_set_dir(kPulse, drive);", ""),
    ("pulse_upside_down", "gpio_put(kPulse, level);", "gpio_put(kPulse, !level);"),
    ("motor_drive_pin", "kMotorDrive = 2", "kMotorDrive = 3"),
]  # fmt: skip


def broken() -> dict[str, str]:
    text = MAIN.read_text()
    found: dict[str, str] = {}
    for name, old, new in SABOTAGE:
        assert text.count(old) == 1, f"{name}: {text.count(old)} places to break"
        found[name] = text.replace(old, new)
    # Once, while it's recording, for longer than the readings can wait.
    feed = "    if (good) watchdog_update();\n"
    assert text.count(feed) == 1
    stall = "    if (now == 1000) busy_wait_ms(90);\n    if (good) watchdog_update();\n"
    found[HELD_UP] = text.replace(feed, stall)
    return found


def failures(seen: Seen) -> list[str]:
    found: list[str] = []
    for name, check in CHECKS.items():
        try:
            check(seen)
        except (AssertionError, IndexError, ValueError, BenchError) as e:
            found.append(f"{name}: {str(e).splitlines()[0] if str(e) else 'failed'}")
    return found


def loses_and_says_so(seen: Seen) -> str:
    pico = heard(seen, 0, OVER_1, recording=True)
    assert pico.recording is not None and pico.state is not None
    times = [t for t, _ in pico.recording.samples]
    holes = sum(b - a - 0.0001 for a, b in zip(times, times[1:], strict=False))
    lost = round(holes / 0.0001)
    if lost > 100 and pico.state.dropped == lost and len(seen["watchdog"]) == 2:
        return ""
    return f"{lost} missing, and it said {pico.state.dropped}"


def sabotage() -> bool:
    build(broken())

    def attempt(name: str) -> list[str]:
        try:
            seen = emulate(name)
        except subprocess.SubprocessError as e:
            return [f"BROKEN: {e}"]
        if name == HELD_UP:
            return [said] if (said := loses_and_says_so(seen)) else []
        return failures(seen)

    names = [HELD_UP, *(name for name, _, _ in SABOTAGE)]
    with ThreadPoolExecutor(6) as pool:
        results = dict(zip(names, pool.map(attempt, names), strict=True))
    held_up = results.pop(HELD_UP)
    verdict = f"FAIL {held_up}" if held_up else "PASS"
    print(f"{verdict}  held up for 90 ms, it says exactly what it lost")
    for name, found in results.items():
        bad = not found or found[0].startswith("BROKEN")
        print(f"{'MISSED' if bad else 'caught'}  {name:22} {found[0] if found else ''}")
    caught = sum(bool(f) and not f[0].startswith("BROKEN") for f in results.values())
    print(f"{caught} of {len(results)} caught")
    return caught == len(results) and not held_up


def main() -> None:
    if "--sabotage" in sys.argv:
        sys.exit(not sabotage())
    build()
    found = failures(emulate())
    for name in CHECKS:
        why = [f for f in found if f.startswith(name)]
        print(f"FAIL  {why[0]}" if why else f"PASS  {name}")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
