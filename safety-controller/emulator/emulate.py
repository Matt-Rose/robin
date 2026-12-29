"""Run the real main loop on an emulated Pico, and check what its pins did.

The simulator tests the decisions. This tests the wiring of them: the relay's pulse, the
RS485 line, the USB port, the lights' signal and the watchdog. The sensor code can't run
here (see fake_sensors.cpp), so only hardware will test that.

    pixi run emulate        # needs arm-none-eabi-gcc, and Node 22.18 or later
"""

import json
import subprocess
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from robin.safety_link import Ahead, Hazard, Part, Protocol, Report, State, decode

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
TROUBLE = 2900  # ms, when pico.mjs presses the bumper or hangs the code

GREEN, AMBER, RED, OFF = (0, 32, 0), (36, 14, 0), (44, 0, 0), (0, 0, 0)


def build() -> None:
    subprocess.run(["cmake", "-B", BUILD, "-G", "Ninja", "-S", HERE], check=True)
    subprocess.run(["cmake", "--build", BUILD], check=True)
    subprocess.run(["npm", "ci", "--silent"], cwd=HERE, check=True)


ASKS = 2550  # ms, when the Pi begins to ask what's in front of him


def commands(tell: bool) -> list[dict[str, Any]]:
    """A Pi that connects, arms at 1.3 s, and drives at 2.2 s. All along it asks what
    the depth sensors see. If `tell`, also what's in front of him, from ASKS on."""
    pi = Protocol(clock=lambda: 0.0)
    pi.report(wifi=Report.OK, mac=Report.TROUBLE, claude=Report.DOWN)
    sent: list[dict[str, Any]] = []
    for ms in range(1000, 3400, 20):
        speed = 200 if ms >= 2200 else 0
        pi.tell_ahead = tell and ms >= ASKS
        packet = pi.command(speed, speed, enable=ms >= 1300, show_depth=True)
        sent.append({"ms": ms, "hex": packet.hex()})
    return sent


