"""Run the head's real main loop on an emulated board, and check what its pins did.

The simulator tests the decisions. This tests the wiring of them: both serial ports
busy at once, the one-wire bus, the lights' signal, the eyebrows' pulses, the
watchdog and the way into update mode. The emulator only understands the Pico's older
chip, so nothing here is special to the RP2350.

    pixi run emulate-head             # needs arm-none-eabi-gcc, and Node 22.18+
    pixi run emulate-head --sabotage  # breaks the wiring on purpose, to test the checks
"""

import json
import subprocess
import sys
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from robin.head_link import (
    LIGHTS,
    Command,
    HeadProtocol,
    Joint,
    Show,
    Sign,
    State,
    Status,
)

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
MAIN = HERE.parent / "firmware" / "head.cpp"
NODE = HERE.parents[1] / "safety-controller" / "emulator"  # the emulator, from npm

BUSY, UPDATING, HANG, UPDATE, END = 2800, 3800, 4000, 5200, 5400  # ms
WANTED = (5, 3, 20)  # nod, roll, turn
Seen = dict[str, Any]


def script() -> dict[str, Any]:
    """A Pi that takes hold of the neck, then talks without a pause while the head and
    both eyebrows move, then says that it's updating. Then the program hangs."""
    now = 0.0
    pi = HeadProtocol(clock=lambda: now, first=1)
    calm = Command(
        hold=True,
        speed=(60, 60, 60),
        signs=Sign.EARS | Sign.EYES,
        lights=((40, 20, 0),) * LIGHTS,
    )
    sent: list[dict[str, Any]] = []
    ms = 300.0
    while ms < HANG:
        now = ms / 1000
        c, wait = calm, 20.0
        if ms >= UPDATING:
            c = Command(hold=True, angle=WANTED, brow=(10, -5), show=Show.UPDATING)
        elif ms >= BUSY:
            c = Command(
                hold=True,
                angle=WANTED,
                speed=calm.speed,
                brow=(10, -5),
                signs=calm.signs,
                lights=calm.lights,
            )
        packet = pi.command(c)
        if BUSY <= ms < UPDATING:
            wait = len(packet) * 10 / 115.2  # the next follows straight on
        sent.append({"ms": ms, "hex": packet.hex()})
        ms += wait
    return {"pi": sent, "hang": HANG, "update": UPDATE, "end": END}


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
    quiet = {"check": True, "stdout": subprocess.DEVNULL}
    subprocess.run(["cmake", "-B", BUILD, "-G", "Ninja", "-S", HERE], **quiet)
    subprocess.run(["cmake", "--build", BUILD], **quiet)
    subprocess.run(["npm", "ci", "--silent"], cwd=NODE, check=True)


