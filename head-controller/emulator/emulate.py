"""Run the head's real main loop on an emulated board, and check what its pins did.

The simulator tests the decisions. This tests the wiring of them: both serial ports
busy at once, the one-wire bus, the lights' signal, the eyebrows' pulses, the
watchdog and the way into update mode. The emulator only understands the Pico's older
chip, so nothing here is special to the RP2350.

    pixi run emulate-head             # needs arm-none-eabi-gcc, and Node 22.18+
    pixi run emulate-head --sabotage  # breaks the wiring on purpose, to test the checks
"""

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from emulated import Emulator, Seen, failures, report, sabotage, with_mistakes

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
MAIN = HERE.parent / "firmware" / "head.cpp"
HEAD = Emulator(HERE, "head.mjs")

BUSY, UPDATING, HANG, UPDATE, END = 2800, 3800, 4000, 5200, 5400  # ms
WANTED = (5, 3, 20)  # nod, roll, turn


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
    assert abs(statuses(seen, 1000, 2000)[-1].supply_mv - 5000) < 30


def check_eyebrows(seen: Seen) -> None:
    """Each is placed when the Pi first speaks, and moved once when it's BUSY."""
    for side, us in enumerate((1600, 1450)):
        pulses = seen["brows"][side]
        placed = [p for p in pulses if p["ms"] < BUSY]
        moved = [p for p in pulses if p["ms"] >= BUSY]
        for some, began, width in ((placed, 300, 1500), (moved, BUSY, us)):
            # The other may go first, for 0.2 s. Then 0.5 s of pulses, 50 a second.
            assert began <= some[0]["ms"] < began + 300, "limp until it's asked"
            assert 24 <= len(some) <= 26, "and limp again once it's there"
            wrong = [p for p in some if abs(p["us"] - width) >= 2]
            assert not wrong, f"every pulse is whole, the first and last too: {wrong}"
            gaps = [b["ms"] - a["ms"] for a, b in zip(some, some[1:], strict=False)]
            assert all(abs(g - 20) < 0.1 for g in gaps), "50 a second"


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
    "lights and supply on the right pins": check_pins,
    "eyebrows: whole pulses, and none once they're still": check_eyebrows,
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
    (
        "brows_never_let_go",
        "    pwm_set_gpio_level(kBrowLeft, out.brow_us[0]);",
        "    if (out.brow_us[0]) pwm_set_gpio_level(kBrowLeft, out.brow_us[0]);",
    ),
    (
        "brow_starts_in_mid_pulse",
        "    pwm_set_gpio_level(kBrowLeft, out.brow_us[0]);",
        "    static uint16_t was = 0;\n"
        "    if (out.brow_us[0]) pwm_set_gpio_level(kBrowLeft, out.brow_us[0]);\n"
        "    gpio_set_outover(kBrowLeft, out.brow_us[0] ? 0u : 2u);\n"
        "    if (out.brow_us[0] && !was) pwm_set_counter(1, 800);\n"
        "    was = out.brow_us[0];",
    ),
    ("no_watchdog", "  watchdog_enable(kWatchdogMs, true);", ""),
    ("forgets_the_update", "watchdog_hw->scratch[0] = out.kept.updating", "(void)0"),
    ("slow_loop", "    watchdog_update();", "    watchdog_update(); busy_wait_ms(95);"),
]


def broken() -> dict[str, str]:
    found = with_mistakes(MAIN, SABOTAGE)
    # The interrupt is there for a loop that's held up. With it, nothing is lost.
    # Without it, bytes are.
    feed = "    watchdog_update();"
    held_up = f"{feed}\n    if (now % 500 == 0) busy_wait_ms(6);"
    found |= with_mistakes(MAIN, [(HELD_UP, feed, held_up)])
    name = "held_up_and_no_interrupt"
    found[name] = found[name].replace("uart_set_irqs_enabled(uart, true, false)", "")
    found[name] = found[name].replace(feed, held_up)
    return found


def notices() -> bool:
    HEAD.build(broken())
    lost = failures(HEAD.run(script(), program=HELD_UP), CHECKS)
    print(
        f"{f'FAIL {lost}' if lost else 'PASS'}  a loop held up for 6 ms loses nothing"
    )
    names = [name for name, _, _ in SABOTAGE]
    caught = sabotage(
        names, lambda name: failures(HEAD.run(script(), program=name), CHECKS)
    )
    return caught and not lost


def main() -> None:
    if "--sabotage" in sys.argv:
        sys.exit(not notices())
    HEAD.build()
    sys.exit(not report(HEAD.run(script()), CHECKS))


if __name__ == "__main__":
    main()
