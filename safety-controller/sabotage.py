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
NECK = "head-controller/core/neck_test.cpp"
SERVO = "head-controller/core/dynamixel.cpp"
FACE = "head-controller/core/face.cpp"
HEAD = "head-controller/core/board.cpp"
HEAD_LINK = "head-controller/core/link.cpp"
HEAD_PI = "src/robin/head_link.py"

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
    ("neck: held for ever", NECK, 'return stop("held");', "{}"),
    ("neck: astray for ever", NECK, 'return stop("astray");', "{}"),
    (
        "neck: jam rescued by the next move",
        NECK,
        "if (error > cfg_.astray) return;",
        "",
    ),
    (
        "neck: a moment's hold is enough",
        NECK,
        "if (ma < cfg_.at_limit_ma) limited_ = false;\n  else if",
        "if",
    ),
    (
        "servo: alert ignored",
        SERVO,
        "a.alert = (buf_[8] & 0x80) != 0;",
        "a.alert = false;",
    ),
    ("neck: Ctrl-C ignored", NECK, 'if (running()) stop("asked");', ""),
    ("neck: silent Mac ignored", NECK, 'stop("host_silent");', "{}"),
    (
        "neck: lost servo ignored",
        NECK,
        'return stop(step_ == Step::Ping ? "no_answer" : "lost_contact");',
        "return;",
    ),
    (
        "neck: servo's watchdog unset",
        NECK,
        "cfg_.bus_watchdog); break;",
        "0); break;",
    ),
    ("neck: says limp without asking", NECK, "a.data[0] == 0 ? Step", "true ? Step"),
    (
        "neck: silent after a restart",
        NECK,
        "out.servo_n = write(o, kEveryone, reg::kTorque, 0);",
        "",
    ),
    ("neck: limits not checked again", NECK, "if (wrote_) {", "if (0) {"),
    (
        "neck: limits not checked live",
        NECK,
        "step_ = Step::RecheckLimit;",
        "limit_ = kCount - 1; step_ = Step::RecheckLimit;",
    ),
    (
        "neck: wrong mode accepted",
        NECK,
        "{dxl::reg::kMode, nullptr, dxl::kCurrentBasedPosition},",
        "",
    ),
    (
        "neck: no current limit",
        NECK,
        "    {dxl::reg::kCurrentLimit, &NeckCfg::current_ma, 0},",
        "",
    ),
    (
        "neck: no PWM limit",
        NECK,
        "    {dxl::reg::kPwmLimit, &NeckCfg::pwm, 0},",
        "",
    ),
    (
        "neck: starts with a jump",
        NECK,
        "reg::kGoalPosition, present_);",
        "reg::kGoalPosition, low_);",
    ),
    (
        "neck: hurried first move",
        NECK,
        "next_leg(low_, approach_ms());",
        "next_leg(low_, 2 * leg_ms_);",
    ),
    ("neck: drives blind", NECK, "if (++unseen_ >= cfg_.fails_in_a_row)", "if (0)"),
    (
        "neck: wrong ID locks the board",
        NECK,
        "} else if (!switched_on_) {",
        "} else if (0) {",
    ),
    ("neck: any servo will do", NECK, 'return stop("wrong_servo");', "{}"),
    (
        "neck: starts with an error",
        NECK,
        "a.n != 1 || a.data[0]) return",
        "a.n != 1) return",
    ),
    (
        "neck: any angle allowed",
        NECK,
        "if (a < -cfg_.furthest || b > cfg_.furthest)",
        "if (0)",
    ),
    (
        "neck: any speed allowed",
        NECK,
        "static_cast<uint32_t>(b - a) * cfg_.fastest_ms_per_turn)",
        "0u)",
    ),
    ("servo: checksum unchecked", SERVO, "if (crc16(buf_, whole - 2) !=", "if (0 &&"),
    ("servo: no escaping", SERVO, "out[n++] = 0xFD;\n", ";\n"),
    (
        "servo: echo taken as answer",
        SERVO,
        "if (buf_[7] != kStatus || whole < 11)",
        "if (whole < 11)",
    ),
    (
        "head: checksum unchecked",
        HEAD_LINK,
        "ok = ok && crc16(d, kCommandSize) ==",
        "ok = ok && true |",
    ),
    ("head: any version", HEAD_LINK, "d[1] == kLinkVersion;", "true;"),
    ("head: any message type", HEAD_LINK, "d[0] == kMsgCommand && ", ""),
    ("head: any length", HEAD_LINK, "w == kCommandSize + 2 && ", ""),
    (
        "head: unknown pattern accepted",
        HEAD_LINK,
        "ok = ok && d[21] <= static_cast<uint8_t>(Show::Updating);",
        "",
    ),
    (
        "head: Pi never lost",
        HEAD,
        "return pi_heard() ? Show::Picture : Show::OwnFace;",
        "return heard_ ? Show::Picture : Show::OwnFace;",
    ),
    (
        "head: updating forgotten by a restart",
        HEAD,
        "updating_(kept > 0)",
        "updating_(false)",
    ),
    (
        "head: updating starts again at a restart",
        HEAD,
        "updating_ms_(kept ? kept - 1 : 0)",
        "updating_ms_(0)",
    ),
    (
        "head: updating never ends",
        HEAD,
        "return updating_ms_ < cfg_.updating_most ? Show::Updating : Show::OwnFace;",
        "return Show::Updating;",
    ),
    (
        "head: updating ignores the Pi",
        HEAD,
        "    updating_ = wanted;",
        "    updating_ = updating_ || wanted;",
    ),
    ("face: no power limit", FACE, "dimmed = rest > room;", "dimmed = false;"),
    (
        "face: dimming takes an eye's least light",
        FACE,
        "keep[e] = sum[e] < least() + kRounding ? sum[e] : least() + kRounding;",
        "keep[e] = 0;",
    ),
    (
        "face: listening not shown",
        FACE,
        "out[kMouth] = out[kMouth + kEye - 1] = cfg_.listening;",
        "",
    ),
    (
        "face: listening claimed when it isn't",
        FACE,
        "if (asked & kEars) {",
        "signs |= kEars;\n    if (asked & kEars) {",
    ),
    (
        "face: picture may fake listening",
        FACE,
        "for (int i = 1; i < kEye - 1; i++) out[kMouth + i]",
        "for (int i = 0; i < kEye; i++) out[kMouth + i]",
    ),
    (
        "face: closed eyes may be lit",
        FACE,
        "} else if (asked & kEyes) {",
        "} else if (true) {",
    ),
    (
        "face: open eyes may be dark",
        FACE,
        "if (blink_[eye] >= dark_costs) {",
        "if (true) {",
    ),
    ("face: no blinking", FACE, "if (blink_[eye] >= dark_costs) {", "if (false) {"),
    ("face: eyes may open dark", FACE, "blink_[e] = 0;", "blink_[e] = 800;"),
    (
        "face: blinks save up",
        FACE,
        "if (blink_[eye] > cfg_.blink * cfg_.blink_earn)",
        "if (false)",
    ),
    (
        "face: white allowed in an open eye",
        FACE,
        "for (int i = 0; i < kEye; i++) tint(ring[i]);",
        "",
    ),
    ("face: faint eyes lose their colour", FACE, "  if (sum > 0) {", "  if (false) {"),
    (
        "face: a still may be a flash",
        FACE,
        "&& now - still_since_[e] >= cfg_.still_least) still_[e]",
        ") still_[e]",
    ),
    (
        "face: a second still shares the first's time",
        FACE,
        "if ((asked & kStill[e]) && !(asked_ & kStill[e]))",
        "if ((asked & kStill[e]) && !still_[e])",
    ),
    (
        "face: two stills at full strength",
        FACE,
        "still_[0] && still_[1] ? cfg_.still_both : cfg_.still",
        "cfg_.still",
    ),
    (
        "face: rings all fitted alike",
        FACE,
        "how.clockwise ? i : kEye - i",
        "i",
    ),
    (
        "face: the wrong eye turns white",
        FACE,
        "kRing[2] = {kLeftEye, kRightEye}",
        "kRing[2] = {kRightEye, kLeftEye}",
    ),
    (
        "head: signs shown while updating",
        FACE,
        "show == Show::Picture ? c.signs : 0",
        "c.signs",
    ),
    (
        "head link: an old answer will do",
        HEAD_PI,
        "self._clock() - self._sent[0][1] >= FRESH",
        "len(self._sent) > 1000",
    ),
    (
        "head link: a break in asking is ignored",
        HEAD_PI,
        "return [c for _, _, c in sent[i:]]",
        "return [sent[-1][2]]",
    ),
    (
        "head link: signs count during an update",
        HEAD_PI,
        "c.show == Show.PICTURE and c.signs",
        "c.signs",
    ),
    (
        "head link: any sign will do",
        HEAD_PI,
        "s.signs & signs != signs",
        "not s.signs & signs",
    ),
    (
        "head: a second update gets only what's left",
        HEAD,
        "wanted != updating_ || was_away",
        "wanted != updating_",
    ),
    (
        "head: asking steadily extends an update",
        HEAD,
        "wanted != updating_ || was_away",
        "true",
    ),
    (
        "face: a still lets an eye open dark",
        FACE,
        "if (!(asked & kEyes)) blink_[e] = 0;",
        "if (!(asked & kEyes) && !still_[e]) blink_[e] = 0;",
    ),
]


def attempt(item: tuple[str, str, str, str]) -> tuple[str, str, bool]:
    name, file, old, new = item
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch)
        skip = shutil.ignore_patterns(
            "build", "firmware", "emulator", "runs", "__pycache__"
        )
        for folder in (
            "src",
            "test",
            "safety-controller",
            "head-controller",
            "hygiene",
        ):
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