def emulate(name: str = "emulated") -> Seen:
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump(script(), file)
        file.flush()
        bootrom = BUILD / "_deps" / "rp2040js-src" / "demo" / "bootrom.ts"
        done = subprocess.run(
            ["node", HERE / "head.mjs", BUILD / f"{name}.bin", bootrom, file.name],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    return json.loads(done.stdout)


def statuses(seen: Seen, start: float, end: float) -> list[Status]:
    pi = HeadProtocol()
    packets = [p for p in seen["pi"] if start <= p["ms"] < end]
    found = [s for p in packets for s in pi.feed(bytes.fromhex(p["hex"]))]
    assert len(found) == len(packets), "every status arrives whole"
    return found


def pictures(seen: Seen, start: float, end: float) -> list[list[tuple[int, ...]]]:
    """What the lights were sent. NeoPixels take green, red, blue."""
    found: list[list[tuple[int, ...]]] = []
    for s in seen["strips"]:
        if start <= s["ms"] < end:
            assert len(s["bits"]) == LIGHTS * 24, "every picture is whole"
            data = int(s["bits"], 2).to_bytes(LIGHTS * 3, "big")
            grb = [data[i : i + 3] for i in range(0, len(data), 3)]
            found.append([(r, g, b) for g, r, b in grb])
    return found


def check_ports(seen: Seen) -> None:
    said = statuses(seen, 0, HANG)
    assert len(said) >= 75, "a status every 50 ms"
    assert all(
        (b.seq - a.seq) & 0xFFFF == 1 for a, b in zip(said, said[1:], strict=False)
    )
    assert said[2].state == State.NO_PI
    busy = statuses(seen, BUSY + 100, UPDATING)
    assert all(s.state == State.AWAKE for s in busy)
    assert busy[-1].rejected == 0 and busy[-1].bus_errors == 0
    sent = [c["ms"] for c in script()["pi"] if c["ms"] < UPDATING]
    due = sum(ms < UPDATING - 60 for ms in sent)
    assert due - 5 <= busy[-1].last_command <= len(sent), "it keeps up with the Pi"
    assert seen["overrun"] == [0, 0], "no byte finds a full queue"
    assert "lost 0 from the Pi and 0 from the servos" in seen["usb"], seen["usb"]


def check_servos(seen: Seen) -> None:
    assert seen["talkedOver"] == 0, "it lets go of the wire while a servo answers"
    assert seen["garbled"] == 0
    s = statuses(seen, UPDATING - 100, UPDATING)[-1]
    assert s.joints == (Joint.HOLDING,) * 3 and not s.causes
    assert all(abs(a - b) < 0.3 for a, b in zip(s.angle, WANTED, strict=True)), s.angle
    turned = int.from_bytes(bytes(seen["servos"][2][132:136]), "little")
    assert abs((turned - 2048) * 360 / 4096 - WANTED[2]) < 0.3
    for servo in seen["servos"]:
        assert servo[11] == 5, "in the mode that limits its current"
    busy = [g["ms"] for g in seen["goals"] if g["id"] == 1 and BUSY < g["ms"] < HANG]
    assert len(busy) >= 46, "new goals every 25 ms, however busy the Pi keeps it"


def check_pins(seen: Seen) -> None:
    shown = pictures(seen, 1000, UPDATING)
    assert len(shown) > 100
    eyes, mouth = shown[-1][:16], shown[-1][16:]
    assert all(any(light) for light in eyes), "his eyes are lit"
    for end in (mouth[0], mouth[-1]):
        assert end[2] > end[0], "and both ends of his mouth are blue"
    own = pictures(seen, 0, 250)
    assert own and own[-1] != shown[-1], "a face of its own until the Pi speaks"
    for side, us in enumerate((1600, 1450)):
        pulses = seen["brows"][side]
        assert not [p for p in pulses if p["ms"] < 280], "limp until the Pi speaks"
        steady = [p for p in pulses if BUSY + 700 < p["ms"] < HANG]
        assert len(steady) >= 20
        assert all(abs(p["us"] - us) < 2 for p in steady), steady[:2]
        gaps = [b["ms"] - a["ms"] for a, b in zip(steady, steady[1:], strict=False)]
        assert all(abs(g - 20) < 0.1 for g in gaps), "50 a second"
    assert abs(statuses(seen, 1000, 2000)[-1].supply_mv - 5000) < 30


def check_hang(seen: Seen) -> None:
    assert len(seen["watchdog"]) == 1, "a hung program is restarted, once"
    assert 95 < seen["watchdog"][0] - HANG < 106
    after = statuses(seen, HANG + 120, UPDATE)
    assert after[0].uptime_ms < 100
    assert all(s.showing == Show.UPDATING for s in after), "it remembers the update"
    assert after[-1].joints == (Joint.HOLDING,) * 3
    on = [t for t in seen["torque"] if t["on"]]
    assert len(on) == len(seen["torque"]) == 3, "and never drops the head"
    assert "since a crash" in seen["usb"]


def check_update(seen: Seen) -> None:
    assert seen["update"] is not None, "it can be put in update mode over USB"
    assert seen["update"] - UPDATE < 100


CHECKS: dict[str, Callable[[Seen], None]] = {
    "both serial ports at once, and nothing is lost": check_ports,
    "three servos on one wire, never talked over": check_servos,
    "lights, eyebrows and supply on the right pins": check_pins,
    "a hung program is restarted, and the head stays up": check_hang,
    "update mode, over USB": check_update,
}

HELD_UP = "held_up"  # not sabotage: this one must pass
SABOTAGE = [
    ("pi_tx_pin", "kPiTx = 0", "kPiTx = 12"),
    ("pi_rx_pin", "kPiRx = 1;", "kPiRx = 13;"),
    ("brows_swapped", "kBrowLeft = 2, kBrowRight = 3", "kBrowLeft = 3, kBrowRight = 2"),
    ("bus_tx_pin", "kBusTx = 4", "kBusTx = 8"),
    ("bus_rx_pin", "kBusRx = 5", "kBusRx = 9"),
    ("bus_send_pin", "kBusSend = 6", "kBusSend = 10"),
    ("lights_pin", "kLights = 7", "kLights = 8"),
    ("supply_pin", "kSupply = 26", "kSupply = 27"),
    ("baud", "kBaud = 115200", "kBaud = 57600"),
    ("deaf_to_pi", "uart_set_irqs_enabled(uart, true, false)", "(void)0"),
    ("keeps_the_wire", "  let_go();\n}\n\n// ---- the lights", "}\n\n// ----"),
    ("lets_go_early", "  uart_tx_wait_blocking(uart1);", "  //"),
    (
        "held_up_and_no_interrupt",
        "  size_t take(uint8_t* to, size_t most) {\n",
        "  size_t take(uint8_t* to, size_t most) {\n    hear();\n",
    ),
    ("half_the_lights", "nullptr, head::kLights, false", "nullptr, 12, false"),
    ("brow_rate", "20'000 - 1", "10'000 - 1"),
    ("no_watchdog", "  watchdog_enable(kWatchdogMs, true);", ""),
    ("forgets_the_update", "watchdog_hw->scratch[0] = out.kept.updating", "(void)0"),
    ("slow_loop", "    watchdog_update();", "    watchdog_update(); busy_wait_ms(95);"),
]


def broken() -> dict[str, str]:
    text = MAIN.read_text()
    found: dict[str, str] = {}
    for name, old, new in SABOTAGE:
        assert text.count(old) == 1, f"{name}: {text.count(old)} places to break"
        found[name] = text.replace(old, new)
    # The interrupt is there for a loop that's held up. With it, nothing is lost.
    # Without it, bytes are.
    held_up = "    watchdog_update();\n    if (now % 500 == 0) busy_wait_ms(6);"
    found[HELD_UP] = text.replace("    watchdog_update();", held_up)
    name = "held_up_and_no_interrupt"
    found[name] = found[name].replace("uart_set_irqs_enabled(uart, true, false)", "")
    found[name] = found[name].replace("    watchdog_update();", held_up)
    return found


def failures(seen: Seen) -> list[str]:
    found: list[str] = []
    for name, check in CHECKS.items():
        try:
            check(seen)
        except (AssertionError, IndexError) as e:
            found.append(f"{name}: {str(e).splitlines()[0] if str(e) else 'failed'}")
    return found


def sabotage() -> bool:
    build(broken())

    def attempt(name: str) -> list[str]:
        try:
            return failures(emulate(name))
        except subprocess.SubprocessError as e:
            return [f"BROKEN: {e}"]

    names = [HELD_UP, *(name for name, _, _ in SABOTAGE)]
    with ThreadPoolExecutor(6) as pool:
        results = dict(zip(names, pool.map(attempt, names), strict=True))
    held_up = results.pop(HELD_UP)
    verdict = f"FAIL {held_up}" if held_up else "PASS"
    print(f"{verdict}  a loop held up for 6 ms loses nothing")
    for name, found in results.items():
        bad = not found or found[0].startswith("BROKEN")
        print(f"{'MISSED' if bad else 'caught'}  {name:26} {found[0] if found else ''}")
    caught = sum(bool(f) and not f[0].startswith("BROKEN") for f in results.values())
    print(f"{caught} of {len(results)} caught")
    return caught == len(results) and not held_up


def main() -> None:
    if "--sabotage" in sys.argv:
        sys.exit(not sabotage())
    build()
    seen = emulate()
    for name, check in CHECKS.items():
        check(seen)
        print(f"PASS  {name}")


if __name__ == "__main__":
    main()
