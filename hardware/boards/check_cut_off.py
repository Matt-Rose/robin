"""Does the power board cut off a low battery, and stay off?

It takes the wiring from the maker's files, puts each part's value on it, and runs it in
`ngspice` with a battery, a switch and a load around it. The parts are models, so this
is an estimate. The bench tests are in the hardware's own notes.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from check_circuit import joined_pins
from maker_files import MakerFiles

RESISTORS = {
    "R10": 1e3,
    "R11": 4.7e3,
    "R12": 10e3,
    "R13": 100e3,
    "R14": 33.2e3,
    "R14B": 1e3,
    "R15": 10e3,
    "R16": 10e3,
    "R17": 1e3,
    "R18": 100e3,
    "R19": 1e3,
    "R24": 1e6,
    "RL1": 1.5e3,
    "RL2": 1.5e3,
}
CAPACITORS = {"C6": 2.2e-6, "C7": 47e-6, "C13": 47e-6}
DIODES = {"D7": "clamp", "D8": "clamp", "D10": "small", "D11": "small"}

# What the board's wires are called where the world around it joins them.
OUTSIDE = {
    "J11.1": "out",
    "J11.3": "in",
    "J11.4": "0",
    "J11.5": "motors",
    "J12.1": "lamp_on",
    "J12.2": "lamp_motors",
    "TP1.1": "test",
}

# The TL431's pin takes 2 uA below its threshold and clamps just above it. TI's own
# model doesn't clamp, and hides that the pin swallows the start pulse. Its cathode
# sinks current once the pin is over 2.495 V, and can't go below 2 V.
TL431 = """
bref {ref} {anode} i=2e-6*(0.5+0.5*tanh((v({ref})-1.2)/0.2))
+ + (v({ref})>2.499 ? (v({ref})-2.499)/200 : 0)
bk {cathode} {anode} i=(0.5+0.5*tanh((v({cathode})-2.0)/0.05))
+ *(0.15e-3*(0.5+0.5*tanh((v({ref})-1.8)/0.2)) + min(0.1, 1.2*max(0,v({ref})-2.495)))
"""

# The on/off switch has two contacts: one joins the battery, and when it's off the other
# empties the board through 100 ohms. The load is the Pi's and the 5 V supply's
# converters: capacitors, and a constant power above 7 V.
AROUND = """
vbattery b0 0 {battery}
rbattery b0 b1 0.09
vswitch on 0 {switch}
bswitch off 0 v=1-v(on)
son b1 in on 0 contact
soff in empty off 0 contact
rempty empty 0 100
rcapacitors out c 0.02
ccapacitors c 0 2000e-6
bload out 0 i=1e-4*tanh(v(out))
+ + (0.5+0.5*tanh((v(out)-7)/0.1))*{watts}/max(v(out),3)
dlamp1 lamp_on 0 lamp
dlamp2 lamp_motors 0 lamp
rmotors motors 0 1meg
vtouch touch 0 {touch}
stouch test 0 touch 0 contact
.model contact sw(vt=0.5 vh=0.01 ron=5m roff=100meg)
.model irf4905 vdmos pchan vto=-3.0 kp=22 rd=6m rs=5m rg=2 cgs=3.2n cgdmax=1.5n
+ cgdmin=0.2n a=1 cjo=2n is=1e-12 rb=5m
.model small d(is=4.35n n=1.906 rs=0.65 cjo=0.7p)
.model clamp d(is=1e-14 bv=18 ibv=1m rs=0.05)
.model lamp d(is=1e-18 n=2 rs=5)
.options method=gear reltol=1e-3 abstol=1e-9 itl4=200
"""


def wiring() -> str:
    """The board itself, as ngspice wants it."""
    wire = {}
    for i, pins in enumerate(joined_pins(MakerFiles("power-board"))):
        name = next((OUTSIDE[pin] for pin in pins if pin in OUTSIDE), f"n{i}")
        wire.update(dict.fromkeys(pins, name))
    lines = [f"mq2 {wire['Q2.2']} {wire['Q2.1']} {wire['Q2.3']} irf4905"]
    for ref, value in {**RESISTORS, **CAPACITORS}.items():
        lines.append(f"{ref} {wire[f'{ref}.1']} {wire[f'{ref}.2']} {value:g}")
    for ref, model in DIODES.items():  # pin 1 is the end with the ring
        lines.append(f"{ref} {wire[f'{ref}.2']} {wire[f'{ref}.1']} {model}")
    u4 = {"ref": wire["U4.1"], "anode": wire["U4.2"], "cathode": wire["U4.3"]}
    return "\n".join(lines) + TL431.format(**u4)


def run(
    board: str,
    *,
    battery: str,
    switch: str = "0 0 10m 0 10.01m 1",
    touch: str = "0 0",
    watts: float = 15,
    seconds: float = 3,
    step: str = "0.2m",
) -> dict[str, np.ndarray]:
    """Battery, switch and touch are pairs of a time and a value: volts, or 1 for on."""
    around = AROUND.format(
        battery=f"PWL({battery})",
        switch=f"PWL({switch})",
        touch=f"PWL({touch})",
        watts=watts,
    )
    with tempfile.TemporaryDirectory() as folder:
        answer = Path(folder) / "answer.txt"
        deck = Path(folder) / "deck.cir"
        deck.write_text(
            f"* the power board\n{board}{around}.tran {step} {seconds} uic\n"
            f".control\nrun\nwrdata {answer} v(in) v(out) i(vbattery)\n.endc\n.end\n"
        )
        ran = subprocess.run(
            ["ngspice", "-b", str(deck)], capture_output=True, text=True, timeout=300
        )
        assert answer.exists(), ran.stdout[-600:] + ran.stderr[-800:]
        table = np.loadtxt(answer)
    # ngspice writes the time again before each column.
    names = {"time": 0, "in": 1, "out": 3, "current": 5}
    return {name: table[:, column] for name, column in names.items()}


def main() -> bool:
    board = wiring()

    def on(result: dict[str, np.ndarray]) -> bool:
        return bool(result["out"][-1] > 8)

    checks: dict[str, bool] = {}
    checks["starts at 13.2 V"] = on(run(board, battery="0 13.2"))
    checks["starts at 12.0 V"] = on(run(board, battery="0 12.0"))

    falling = "0 12.6 1 12.6 11 10.6"
    result = run(board, battery=falling, seconds=12, step="1m", watts=8)
    opened = np.argmax((result["time"] > 1) & (result["out"] < 8))
    volts = np.interp(result["time"][opened] - 0.02, result["time"], result["in"])
    checks[f"opens at 11.1 to 11.3 V: at {volts:.2f}"] = bool(11.1 <= volts <= 11.3)

    flat_then_back = "0 12.6 1 12.6 1.3 10.6 3 10.6 3.2 14.4"
    result = run(board, battery=flat_then_back, seconds=12, step="2m", watts=8)
    checks["stays off when the battery springs back to 14.4 V"] = not on(result)
    drawn = -1000 * result["current"][-1]
    checks[f"draws under 0.05 mA after that: {drawn:.3f}"] = bool(drawn < 0.05)

    touched = "0 0 1.5 0 1.501 1 1.9 1 1.901 0"
    result = run(board, battery="0 13.2", touch=touched, seconds=4, step="1m")
    checks["the test pad trips it"] = not on(result)

    flat_then_charged = "0 12.6 1 12.6 1.3 10.6 2 10.6 2.1 12.6"
    for off in (0.1, 0.5, 2):
        result = run(
            board,
            battery=flat_then_charged,
            switch=f"0 0 10m 0 10.01m 1 3 1 3.0001 0 {3 + off} 0 {3.0001 + off} 1",
            seconds=off + 6,
            step="1m",
        )
        checks[f"comes back after {off} s switched off"] = on(result)

    for what, good in checks.items():
        print("right:" if good else "WRONG:", what)
    return all(checks.values())


if __name__ == "__main__":
    sys.exit(not main())
