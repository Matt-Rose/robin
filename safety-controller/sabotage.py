"""Break each rule on purpose, one at a time, and check that a unit test notices.

    pixi run sabotage            # all of them
    pixi run sabotage lights     # those with "lights" in the name

A test that can't fail proves nothing. This is how two acknowledgement tests were caught
passing for the wrong reason (LESSONS.md). Add a line here with every new rule.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = "safety-controller/core/controller.cpp"
LIGHTS = "safety-controller/core/lights.cpp"
PROTOCOL = "safety-controller/core/protocol.cpp"
CONFIG = "safety-controller/core/config.hpp"
LINK = "src/robin/safety_link.py"

# (what is broken, file, original text, replacement)
SABOTAGE: list[tuple[str, str, str, str]] = [
    ("left bump ignored", CORE, "if (in.bump_left) h |= kBumpLeft;", ""),
    ("right bump ignored", CORE, "if (in.bump_right) h |= kBumpRight;", ""),
    ("stop button ignored", CORE, "if (in.stop_button) h |= kStopButton;", ""),
    ("charger ignored", CORE, "if (in.charger) h |= kCharger;", ""),
    (
        "lost link ignored",
        CORE,
        "if (link_age_ > cfg_.link_timeout) h |= kLinkLost;",
        "",
    ),
    ("silent drop sensor ignored", CORE, "h |= kFloorSilent;", "{}"),
    ("silent depth sensor ignored", CORE, "h |= kDepthSilent;", "{}"),
    (
        "silent motor ignored",
        CORE,
        "if (state_ == State::Run && m.age > cfg_.motor_timeout) h |= kMotorSilent;",
        "",
    ),
    ("motor fault ignored", CORE, "      h |= kMotorFault;", "      {}"),
    ("runaway ignored", CORE, "h |= kRunaway;", "{}"),
    ("late loop ignored", CORE, "if (dt > cfg_.loop_late) h |= kLoopLate;", ""),
    ("welded relay ignored", CORE, "    h |= kRelayStuck;", "    {}"),
    (
        "unreadable floor accepted",
        CORE,
        "if (floor_miss_[i] >= cfg_.floor_misses) floor_bad_[i] = true;",
        "",
    ),
    ("distant floor accepted", CORE, "off > cfg_.floor_far ||", ""),
    (
        "sensor behind a wheel missing",
        CONFIG,
        "{true, false, 66},    // 6",
        "{},  // 6",
    ),
    ("repeated message accepted", CORE, "if (any_cmd_ && c.seq == cmd_.seq)", "if (0)"),
    ("command checksum unchecked", PROTOCOL, "crc16(d, 11) ==", "true ||"),
    ("motor checksum unchecked", PROTOCOL, "if (crc8_maxim(f, 9) != f[9])", "if (0)"),
    ("clears on any number", CORE, "cmd_.ack == stop_id_ && in_state_", "in_state_"),
    ("clears while enabled", CORE, "c.ack && !c.enable &&", "c.ack &&"),
    ("clears while moving", CORE, "!c.enable && c.still();", "!c.enable;"),
    ("clears at once", CORE, "in_state_ >= cfg_.stop_dwell", "true"),
    ("clears while blocked", CORE, "!(hazards_ & ~kDirectional)) {", "true) {"),
    ("always overruled", CORE, "overruled_ = cmd_.overrule;", "overruled_ = true;"),
    ("never overruled", CORE, "overruled_ = cmd_.overrule;", "overruled_ = false;"),
    (
        "overruling covers other sensors",
        CORE,
        "trouble = hazards_ & ~tolerated_;",
        "trouble = hazards_ & ~(overruled_ ? kDirectional : tolerated_);",
    ),
    (
        "overruling clears the button",
        CORE,
        "!(hazards_ & ~kDirectional)) {",
        "(cmd_.overrule || !(hazards_ & ~kDirectional))) {",
    ),
    (
        "retreat can go forwards",
        CORE,
        "if (tolerated_ & front) v = fminf(v, 0);",
        "",
    ),
    ("retreat can turn", CORE, "      w = 0;\n    }", "    }"),
    ("recovery too fast", CORE, "if (fastest > cfg_.v_recover) {", "if (0) {"),
    ("recovery unlimited", CORE, "if (recover_left_ <= 0)", "if (0)"),
    ("starts on an old speed", CORE, "if (cmd_.still()) enter", "enter"),
    (
        "runs before the motors answer",
        CORE,
        "motor_[0].age <= cfg_.motor_timeout && motor_[1].age <= cfg_.motor_timeout",
        "true",
    ),
    (
        "no brake",
        CORE,
        "motor_brake(out.motor_tx, id);",
        "motor_speed(out.motor_tx, id, 0);",
    ),
    ("relay pulse never stops", CORE, "pin_ = power && !pin_;", "pin_ = !pin_;"),
    ("relay pulse is a level", CORE, "pin_ = power && !pin_;", "pin_ = power;"),
    (
        "outer wheel unlimited",
        CORE,
        "limit(fabsf(v) + fabsf(w), cfg_.v_forward",
        "limit(fabsf(v), cfg_.v_forward",
    ),
    (
        "reverse unlimited",
        CORE,
        "if (v < 0) limit(-v, cfg_.v_reverse, kLimSpeed);",
        "",
    ),
    ("forward limit raised", CONFIG, "v_forward = 250;", "v_forward = 300;"),
    ("edges ahead ignored", CORE, "if (v > 0 && edge_ahead_)", "if (0)"),
    ("obstacles ignored", CORE, "if (v > near) {", "if (0) {"),
    ("right motor backwards", CORE, "left_ : -right_", "left_ : right_"),
    (
        "ages wrap",
        CORE,
        "return age > UINT32_MAX - dt ? UINT32_MAX : age + dt;",
        "return age + dt;",
    ),
    (
        "crash forgotten",
        CORE,
        "if (watchdog_reset) stop(kWatchdog);",
        "(void)watchdog_reset;",
    ),
    (
        "no battery hysteresis",
        CORE,
        "battery_mv_ - cfg_.battery_hysteresis",
        "battery_mv_",
    ),
    (
        "stale battery trusted",
        CORE,
        "if (battery_age_ > cfg_.battery_timeout) {",
        "if (0) {",
    ),
    ("lights: stale stays green", LIGHTS, "if (!s.pi_heard) return no_news;", ""),
    ("lights: never pulses", LIGHTS, "phase = now % 2000;", "phase = 1000 + 0 * now;"),
    ("lights: forgets the cause", LIGHTS, "s.hazards | s.causes;", "s.hazards;"),
    ("lights: silent Pi ignored", LIGHTS, "!s.pi_heard ? kRed :", ""),
    (
        "lights: motor on wrong light",
        LIGHTS,
        "kMotorTrouble = kMotorSilent |",
        "kMotorTrouble =",
    ),
    ("lights: reports never expire", LINK, "if self._clock() < until:", "if True:"),
]


def attempt(item: tuple[str, str, str, str]) -> tuple[str, str, bool]:
    name, file, old, new = item
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch)
        skip = shutil.ignore_patterns("build", "firmware", "emulator", "__pycache__")
        for folder in ("src", "test", "safety-controller"):
            shutil.copytree(ROOT / folder, copy / folder, ignore=skip)
        shutil.copy(ROOT / "pyproject.toml", copy)
        target = copy / file
        text = target.read_text()
        if text.count(old) == 0:
            return name, "OUT OF DATE: that text is no longer in the code", False
        target.write_text(text.replace(old, new, 1))
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-x",
                "-p",
                "no:cacheprovider",
                "test/unit",
            ],
            cwd=copy,
            env={**os.environ, "PYTHONPATH": str(copy / "src")},
            capture_output=True,
            text=True,
        )
    if result.returncode == 0:
        return name, "SURVIVED: no test noticed", False
    failed = [x for x in result.stdout.splitlines() if x.startswith("FAILED")]
    if not failed:  # a compile error or an import error isn't a test noticing
        return name, "BROKEN: the tests never ran", False
    return name, failed[0].split("::")[1].split(" - ")[0], True


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    chosen = [s for s in SABOTAGE if wanted in s[0]]
    caught = 0
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for name, verdict, ok in pool.map(attempt, chosen):
            caught += ok
            print(f"{'caught ' if ok else 'MISSED '} {name:34} {verdict}", flush=True)
    print(f"{caught} of {len(chosen)} caught")
    return 0 if caught == len(chosen) else 1


if __name__ == "__main__":
    sys.exit(main())