def emulate(scenario: str) -> dict[str, Any]:
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump(commands(scenario == "ahead"), file)
        file.flush()
        bootrom = BUILD / "_deps" / "rp2040js-src" / "demo" / "bootrom.ts"
        program = ["node", HERE / "pico.mjs", BUILD / "emulated.bin", bootrom]
        done = subprocess.run(
            [*program, file.name, scenario],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    return json.loads(done.stdout)


def colours(bits: str) -> list[tuple[int, int, int]]:
    """NeoPixels take green, red, blue."""
    data = int(bits, 2).to_bytes(len(bits) // 8, "big")
    return [(data[i + 1], data[i], data[i + 2]) for i in range(0, len(data), 3)]


def check_bump(seen: dict[str, Any]) -> None:
    frames = seen["frames"]
    assert all(f["good"] for f in frames), "every motor frame has a good checksum"
    assert frames[0]["brake"] and frames[0]["ms"] < 5, (
        "brakes first thing after a reset"
    )
    assert {f["id"] for f in frames} == {1, 2}
    driving = [f for f in frames if 2700 < f["ms"] < TROUBLE]  # up to speed
    assert len(driving) > 20
    assert all(f["rpm"] == (37 if f["id"] == 1 else -37) for f in driving), driving[:2]
    assert seen["talkedOver"] == 0, "never talks while a motor is answering"

    edges = seen["relayEdges"]
    assert 1300 < edges[0] < 1330, "no pulse until the Pi enables it"
    assert 300 < edges[1] - edges[0] < 330, "one long one, until the relay lets go"
    steady = [e for e in edges if 1700 < e < TROUBLE]
    assert 235 <= len(steady) <= 245, "100 Hz: two edges every 10 ms"
    assert edges[-1] < TROUBLE + 6, "the pulse ends within a tick of the bump"
    after = [f for f in frames if f["ms"] > TROUBLE + 6]
    assert after and all(f["brake"] for f in after), "and both motors are braked"

    pi = Protocol()
    statuses = pi.feed(bytes.fromhex(seen["usb"]))
    assert len(statuses) > 50, "the Pi hears back"
    states = [s.state for s in statuses]
    order = [s for i, s in enumerate(states) if i == 0 or s != states[i - 1]]
    assert order == [State.PARKED, State.ARMING, State.RUN, State.STOPPED]
    assert statuses[-1].causes == Hazard.BUMP_LEFT and statuses[-1].rejected == 0
    started = next(s.uptime_ms for s in statuses if s.state == State.RUN)
    assert started - edges[1] >= 500, "nor does it start before the hold is full"
    powered = [s for s in statuses if s.state == State.RUN]
    assert all(abs(s.relay_mv - 13200) < 60 for s in powered), "it reads the supply"
    assert abs(statuses[-1].release_ms - 300) < 15, "and times the relay letting go"
    assert statuses[-1].relay_mv < 60 and statuses[-1].bad_releases == 0
    assert seen["kept"] == 0x52424E00, "the count is where a crash can't reach it"

    whole = [s for s in seen["strips"] if len(s["bits"]) == 24 * 8]
    assert len(whole) >= len(seen["strips"]) - 1, "every strip is complete"
    running = colours([s for s in whole if s["ms"] < TROUBLE][-1]["bits"])
    stopped = colours(whole[-1]["bits"])
    assert running[0] == GREEN and running[2:] == [GREEN] * 4 + [AMBER, RED]
    assert stopped[2:4] == [RED, OFF], "the bump shows on the sensors' light"
    assert len({colours(s["bits"])[1] for s in whole}) > 10, "light 2 swells and fades"


def check_view(seen: dict[str, Any]) -> None:
    """What the depth sensors see is shown while he's parked, and nothing runs late."""
    sent = [p for p in bytes.fromhex(seen["usb"]).split(b"\0") if p]
    pi = Protocol()
    rows, parked = [0, 0], True
    for packet in sent:
        for s in pi.feed(packet + b"\0"):
            parked = s.state == State.PARKED
        rows[not parked] += (decode(packet) or b"\0")[0] == 3
    assert rows[0] >= 32, "both sensors, twice over"
    assert rows[1] == 0, "and none once he arms"
    assert set(pi.depth) == {Part.DEPTH_UP, Part.DEPTH_DOWN}
    down, up = pi.depth[Part.DEPTH_DOWN], pi.depth[Part.DEPTH_UP]
    assert down.used[7][0] < 300 < down.used[0][0], "the floor is nearest at the bottom"
    assert up.used[0][0] == 3000, "and the other looks up"

    # This chip is slower than the real one: it has to do its sums without the hardware
    # for them. So what counts is that asking makes no difference.
    frames = [f["ms"] for f in seen["frames"]]  # one in every loop
    gaps = [(b, b - a) for a, b in zip(frames, frames[1:], strict=False)]
    asked = max(gap for at, gap in gaps if 1050 < at < 1300)
    before = max(gap for at, gap in gaps if 500 < at < 1000)
    print(f"      longest between loops: {before:.2f} ms unasked, {asked:.2f} asked")
    assert asked < before + 0.3, "parked and asked, the loop still keeps time"


def check_ahead(seen: dict[str, Any]) -> None:
    """What's in front of him is told while he drives, and nothing runs late for it."""
    pi = Protocol()
    told: list[Ahead] = []
    for packet in bytes.fromhex(seen["usb"]).split(b"\0"):
        for s in pi.feed(packet + b"\0"):
            assert s.state != State.STOPPED
        if a := Ahead.parse(decode(packet) or b"\0"):
            told.append(a)
    assert told and all(a.uptime_ms > ASKS - 100 for a in told)
    each = (TROUBLE - ASKS) / 60  # its pretend sensors have a new picture every 60 ms
    for part in (Part.DEPTH_UP, Part.DEPTH_DOWN):
        numbers = [a.number for a in told if a.part == part]
        assert len(numbers) >= each and len(set(numbers)) == len(numbers)
        assert all(c.open for c in pi.ahead[part].columns), "a flat floor and no more"

    frames = [f["ms"] for f in seen["frames"]]
    gaps = [(b, b - a) for a, b in zip(frames, frames[1:], strict=False)]
    before = max(gap for at, gap in gaps if 2250 < at < ASKS)
    asked = max(gap for at, gap in gaps if ASKS + 20 < at < 3350)
    print(f"      longest between loops: {before:.2f} ms unasked, {asked:.2f} asked")
    assert asked < before * 1.1, "driving and asked, the loop still keeps time"


def check_hang(seen: dict[str, Any]) -> None:
    assert seen["relayEdges"][-1] < TROUBLE + 1, (
        "a hung program stops pulsing the relay"
    )
    assert seen["watchdog"] is not None, "and the watchdog resets it"
    assert 45 < seen["watchdog"] - TROUBLE < 56


def check_cut(seen: dict[str, Any]) -> None:
    """The stop button's wire was never connected."""
    statuses = Protocol().feed(bytes.fromhex(seen["usb"]))
    assert len(statuses) > 50 and Hazard.STOP_BUTTON in statuses[-1].hazards
    assert {s.state for s in statuses} <= {State.PARKED, State.STOPPED}
    assert not seen["relayEdges"], "the relay is never pulsed"
    assert seen["frames"] and all(f["brake"] for f in seen["frames"])


def check_snap(seen: dict[str, Any]) -> None:
    """It breaks while he's driving."""
    statuses = Protocol().feed(bytes.fromhex(seen["usb"]))
    assert State.RUN in {s.state for s in statuses}
    assert statuses[-1].state == State.STOPPED
    assert statuses[-1].causes == Hazard.STOP_BUTTON
    assert seen["relayEdges"][-1] < TROUBLE + 6
    after = [f for f in seen["frames"] if f["ms"] > TROUBLE + 6]
    assert after and all(f["brake"] for f in after)


CHECKS: dict[str, tuple[Callable[[dict[str, Any]], None], str]] = {
    "bump": (check_bump, "drives, reports, and stops on a bump"),
    "view": (check_view, "shows what the depth sensors see, only while parked"),
    "ahead": (check_ahead, "tells what's in front of him while he drives"),
    "hang": (check_hang, "a hung program lets go of the relay, and is reset"),
    "cut": (check_cut, "without the stop button's wire, it never arms"),
    "snap": (check_snap, "if that wire breaks on the move, it stops"),
}


def main() -> None:
    build()
    with ThreadPoolExecutor() as pool:
        for name, seen in zip(CHECKS, pool.map(emulate, CHECKS), strict=True):
            check, what = CHECKS[name]
            check(seen)
            print(f"PASS  {what}")


if __name__ == "__main__":
    main()
