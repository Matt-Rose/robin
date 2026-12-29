"""Break each rule on purpose, one at a time, and check that a unit test notices.

    pixi run sabotage            # all of them
    pixi run sabotage lights     # those with "lights" in the name

A test that can't fail proves nothing. This is how two acknowledgement tests were caught
passing for the wrong reason (LESSONS.md). Add a line here with every new rule.

The test that noticed last time is run first, by itself, and all of them only if it
doesn't notice again. Which one it was is in noticed.json. A run writes that, and if
it's wrong or missing, the run only takes longer.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from cores import side_by_side

ROOT = Path(__file__).resolve().parent.parent
KEPT = ROOT / "safety-controller" / "noticed.json"
CORE = "safety-controller/core/controller.cpp"
LIGHTS = "safety-controller/core/lights.cpp"
AHEAD = "safety-controller/core/ahead.cpp"
RELAY = "safety-controller/core/relay.cpp"
MEMORY = "safety-controller/core/memory.cpp"
PROTOCOL = "safety-controller/core/protocol.cpp"
CONFIG = "safety-controller/core/config.hpp"
SENSORS = "safety-controller/firmware/sensors.cpp"
LINK = "src/robin/safety_link.py"
NECK = "head-controller/core/neck_test.cpp"
SERVO = "head-controller/core/dynamixel.cpp"
LIMITS = "head-controller/core/servo_limits.hpp"
JOINT = "head-controller/core/neck.cpp"
LINKAGE = "head-controller/core/linkage.cpp"
BROWS = "head-controller/core/brows.cpp"
NUMBER = "head-controller/core/number.cpp"
FACE = "head-controller/core/face.cpp"
HEAD = "head-controller/core/board.cpp"
HEAD_LINK = "head-controller/core/link.cpp"
HEAD_PI = "src/robin/head_link.py"
BENCH = "bench/core/bench.cpp"
BENCH_H = "bench/core/bench.hpp"
BENCH_RIG = "bench/rig.py"
BENCH_SUPPLY = "bench/supply.py"
BENCH_ANALYSIS = "bench/analysis.py"
BENCH_TESTS = "bench/experiments.py"
BENCH_PORTS = "bench/ports.py"
BENCH_GUARD = "bench/guardian.py"
BENCH_CLI = "bench/__main__.py"
BENCH_RESULTS = "bench/results.py"
BENCH_PROBE = "bench/probe.py"
FLOOR = "bench/floor.py"
MOTOR = "bench/motor_alone.py"
BENCH_RUN = "bench/run.py"
RUN = "src/robin/braking_run.py"

# (what is broken, file, original text, replacement)
type Rule = tuple[str, str, str, str]
SABOTAGE: list[Rule] = [
    (
        "sensors: the depth ones starve each other",
        SENSORS,
        "last = delayed_by_us(last, took);",
        "last = last;",
    ),
    (
        "sensors: a dead depth one hides another's silence",
        SENSORS,
        "last = delayed_by_us(last, took);",
        "last = get_absolute_time();",
    ),
    (
        "sensors: a dead depth one hides the drop ones' silence",
        SENSORS,
        "floor_heard[k] = delayed_by_us(floor_heard[k], took);",
        "floor_heard[k] = get_absolute_time();",
    ),
    (
        "sensors: waiting taken for silence",
        SENSORS,
        "          floor_heard[k] = delayed_by_us(floor_heard[k], took);\n",
        "",
    ),
    (
        "5 V: a dip is the relay's fault",
        CORE,
        " && charged_for_ < cfg_.relay_full) return;",
        " && false) return;",
    ),
    (
        "5 V: once it's back, the relay is to blame again",
        CORE,
        " && charged_for_ < cfg_.relay_full) return;",
        " && quiet_ > 2 * cfg_.floor_every) return;",
    ),
    (
        "5 V: drop sensors alone excuse the relay",
        CORE,
        "depth_age_[i] = quiet_ = 0;",
        "depth_age_[i] = 0;",
    ),
    (
        "5 V: depth sensors alone excuse the relay",
        CORE,
        "floor_age_[i] = quiet_ = 0;",
        "floor_age_[i] = 0;",
    ),
    (
        "5 V: a dip excuses the relay for ever",
        CORE,
        "Pulsed) charged_for_ = older(",
        "Pulsed) charged_for_ = std::min(",
    ),
    (
        "sensors: a stuck bus stays stuck",
        SENSORS,
        "  if (standing && longer_than_ms(b.answered, 1000)) open_bus(b);\n",
        "",
    ),
    (
        "sensors: a bus freed while driving",
        SENSORS,
        "if (standing && longer",
        "if (longer",
    ),
    (
        "sensors: reset before the clocks",
        SENSORS,
        "  gpio_put(board::kMuxReset, true);  // not",
        "  gpio_put(board::kMuxReset, false);  // not",
    ),
    ("sensors: a clock too few", SENSORS, "i < 9;", "i < 8;"),
    (
        "sensors: freed, but not begun again",
        SENSORS,
        "  i2c_init(b.i2c, b.hz);\n",
        "  if (!rounds) i2c_init(b.i2c, b.hz);\n",
    ),
    (
        "sensors: forgot, and nobody asked",
        SENSORS,
        "    if (timing != floor_timing[i]) floor_up[i] = false;\n",
        "",
    ),
    (
        "sensors: a dark floor starts it again",
        SENSORS,
        "if (timing != floor_timing[i]) floor_up",
        "floor_up",
    ),
    ("sensors: the battery's forgets to average", SENSORS, " || still != 0x6727", ""),
    (
        "sensors: a silent drop one is left",
        SENSORS,
        "  if (longer_than_ms(floor_heard[i], 1000)) floor_up[i] = false;\n",
        "",
    ),
    (
        "sensors: a silent depth one is left",
        SENSORS,
        "longer_than_ms(depth_heard[i], 2000)) depth_up[i] = false;",
        "false) depth_up[i] = false;",
    ),
    ("sensors: a hung start is left", SENSORS, "now_ms - since > 20'000", "false"),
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
    ("motor fault ignored", CORE, "if (motor_faulty(m)) h |= kMotorFault;", ""),
    ("runaway ignored", CORE, "h |= kRunaway;", "{}"),
    ("pushing ignored", CORE, "h |= kPushing;", "{}"),
    (
        "pushing: only the left motor is looked at",
        CORE,
        "uint32_t& hard = pushing_for_[i];",
        "if (i == 1) break; uint32_t& hard = pushing_for_[i];",
    ),
    (
        "pushing: only forwards",
        CORE,
        "fabsf(motor_[i].amps) > cfg_.push_amps",
        "motor_[i].amps > cfg_.push_amps",
    ),
    (
        "pushing: at once",
        CORE,
        "if (hard > cfg_.push_time)",
        "if (hard > 0)",
    ),
    (
        "pushing: one easy reading starts it afresh",
        CORE,
        "else hard -= std::min(hard, dt);",
        "else hard = 0;",
    ),
    (
        "pushing: it's never forgotten",
        CORE,
        "if (state_ != State::Run) hard = 0;",
        "if (state_ != State::Run) {}",
    ),
    (
        "pushing: the right motor's current isn't turned round",
        CORE,
        "m.amps = sign * r.amps;",
        "m.amps = r.amps;",
    ),
    ("late loop ignored", CORE, "if (dt > cfg_.loop_late) h |= kLoopLate;", ""),
    (
        "view: shown while driving",
        CORE,
        "cmd_.show_depth && state_ == State::Parked;",
        "cmd_.show_depth;",
    ),
    (
        "view: shown while stopped",
        CORE,
        "cmd_.show_depth && state_ == State::Parked;",
        "cmd_.show_depth && (state_ == State::Parked || state_ == State::Stopped);",
    ),
    ("view: shown unasked", CORE, "&& cmd_.show_depth ", ""),
    (
        "view: shown to a silent Pi",
        CORE,
        "show = linked && cmd_",
        "show = cmd_",
    ),
    ("view: left half shown", CORE, "if (!show) next_row_ = 8;", ""),
    (
        "view: a dead one's last picture",
        CORE,
        "unshown_[i] && depth_age_[i] <= cfg_.depth_timeout",
        "unshown_[i]",
    ),
    ("view: only one sensor", CORE, "int s = 1 - showing_from_;", "int s = 0;"),
    (
        "view: a moving picture",
        CORE,
        "given = showing_.mm[",
        "given = in.depth[showing_from_].mm[",
    ),
    (
        "view: the wrong name",
        CORE,
        "kDepthPart + showing_from_), showing_",
        "kDepthPart + 1 - showing_from_), showing_",
    ),
    (
        "view: used isn't turned",
        CORE,
        "used = showing_.mm[cfg_.depth[showing_from_].zone(next_row_, col)]",
        "used = given",
    ),
    (
        "view: given is turned",
        CORE,
        "given = showing_.mm[next_row_ * 8 + col]",
        "given = showing_.mm[cfg_.depth[showing_from_].zone(next_row_, col)]",
    ),
    ("grid: he looks ahead unturned", CORE, "i = c.zone(row, col);", "i = k;"),
    (
        "grid: the memory looks unturned",
        MEMORY,
        "const int i = c.zone(row, col);",
        "const int i = row * 8 + col;",
    ),
    (
        "grid: the memory's neighbours unturned",
        MEMORY,
        "const int n = c.zone(r, k);",
        "const int n = r * 8 + k;",
    ),
    (
        "grid: transpose ignored",
        CONFIG,
        "return transpose ? j * 8 + i : i * 8 + j;",
        "return i * 8 + j;",
    ),
    ("grid: rows not flipped", CONFIG, "flip_rows ? 7 - row : row", "row"),
    ("grid: columns not flipped", CONFIG, "flip_cols ? 7 - col : col", "col"),
    (
        "view: a lost row goes unnoticed",
        LINK,
        "len(self._rows) != at or ",
        "not self._rows or ",
    ),
    ("view: two pictures mixed", LINK, " or self._rows[0][2:4] != (part, number)", ""),
    (
        "view: another version's rows",
        LINK,
        "d[0] == 3 and d[1] == VERSION",
        "d[0] == 3",
    ),
    ("ahead: another version's", LINK, "p[0] != 4 or p[1] != VERSION", "p[0] != 4"),
    ("ahead: told unasked", CORE, "if (linked && cmd_.tell_ahead)", "if (linked)"),
    (
        "ahead: told to a Pi that has gone",
        CORE,
        "if (linked && cmd_.tell_ahead)",
        "if (cmd_.tell_ahead)",
    ),
    (
        "ahead: never while driving",
        CORE,
        "if (linked && cmd_.tell_ahead)",
        "if (show && cmd_.tell_ahead)",
    ),
    ("ahead: told in a full tick", CORE, "if (depth_age_[i] == 0) return 0;", ""),
    (
        "ahead: old news told",
        CORE,
        "if (depth_age_[i] > cfg_.depth_every) untold_[i] = false;",
        "",
    ),
    ("ahead: told twice", CORE, "untold_[s] = false;", ""),
    ("ahead: wrong time", CORE, "in.now_ms - depth_age_[s];", "in.now_ms;"),
    (
        "ahead: the pictures starve",
        CORE,
        "if (show && out.pi_tx_n == 0)",
        "if (show && !cmd_.tell_ahead)",
    ),
    ("ahead: untrusted is open", AHEAD, "it.open = false; continue; }", "continue; }"),
    (
        "ahead: unseen floor is open",
        AHEAD,
        "if (raw == 0 && c.x - c.z / uz * ux < cfg.tell_within) it.open = false;",
        "",
    ),
    (
        "ahead: a step down is open",
        AHEAD,
        "(raw == 0 || z < -cfg.edge_depth)",
        "raw == 0",
    ),
    (
        "ahead: open past the last floor",
        AHEAD,
        "it.to = fminf(it.to, floor_to);",
        "",
    ),
    ("ahead: a rug shuts the way", AHEAD, "kRug = 20;", "kRug = 0;"),
    ("ahead: his bumper is a thing", AHEAD, "x < cfg.bumper_front + 15 &&", "false &&"),
    ("ahead: open past a thing", AHEAD, "it.to = fminf(it.to, x);", ""),
    (
        "ahead: open as if things fill no more than a line",
        AHEAD,
        "kHalfZone = 0.0491f",
        "kHalfZone = 0",
    ),
    ("ahead: not the nearest", AHEAD, "if (!it.thing || x < it.x)", ""),
    (
        "ahead: open nearer than it sees",
        AHEAD,
        "out.from = fmaxf(out.from, from);",
        "out.from = cfg.bumper_front;",
    ),
    ("ahead: upside down", AHEAD, "mm[c.zone(row, col)]", "mm[c.zone(7 - row, col)]"),
    ("ahead: mounting ignored", AHEAD, "mm[c.zone(row, col)]", "mm[row * 8 + col]"),
    (
        "ahead: what he remembers is open",
        AHEAD,
        "fminf(cfg.tell_within, memory.first_along(c.x, c.y, slope[col] * cp, "
        "cfg.remember_same, kHalfZone))",
        "cfg.tell_within",
    ),
    ("ahead: too far", CONFIG, "tell_within = 1000;", "tell_within = 3000;"),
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
        "{true, false, 66, -75, 212},      // 6",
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
    (
        "relay pulse never stops",
        CORE,
        "pin_ = testing || (power && !pin_);",
        "pin_ = testing || !pin_;",
    ),
    (
        "relay pulse is a level",
        CORE,
        "pin_ = testing || (power && !pin_);",
        "pin_ = testing || power;",
    ),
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
    ("memory: a new sight doesn't count", MEMORY, "    o.travelled = 0;\n", ""),
    (
        "memory: never sees that it's gone",
        MEMORY,
        "if (gone >= cfg_.remember_looks) o.used = false;",
        "",
    ),
    (
        "memory: sure at the sides of the view",
        MEMORY,
        "col < 1 || col > 6",
        "col < 0 || col > 7",
    ),
    ("memory: sure at the top of the view", MEMORY, "c.pitch_deg > 0 ? 1 : 0", "0"),
    ("memory: sure at the bottom of the view", MEMORY, "c.pitch_deg < 0 ? 6 : 7", "7"),
    ("memory: a gap where the views meet", MEMORY, "c.pitch_deg > 0 ? 1 : 0", "1"),
    (
        "memory: no echo shows nothing",
        MEMORY,
        "mm[i] == 0 ? kFar : mm[i] - d",
        "mm[i] - d",
    ),
    (
        "memory: a wall close behind replaces it",
        MEMORY,
        "fabsf(beyond) < cfg_.remember_same",
        "fabsf(beyond) < cfg_.remember_gone",
    ),
    (
        "memory: a wall close behind shows it's gone",
        MEMORY,
        "beyond >= cfg_.remember_gone",
        "beyond >= cfg_.remember_same",
    ),
    (
        "memory: the sensors count together",
        MEMORY,
        "gone = o.gone[sensor];",
        "gone = o.gone[0];",
    ),
    (
        "memory: things get narrower",
        MEMORY,
        "if (fabsf(dy) > cfg_.remember_margin) continue;",
        "",
    ),
    (
        "memory: gone if it moved a zone",
        MEMORY,
        "(obstacle[n] && mm[n] < d",
        "(0 && mm[n] < d",
    ),
    ("memory: a bad echo is open space", MEMORY, "mm[n] == kUnsure || ", ""),
    (
        "memory: ties not looked at",
        MEMORY,
        "if (s - kStep > room.mm)",
        "if (s > room.mm)",
    ),
    (
        "memory: nothing remembered",
        CORE,
        "if (fresh[s]) memory_.look(",
        "if (0) memory_.look(",
    ),
    ("memory: an old picture used again", CORE, "if (fresh[s]) memory_", "memory_"),
    ("memory: not carried along", CORE, "  memory_.carry(mm[0], mm[1]);", ""),
    ("memory: wheels swapped", CORE, "carry(mm[0], mm[1])", "carry(mm[1], mm[0])"),
    ("memory: turning not slowed", CORE, "      w *= most / fastest;\n", ""),
    ("memory: no standoff", CORE, "ahead.mm - cfg_.standoff", "ahead.mm"),
    (
        "memory: the Pi isn't told",
        CORE,
        "ahead.in_view ? kLimObstacle : kLimRemembered",
        "kLimObstacle",
    ),
    (
        "memory: always said to be out of view",
        CORE,
        "ahead.in_view ? kLimObstacle : kLimRemembered",
        "kLimRemembered",
    ),
    ("memory: turns not followed", MEMORY, "o.at.y = y * c - x * s;", "o.at.y = y;"),
    ("memory: never forgets behind", MEMORY, "o.at.x < 0 || ", ""),
    (
        "memory: never forgets by distance",
        MEMORY,
        " || o.travelled > cfg_.forget_after",
        "",
    ),
    (
        "memory: distant things kept",
        MEMORY,
        " || at.x > cfg_.bumper_front + cfg_.remember_within",
        "",
    ),
    (
        "memory: wide things shrink",
        MEMORY,
        "if (at.x < o.at.x) o.at = at;",
        "o.at = at;",
    ),
    (
        "memory: every sight a new point",
        MEMORY,
        "    if (dx * dx",
        "    if (1 || dx * dx",
    ),
    ("memory: full means full", MEMORY, "furthest->at.x > at.x) spare", "0) spare"),
    (
        "memory: a further thing pushes out a nearer",
        MEMORY,
        "furthest != nullptr && furthest->at.x > at.x",
        "furthest != nullptr",
    ),
    (
        "memory: gone after one look",
        CONFIG,
        "remember_looks = 3;",
        "remember_looks = 1;",
    ),
    (
        "memory: can't back straight away",
        MEMORY,
        "if (v < 0 && w > -0.001f",
        "if (0 && w > -0.001f",
    ),
    ("memory: may push what he touches", MEMORY, "inside && x < was;", "false;"),
    ("memory: no margin at the sides", MEMORY, " + cfg_.remember_margin", ""),
    ("memory: curves not followed", MEMORY, "fabsf(turn) > 1e-4f;", "false;"),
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
    ("lights: quiet looks broken", LIGHTS, "s.claude == Report::Unknown)", "false)"),
    ("lights: quiet hides the Mac", LIGHTS, "s.mac == Report::Ok &&", ""),
    ("lights: quiet hides the Pi", LIGHTS, "if (s.pi_heard && s.mac", "if (s.mac"),
    ("lights: Claude never shown", LIGHTS, "&& s.claude == Report::Unknown", ""),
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
        LIMITS,
        "{dxl::reg::kMode, nullptr, dxl::kCurrentBasedPosition},",
        "",
    ),
    (
        "neck: no current limit",
        LIMITS,
        "    {dxl::reg::kCurrentLimit, &NeckCfg::current_ma, 0},",
        "",
    ),
    (
        "neck: no PWM limit",
        LIMITS,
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
        "updating_(kept.updating > 0)",
        "updating_(false)",
    ),
    (
        "head: updating starts again at a restart",
        HEAD,
        "updating_ms_(kept.updating ? kept.updating - 1 : 0)",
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
    (
        "joint: twist ignored",
        JOINT,
        "if (s.bad_readings >= cfg_.twist_readings) {",
        "if (0) {",
    ),
    (
        "joint: twist let go of late",
        JOINT,
        "s.bad_readings >= cfg_.twist_readings",
        "s.bad_readings >= 8",
    ),
    (
        "joint: twist let go of too soon",
        JOINT,
        "s.bad_readings >= cfg_.twist_readings",
        "s.bad_readings >= 1 || off > 20",
    ),
    (
        "joint: turned away without force",
        JOINT,
        "const bool astray = off > cfg_.twist_astray;",
        "const bool astray = false;",
    ),
    (
        "joint: catching up counts as astray",
        JOINT,
        "int32_t low = s.goal, high = s.goal;",
        "return size_of(s.present - s.goal); int32_t low = 0, high = 0;",
    ),
    ("joint: grabs again at once", JOINT, "? left_alone :", "? true :"),
    (
        "joint: a twisted head is left limp",
        JOINT,
        "s.hold_again = j == kTurn && by_hand;",
        "",
    ),
    (
        "joint: goes back before it's told",
        JOINT,
        "!wish_.heard || event_ || !wish_.hold",
        "!wish_.heard || !wish_.hold",
    ),
    ("joint: any acknowledgement will do", JOINT, "wish_.ack == event_", "wish_.ack"),
    ("joint: held nod ignored", JOINT, "return trouble(j, kHeld);", "{}"),
    ("joint: nod astray ignored", JOINT, "return trouble(j, kAstray);", "{}"),
    ("joint: goes on without the Pi", JOINT, "!wish_.heard || event_", "event_"),
    ("joint: takes hold unasked", JOINT, "may_hold() && !s.needs_ack", "!s.needs_ack"),
    (
        "joint: holds again without an acknowledgement",
        JOINT,
        "may_hold() && !s.needs_ack",
        "may_hold()",
    ),
    (
        "joint: range ignored",
        JOINT,
        "clip(wish_.angle[j], cfg_.range[j])",
        "wish_.angle[j]",
    ),
    (
        "joint: any speed",
        JOINT,
        "most = std::fmin(wish_.speed[j], cfg_.top_speed)",
        "most = wish_.speed[j]",
    ),
    (
        "joint: starts with a jerk",
        JOINT,
        "s.v += clip(speed - s.v, change);",
        "s.v = speed;",
    ),
    (
        "joint: roll's effect on nod forgotten",
        JOINT,
        "nod_servo(cfg_, joint_[kNod].x, joint_[kRoll].x)",
        "nod_servo(cfg_, joint_[kNod].x, 0)",
    ),
    (
        "joint: servo error ignored",
        JOINT,
        "  if (a.alert) return trouble(j, kServoError);\n\n",
        "\n",
    ),
    (
        "joint: never restarts a servo",
        JOINT,
        "if (cause == kServoError) s.reboot = true;",
        "",
    ),
    (
        "joint: lost limit ignored",
        JOINT,
        "wanted(l, cfg_.servo)) trouble(j, kLimitLost);",
        "wanted(l, cfg_.servo)) {}",
    ),
    (
        "joint: switched-off servo ignored",
        JOINT,
        "if (a.n == 1 && a.data[0] == 0) trouble(j, kServoError);",
        "",
    ),
    (
        "joint: limits not checked again",
        JOINT,
        "if (!right) return trouble(j, kLimitLost);",
        "",
    ),
    (
        "joint: any servo will do",
        JOINT,
        "!= dxl::kXl330M288) return trouble(j, kServoError);",
        "== 0) return;",
    ),
    ("joint: silence ignored", JOINT, "trouble(asked_, kNoAnswer);", "{}"),
    (
        "joint: gives up on letting go",
        JOINT,
        "if (joint_[j].phase == Phase::Release && due(j))",
        "if (joint_[j].phase == Phase::Release && due(j) && joint_[j].unseen < 3)",
    ),
    ("joint: heat ignored", JOINT, "if (s.hot >= cfg_.hot && !hot_)", "if (0)"),
    ("joint: a hot head can be woken", JOINT, "if (!hot_ || cool) {", "if (true) {"),
    (
        "joint: a crash drops the head",
        JOINT,
        "s.phase = s.on ? Phase::Adopt : Phase::Limp;",
        "s.phase = s.on ? Phase::Release : Phase::Limp; s.step = Step::TorqueOff; "
        "return;",
    ),
    ("joint: a crash hides a lost limit", JOINT, "if (!right) return let_go(j);", ""),
    (
        "joint: speaks over an answer",
        JOINT,
        "static_cast<int32_t>(now_ - busy_until_) >= 0) ask",
        "true) ask",
    ),
    (
        "joint: rests with a drop",
        JOINT,
        "bool all_there = resting_;",
        "bool all_there = true;",
    ),
    (
        "joint: rest forgets to let go",
        JOINT,
        "now_ - arrived_at_ >= cfg_.rest_settle",
        "false",
    ),
    (
        "joint: disturbance not counted",
        JOINT,
        "{ s.limited_since = now_; s.disturbed++; }",
        "s.limited_since = now_;",
    ),
    (
        "joint: moves with both eyebrows",
        JOINT,
        "wait_ && joint_[kNod].v == 0",
        "false && joint_[kNod].v == 0",
    ),
    (
        "brow: both move with the neck",
        BROWS,
        "neck || !pulse_us[0] || !pulse_us[1]",
        "!pulse_us[0] || !pulse_us[1]",
    ),
    (
        "brow: both jump at the start",
        BROWS,
        "neck || !pulse_us[0] || !pulse_us[1]",
        "neck",
    ),
    (
        "brow: one can hog the turn",
        BROWS,
        "(!wants[turn_] || now - turn_since_ >= cfg_.brow_ms)",
        "!wants[turn_]",
    ),
    ("brow: never together", BROWS, "neck || !pulse_us[0] || !pulse_us[1]", "true"),
    ("brow: any angle", BROWS, "if (d > cfg_.brow_range) d = cfg_.brow_range;", ""),
    ("linkage: roll ignored for nod", LINKAGE, "std::sin(n) * std::sin(r);", "0;"),
    (
        "head link: direction needs no check",
        HEAD_PI,
        "s.disturbed[:2] != self._checked",
        "False",
    ),
    (
        "head link: direction of a limp head",
        HEAD_PI,
        "j not in (Joint.HOLDING, Joint.MOVING)",
        "False and j",
    ),
    (
        "head link: a restart isn't noticed",
        HEAD_PI,
        "not 0 <= on <= SILENCE * 1000",
        "False",
    ),
    (
        "joint: a silent servo takes every turn",
        JOINT,
        "  s.look_after = now_ + cfg_.retry;\n",
        "",
    ),
    (
        "joint: a silent servo keeps the head from resting",
        JOINT,
        "s.phase == Phase::Release || dead(j));",
        "false);",
    ),
    (
        "joint: a stubborn servo takes every turn",
        JOINT,
        "      s.not_before = now_ + cfg_.retry;\n      return;",
        "      return;",
    ),
    (
        "joint: a stubborn servo is called limp",
        JOINT,
        "{ trouble(j, kServoError); s.fault = true; }",
        "{}",
    ),
    ("joint: an old acknowledgement counts", JOINT, " || last_event_ == wish_.ack", ""),
    (
        "joint: a restart forgets the event",
        JOINT,
        "  if (kept & 1 << 8) event_ = last_event_;\n",
        "",
    ),
    (
        "joint: a restart forgets who's waiting",
        JOINT,
        "joint_[j].needs_ack = (kept & 1u << (9 + j)) != 0;",
        "",
    ),
    (
        "joint: a restart takes hold again",
        JOINT,
        "if (s.on && s.needs_ack && j != kTurn) let_go(j);",
        "",
    ),
    (
        "joint: a silent servo can be acknowledged",
        JOINT,
        "if (!dead(j)) joint_[j].needs_ack",
        "joint_[j].needs_ack",
    ),
    (
        "joint: comes back without saying so",
        JOINT,
        "if (dead(j) && s.needs_ack && !event_)",
        "if (0)",
    ),
    (
        "joint: plugged in late, and moves",
        JOINT,
        "s.phase == Phase::Boot && now_ > cfg_.servo_boot",
        "false",
    ),
    (
        "joint: rests under someone's hands",
        JOINT,
        "resting_ ? by_hand :",
        "resting_ ? false :",
    ),
    (
        "joint: heat waits for an acknowledgement",
        JOINT,
        "stay = hot_ ? false :",
        "stay =",
    ),
    (
        "head link: a silence isn't noticed",
        HEAD_PI,
        "self._clock() - self._heard > SILENCE",
        "False",
    ),
    (
        "number: two alike pass for one",
        NUMBER,
        "if (++tries_ == kAlone) next(Step::TorqueOff);",
        "next(Step::TorqueOff);",
    ),
    (
        "number: takes the first of several",
        NUMBER,
        'if (found >= 0) { ended_ = "several"; return; }',
        "if (found >= 0) return silent();",
    ),
    ("number: any model will do", NUMBER, '{ ended_ = "wrong_servo"; return; }', "{}"),
    ("number: only one speed tried", NUMBER, "{ baud_ = kBaud; return; }", "{}"),
    (
        "number: doesn't wait for limp",
        NUMBER,
        "a.error == 0 && a.n == 1 && a.data[0] == 0",
        "true",
    ),
    (
        "number: doesn't check that it took",
        NUMBER,
        "case Step::SetId: id_ = want_; step_ = Step::FindId; return;",
        "case Step::SetId: id_ = want_; after_limp(); return;",
    ),
    (
        "number: speed left as it was",
        NUMBER,
        "else if (baud_ != kBaud) next(Step::SetSpeed);",
        "",
    ),
    (
        "neck: only goes limp at one speed",
        NECK,
        "baud_ = boots_ % 2 ? kFactoryBaud : kBaud;",
        "baud_ = kFactoryBaud;",
    ),
    (
        "neck: only runs at one speed",
        NECK,
        "    baud_ = baud_ == kBaud ? kFactoryBaud : kBaud;\n",
        "",
    ),
    (
        "neck: numbers a servo in the middle of a run",
        NECK,
        'if (step_ != Step::Idle) return say(out, "refused busy\\n");\n    if',
        "if",
    ),
    (
        "number: noise passes for silence",
        NUMBER,
        "if (!quiet()) {",
        "if (reader_.bad) {",
    ),
    (
        "link: two programs at once",
        LINK,
        "write_timeout=0.05, exclusive=True",
        "write_timeout=0.05",
    ),
    (
        "head link: two programs at once",
        HEAD_PI,
        "write_timeout=0.05, exclusive=True",
        "write_timeout=0.05",
    ),
    (
        "head link: an answer from before the question",
        HEAD_PI,
        "s.last_command == seq and self._heard > at",
        "s.last_command == seq",
    ),
    (
        "head link: every program counts from 1",
        HEAD_PI,
        "random.randrange(65536) if first is None else first",
        "first or 1",
    ),
    (
        "tail sensors where they were before the longer caster",
        CONFIG,
        "119, -343, 60},     // 4 tail left: sits at -319, tilted 11.4 deg back\n"
        "      {true, false, 119, -343, -60}",
        "119, -336, 60},\n      {true, false, 119, -336, -60}",
    ),
    (
        "relay: armed without a test",
        CORE,
        "arm_ = cfg_.check_relay ? Arm::Test : Arm::Close;",
        "arm_ = Arm::Close;",
    ),
    (
        "relay: the test never fails",
        CORE,
        "if (in_state_ > cfg_.relay_test) return",
        "if (0) return",
    ),
    (
        "relay: tested with pulses",
        CORE,
        "pin_ = testing || (power && !pin_);",
        "pin_ = (testing || power) && !pin_;",
    ),
    (
        "relay: moves before the hold is full",
        CORE,
        "relay_.closed_for() >= cfg_.relay_full)",
        "true)",
    ),
    (
        "relay: a stop cleared while it's closed",
        CORE,
        "!(cfg_.check_relay && relay_.closed()) && !(hazards_",
        "!(hazards_",
    ),
    (
        "relay: armed while it's closed",
        CORE,
        "if (cfg_.check_relay && relay_.closed()) break;",
        "",
    ),
    (
        "relay: closed for ever isn't noticed",
        CORE,
        "(relay_.closed() || motor_[0].age",
        "(motor_[0].age",
    ),
    ("relay: a bad release is forgiven", CORE, "stop(kRelayTiming);", ""),
    ("relay: strikes aren't counted", CORE, "h |= kRelayLocked;", ";"),
    (
        "relay: a good release doesn't reset the count",
        CORE,
        "    bad_releases_ = 0;\n    return;",
        "    return;",
    ),
    (
        "relay: a crash wipes the count",
        CORE,
        "bad_releases_(bad_releases)",
        "bad_releases_(0)",
    ),
    ("relay: soon is fine", RELAY, "took_ < soonest ||", ""),
    ("relay: late is fine", RELAY, "|| took_ > cfg_.relay_latest", ""),
    (
        "relay: the button gets no allowance",
        RELAY,
        "cut_ ? cfg_.relay_soonest_cut : cfg_.relay_soonest",
        "cfg_.relay_soonest",
    ),
    (
        "relay: any press excuses it",
        RELAY,
        "if (off_for_ <= cfg_.relay_pump) cut_ |= cut;",
        "cut_ |= cut;",
    ),
    (
        "relay: a short closing is timed too",
        RELAY,
        "closed_for_ >= cfg_.relay_full && level_",
        "level_",
    ),
    (
        "relay: timed to 1 V down, not to the start",
        RELAY,
        "if (!gone && !falling)",
        "if (!gone)",
    ),
    (
        "relay: one bad reading is enough",
        RELAY,
        "const uint16_t mv = middle(raw, last_[0], last_[1]);",
        "const uint16_t mv = raw;",
    ),
    (
        "relay: clears a stop nobody asked about",
        LINK,
        "            if s.stop_id != stop:\n                return False\n",
        "            stop = s.stop_id\n",
    ),
    (
        "relay: 0 V is a level like any other",
        RELAY,
        "mv < cfg_.relay_on || mv + cfg_.relay_drop",
        "mv + cfg_.relay_drop",
    ),
    ("bench: quiet Mac keeps the power", BENCH, "  if (!up()) {", "  if (false) {"),
    (
        "bench: quiet Mac keeps the outputs",
        BENCH_H,
        "return up() ? cmd_.outputs & ~(let_go_for_ < kApart ? kRunning : 0) : 0;",
        "return cmd_.outputs & ~(let_go_for_ < kApart ? kRunning : 0);",
    ),
    (
        "bench: power comes back with the Mac",
        BENCH,
        "  if (!up()) {\n    needs_off_ = true;",
        "  if (!up()) {",
    ),
    (
        "bench: no press needed",
        BENCH,
        "(!kProfiles[cmd_.profile].needs_press || permitted_)",
        "true",
    ),
    (
        "bench: a press lasts for every batch",
        BENCH,
        "    batch_ = cmd_.batch;\n    permitted_ = false;",
        "    batch_ = cmd_.batch;",
    ),
    ("bench: a press lasts for ever", BENCH, "(used_ += dt) > kBatch", "false"),
    (
        "bench: a held button is a press",
        BENCH,
        "    pressed_now = pressed_;",
        "    pressed_now = pressed_;\n  }\n  if (pressed_) {\n    pressed_now = true;",
    ),
    ("bench: a crackle is a press", BENCH, "steady_ >= kDebounce", "steady_ >= 0"),
    (
        "bench: a late press switches on",
        BENCH,
        "if (cmd_.power && !allowed) needs_off_ = true;",
        "",
    ),
    (
        "bench: new profile with the power on",
        BENCH,
        "if (c.profile != cmd_.profile && power_) needs_off_ = true;",
        "",
    ),
    (
        "bench: too high a voltage ignored",
        BENCH,
        "if (over_for_ > kOverFor) needs_off_ = over_ = true;",
        "",
    ),
    (
        "bench: damaged messages count",
        BENCH,
        " || sc::crc16(d, 12) != (d[12] | d[13] << 8)",
        "",
    ),
    ("bench: supply not read back", BENCH_SUPPLY, "!= float(text)", "== -1"),
    (
        "bench: over-voltage trip not confirmed",
        BENCH_SUPPLY,
        "if not self.status() & ~before & TRIPS:",
        "if False:",
    ),
    ("bench: trip taken for the lock", BENCH_SUPPLY, "& ~before & TRIPS", "& TRIPS"),
    (
        "bench: switching off not confirmed",
        BENCH_SUPPLY,
        "if not self.status() & OUTPUT:\n                    return",
        "return",
    ),
    (
        "bench: too much voltage allowed",
        BENCH_RIG,
        "if not 0 < volts <= min(profile.max_volts, CAP_VOLTS):",
        "if False:",
    ),
    (
        "bench: too much current allowed",
        BENCH_RIG,
        "if not 0 < amps <= min(profile.max_amps, CAP_AMPS):",
        "if False:",
    ),
    (
        "bench: new voltage not checked",
        BENCH_RIG,
        "        self._within(name, volts, amps)\n        self.supply",
        "        self.supply",
    ),
    (
        "bench: wrong trip level accepted",
        BENCH_RIG,
        "if abs(answers.trip_volts - profile.trip_volts) > 0.05:",
        "if False:",
    ),
    (
        "bench: large fuse with nobody there",
        BENCH_RIG,
        "answers.fuse_amps > UNATTENDED_AMPS",
        "False",
    ),
    (
        "bench: moves with nobody there",
        BENCH_RIG,
        "if profile.needs_press and not answers.attended:",
        "if False:",
    ),
    (
        "bench: press during the warning counts",
        BENCH_RIG,
        'self.wait_for("the spoken warning", self._speak(WARNING), 30)',
        "self._speak(WARNING)",
    ),
    (
        "bench: over-current trip never on",
        BENCH_RIG,
        "            self.supply.arm_over_current()\n",
        "",
    ),
    (
        "bench: lost lead skips switching off",
        BENCH_RIG,
        "                if not self._closing:\n                    raise",
        "                raise",
    ),
    ("bench: dead guardian ignored", BENCH_RIG, "if not watcher.alive:", "if False:"),
    (
        "bench: guardian told before it's off",
        BENCH_RIG,
        "            self.supply.off()\n            watcher.done()",
        "            watcher.done()\n            self.supply.off()",
    ),
    ("bench: quiet pico ignored", BENCH_RIG, "now - self.pico.heard > 0.5", "False"),
    (
        "bench: hole in a recording",
        BENCH_RIG,
        "self.pico.state.dropped != before or holes",
        "False",
    ),
    (
        "bench: guardian does nothing",
        BENCH_GUARD,
        "                Supply(port, time.sleep).off()\n",
        "",
    ),
    ("bench: guardian always acts", BENCH_GUARD, '== "done"', '== "never"'),
    (
        "bench: relay timed late",
        BENCH_ANALYSIS,
        "return Opening((level - start) / slope, -slope / level)",
        "return Opening(low, -slope / level)",
    ),
    (
        "bench: brake timed late",
        BENCH_ANALYSIS,
        "(steady - start) / slope - told",
        "fall[0][0] - told",
    ),
    (
        "bench: short hold passes",
        BENCH_TESTS,
        'run.limits["least_s"] <= min(holds) and ',
        "",
    ),
    (
        "bench: timing check always passes",
        BENCH_TESTS,
        'abs(error) <= run.limits["error"]',
        "True",
    ),
    ("bench: timing not checked first", BENCH_CLI, "experiment.timed and", "False and"),
    (
        "bench: old timing check accepted",
        BENCH_CLI,
        " or now - checked > TIMING_LASTS",
        "",
    ),
    ("bench: no calibration needed", BENCH_CLI, "channel is not None and", "False and"),
    (
        "bench: pretend result kept as real",
        BENCH_RESULTS,
        '"raw" if result.simulated else "results"',
        '"results"',
    ),
    (
        "bench: no warning for a pulled supply",
        BENCH_SUPPLY,
        "except OSError, BenchError:",
        "except BenchError:",
    ),
    (
        "bench: his port vanishing is an error",
        BENCH_PORTS,
        '            self._lost()\n            return b""',
        "            raise",
    ),
    (
        "bench: his port is never reopened",
        BENCH_PORTS,
        "self._clock() - self._tried >= self.AGAIN",
        "self._tried < 0",
    ),
    (
        "bench: motors timed from the relay's test",
        BENCH_ANALYSIS,
        "if t >= starts[-1]]",
        "if t >= starts[0]]",
    ),
    (
        "bench: a sudden stop isn't braking",
        BENCH_ANALYSIS,
        "return _abrupt(after, steady, told, motor)",
        "raise BenchError",
    ),
    (
        "bench: any channel's calibration will do",
        BENCH_CLI,
        "not self.calibration.measured[channel]",
        "not any(self.calibration.measured)",
    ),
    (
        "bench: a new voltage trips the supply",
        BENCH_RIG,
        "        self.supply.disarm_over_current()",
        "",
    ),
    (
        "bench: a failed test loses its recording",
        BENCH_RUN,
        "            self.recordings.append(recording)",
        "            pass",
    ),
    (
        "faults: a sensor is blamed for starting",
        CORE,
        "waited_[part] > cfg_.starting :",
        "true :",
    ),
    (
        "faults: a sensor that never starts isn't named",
        CORE,
        "waited_[part] > cfg_.starting :",
        "false :",
    ),
    (
        "faults: a sensor is blamed for waiting its turn",
        CORE,
        "if (fresh || (setting_up >= 0 && setting_up != part)) return;",
        "if (fresh) return;",
    ),
    (
        "faults: a sensor that hangs in its set-up isn't named",
        CORE,
        "(setting_up >= 0 && setting_up != part)",
        "setting_up >= 0",
    ),
    (
        "faults: the wrong sensor named",
        CORE,
        "gap_[part] > timeout) faults_ |= silent(part);",
        "gap_[part] > timeout) faults_ |= silent(part ^ 1);",
    ),
    (
        "faults: depth sensor not named",
        CORE,
        "quiet(kDepthPart + i, cfg_.depth_timeout)",
        "{}",
    ),
    (
        "faults: battery sensor not named",
        CORE,
        "  quiet(kBatteryPart, cfg_.battery_timeout);\n",
        "",
    ),
    (
        "faults: silent motor not named",
        CORE,
        "longest > cfg_.motor_timeout && m.age > cfg_.motor_timeout / 2",
        "false",
    ),
    (
        "faults: only the first silent motor named",
        CORE,
        "m.age > cfg_.motor_timeout / 2",
        "m.age > cfg_.motor_timeout",
    ),
    (
        "faults: only the first motor's error named",
        CORE,
        "in_state_ <= kMotorsStillOn",
        "false",
    ),
    (
        "faults: motor that never starts not named",
        CORE,
        "if (motor_[i].age > cfg_.motor_timeout) faults_ |= silent(kMotorPart + i);",
        "{}",
    ),
    (
        "faults: wrong motor's error",
        CORE,
        "faults_ |= kMotorError << i;",
        "faults_ |= kMotorError << (1 - i);",
    ),
    (
        "faults: both motors run away",
        CORE,
        "if (runaway_for_ > cfg_.runaway_time && fast[i])",
        "if (runaway_for_ > cfg_.runaway_time)",
    ),
    (
        "faults: forgotten once he has stopped",
        CORE,
        "faults_ | (state_ == State::Stopped ? blamed_ : 0)",
        "faults_",
    ),
    ("faults: kept for the next stop", CORE, "    blamed_ = 0;\n", ""),
    (
        "faults: second fault in a stop not named",
        CORE,
        "      blamed_ |= faults_;\n      if (fresh_ack_",
        "      if (fresh_ack_",
    ),
    (
        "faults: missed readings not counted",
        CORE,
        "misses_[part] = static_cast<uint8_t>(misses_[part] + missed() - before);",
        "(void)before;",
    ),
    (
        "faults: only the first missed reading counts",
        CORE,
        "(gap - every / 2) / every;",
        "1;",
    ),
    (
        "faults: missed replies not counted",
        CORE,
        "if (!answered && state_ == State::Run) misses_[kMotorPart + asked_]++;",
        "",
    ),
    (
        "faults: replies missed while parked",
        CORE,
        "!answered && state_ == State::Run",
        "!answered",
    ),
    (
        "faults: Pi forgets when a count wraps",
        LINK,
        "(s.misses[part] - before) & 0xFF",
        "max(0, s.misses[part] - before)",
    ),
    (
        "faults: Pi miscounts after a restart",
        LINK,
        "restarted = s.boot != last.boot",
        "restarted = False",
    ),
    ("faults: every start looks the same", CORE, "  u8(boot_);", "  u8(0);"),
    (
        "motor: quiet Mac leaves it turning",
        BENCH,
        "(quiet_ > kMotorQuiet || !power_)) held_ = true;",
        "!power_) held_ = true;",
    ),
    (
        "motor: starts again when the Mac comes back",
        BENCH,
        "  if (cmd_.turn == Turn::kBrake) held_ = false;",
        "  if (cmd_.turn == Turn::kBrake || quiet_ == 0) held_ = false;",
    ),
    (
        "motor: silence outlasts the Mac",
        BENCH,
        "driven_ && cmd_.turn != Turn::kBrake &&",
        "driven_ && cmd_.turn == Turn::kSpeed &&",
    ),
    ("motor: any speed at any voltage", BENCH, "(too_fast || !power_)", "!power_"),
    ("motor: too fast only forwards", BENCH, " || cmd_.rpm < -kSlowRpm", ""),
    ("motor: fast with no reading", BENCH, "volts_mv < kFastFrom || ", ""),
    (
        "motor: 100 rpm is too fast",
        BENCH,
        "cmd_.rpm > kSlowRpm",
        "cmd_.rpm >= kSlowRpm",
    ),
    ("motor: fast allowed at 19 V", BENCH_H, "kFastTo = 14600;", "kFastTo = 19600;"),
    (
        "motor: braked by itself, and nobody told",
        BENCH,
        " | (held_ ? kHeld : 0)",
        "",
    ),
    (
        "motor: spoken to on the robot",
        BENCH_H,
        '{"robot", 14600, 3200, 15000, true, false, false}',
        '{"robot", 14600, 3200, 15000, true, true, false}',
    ),
    (
        "motor: spoken to as it wakes",
        BENCH,
        "  if (turn == Turn::kNothing) return false;\n",
        "",
    ),
    ("motor: position misread", BENCH, "last_sent_ == Turn::kAsk ?", "false ?"),
    ("motor: its own current not passed on", BENCH, "r.amps * 1000", "0"),
    (
        "motor: its own current taken before it's steady",
        MOTOR,
        "for t, a in self.own if t > STEADY",
        "for t, a in self.own",
    ),
    ("motor: errors forgotten", BENCH, "errors_ |= r.error;", "errors_ = 0;"),
    (
        "motor: power goes before the brake",
        BENCH_RIG,
        "if self.pico.driven:",
        "if False:",
    ),
    (
        "motor: brakes only if it's being driven now",
        BENCH_RIG,
        "if self.pico.driven:",
        "if self.pico.turn is Turn.SPEED:",
    ),
    (
        "motor: held and not noticed",
        BENCH_RIG,
        "if Flag.HELD in state.flags:",
        "if False:",
    ),
    (
        "motor: slow is good enough",
        MOTOR,
        '> limits["speed_error"]',
        '> 10 * limits["speed_error"]',
    ),
    ("motor: errors don't matter", MOTOR, 'if one["errors"]:', "if False:"),
    ("motor: voltage doesn't matter", MOTOR, 'if one["volts_most"] >=', "if 0 >="),
    (
        "motor: stall current doesn't matter",
        MOTOR,
        'most >= run.limits["below_a"]',
        "False",
    ),
    ("motor: pull that wasn't held", MOTOR, "if still_turning > 3:", "if False:"),
    ("motor: 11 V judged", MOTOR, 'if volts < limits["judged_from_v"]:', "if False:"),
    (
        "motor: any wake-up mode will do",
        MOTOR,
        "if later.mode != SPEED_LOOP:",
        "if False:",
    ),
    (
        "motor: channel 0 not checked",
        MOTOR,
        "if abs(found - volts) > 0.4:",
        "if False:",
    ),
    (
        "motor: tripped supply not noticed",
        MOTOR,
        "if volts < rig.supply.volts - 0.3:",
        "if False:",
    ),
    ("motor: silent motor not noticed", MOTOR, "if motor.age > 100:", "if False:"),
    (
        "motor: brake timed from too late",
        BENCH_ANALYSIS,
        "        if f.motor == motor and f.start >= told and f.rpm == 0:",
        "        if f.motor == motor and f.start >= told + 0.05 and f.rpm == 0:",
    ),
    (
        "motor: passes before anyone has answered",
        BENCH_RESULTS,
        "return None if self.passed and self.asks else self.passed",
        "return self.passed",
    ),
    (
        "motor: an answer rescues a failure",
        BENCH_RESULTS,
        'summary["passed"] is not False and all(right)',
        "all(right)",
    ),
    ("motor: answered twice", BENCH_RESULTS, 'if "said" in summary:', "if False:"),
    ("motor: any number will do", BENCH_RESULTS, "number >= ask.least", "True"),
    (
        "motor: any word will do",
        BENCH_RESULTS,
        'in ("", said)',
        "in (ask.wanted, said)",
    ),
    (
        "gate: made with him running",
        BENCH,
        "up() && !(cmd_.outputs & kRunning);",
        "up();",
    ),
    (
        "gate: made with motors there",
        BENCH,
        "power_ && kProfiles[cmd_.profile].drives_pulse &&",
        "power_ &&",
    ),
    (
        "gate: made before he's in reset",
        BENCH,
        " && reset_for_ >= kApart;",
        ";",
    ),
    (
        "gate: he's let out too soon",
        BENCH_H,
        "cmd_.outputs & ~(let_go_for_ < kApart ? kRunning : 0)",
        "cmd_.outputs",
    ),
    ("gate: made with the power off", BENCH, "may = power_ && ", "may = up() && "),
    ("gate: low limit ignored", BENCH_TESTS, 'limits["least_v"] <= volts[0]', "True"),
    ("gate: high limit ignored", BENCH_TESTS, 'volts[1] <= limits["most_v"]', "True"),
    (
        "gate: grounded wire ignored",
        BENCH_TESTS,
        'grounded <= limits["grounded_v"]',
        "True",
    ),
    (
        "gate: too soon ignored",
        BENCH_TESTS,
        'limits[f"{way}_least_s"] <= min(took)',
        "True",
    ),
    (
        "gate: too late ignored",
        BENCH_TESTS,
        'max(took) <= limits[f"{way}_most_s"]',
        "True",
    ),
    (
        "gate: timed from any edge",
        BENCH_TESTS,
        "if k == Kind.PULSE][-1]",
        "if k == Kind.PULSE][-3]",
    ),
    (
        "bench: halts without waiting for the watchdog",
        BENCH_PROBE,
        '"halt", "sleep 100"',
        '"halt"',
    ),
    (
        "bench: loads with the watchdog on",
        BENCH_PROBE,
        'self._run(f"mww {WATCHDOG} 0", f"program',
        'self._run(f"program',
    ),
    (
        "bench: probe's failure ignored",
        BENCH_PROBE,
        "if self._process.returncode or DONE not in self.said:",
        "if False:",
    ),
    (
        "bench: probe that said nothing believed",
        BENCH_PROBE,
        "if self._process.returncode or DONE not in self.said:",
        "if self._process.returncode:",
    ),
    (
        "bench: anything loaded is the right one",
        BENCH_PROBE,
        "return DIFFERS in self.said",
        "return False",
    ),
    (
        "bench: loaded for ever after a failed load",
        BENCH_CLI,
        '    memory.loaded = "unknown: the last load failed"\n',
        "",
    ),
    (
        "bench: loaded firmware not checked",
        BENCH_CLI,
        "if job.differs else code",
        "if False else code",
    ),
    (
        "bench: probe used with it held in reset",
        BENCH_RIG,
        "self.pico.power, self.pico.outputs = False, Output.RUNNING",
        "pass",
    ),
    (
        "bench: halting test starts without a probe",
        BENCH_TESTS,
        "if experiment.halts and rig.halt is None:",
        "if False:",
    ),
    (
        "floor: sums believe the wheels",
        FLOOR,
        "stop.rate = speed**2 / (2 * far)",
        "stop.rate = stop.wheels",
    ),
    (
        "floor: his tilt left in",
        FLOOR,
        "level = G * (ahead - tilt)",
        "level = G * ahead",
    ),
    (
        "floor: mounting's direction ignored",
        FLOOR,
        "            1 if gravity > 0 else -1,",
        "            1,",
    ),
    (
        "floor: tilt's direction ignored",
        FLOOR,
        "            1 if change(tilt) > 0 else -1,",
        "            1,",
    ),
    ("floor: flat book accepted", FLOOR, "if angle < 2:", "if False:"),
    (
        "floor: angle needn't match the acceleration",
        FLOOR,
        "- 1) > 0.15:",
        "- 1) > 15:",
    ),
    (
        "floor: sensor that disagrees believed",
        FLOOR,
        "if abs(speed - lost) > max(",
        "if 0 > max(",
    ),
    (
        "floor: missing readings ignored",
        FLOOR,
        "if np.diff(seen).max() > 0.025:",
        "if False:",
    ),
    (
        "floor: any stop counts",
        FLOOR,
        'if (causes := Hazard(stopped[0]["causes"])) != Hazard.LINK_LOST:',
        'if not (causes := Hazard(stopped[0]["causes"])):',
    ),
    ("floor: obstacle ahead ignored", FLOOR, 'if any(s["limits"] for', "if any(0 for"),
    (
        "floor: sliding never noticed",
        FLOOR,
        "return self.wheels > SLID * self.rate",
        "return False",
    ),
    (
        "floor: average instead of the slowest",
        FLOOR,
        "min(every, key=lambda s: s.rate, default=None)",
        "max(every, key=lambda s: s.rate, default=None)",
    ),
    ("floor: no margin", FLOOR, "self.worst.rate * (1 - MARGIN)", "self.worst.rate"),
    (
        "floor: answers with stops missing",
        FLOOR,
        "if self.worst is None or self.missing:",
        "if self.worst is None:",
    ),
    (
        "floor: slow stops counted",
        FLOOR,
        "            if stop.full_speed:",
        "            if True:",
    ),
    (
        "floor: stops that don't count counted",
        FLOOR,
        "return [s for s in self.stops if not s.why_not]",
        "return self.stops",
    ),
    (
        "floor: film's disagreement ignored",
        FLOOR,
        "elif abs(off := mean(ratios) - 1) > AGREE:",
        "elif abs(off := mean(ratios) - 1) > 9:",
    ),
    ("floor: film not needed", FLOOR, "if len(ratios) < FILMED:", "if False:"),
    (
        "floor: low battery not needed",
        FLOOR,
        "        if most < STOPS:",
        "        if False:",
    ),
    ("floor: worse braking not said", FLOOR, "if self.decel < now:", "if False:"),
    (
        "floor: film of a short stop accepted",
        FLOOR,
        'if plan["speed"] != config("v_forward"):',
        "if False:",
    ),
    ("floor: half a film accepted", FLOOR, "if moving < 3 or still < 3 or", "if"),
    (
        "floor: simulated stops published",
        FLOOR,
        '"raw" if simulated else "results"',
        '"results"',
    ),
    (
        "floor: file's name published",
        FLOOR,
        'measure(f"{number}.{n}", r',
        "measure(p.name, r",
    ),
    (
        "floor: any name for a floor",
        RUN,
        'if len(self.floor) != 1 or not "A" <= self.floor <= "Z":',
        "if False:",
    ),
    ("floor: damaged reading accepted", RUN, "or sum(p[2:18]) & 0xFF != p[18]:", ":"),
    ("floor: clears any stop", RUN, "if s.causes & ~mine:", "if False:"),
    (
        "floor: never talks before clearing",
        RUN,
        "            link.park()  # it has to hear from the Pi again first\n",
        "",
    ),
    (
        "floor: drives on after another stop",
        RUN,
        "so go quiet at once\n                break\n",
        "so go quiet at once\n",
    ),
    (
        "floor: sets off after a stop",
        RUN,
        "        if stopped and speed is not None:\n            continue\n",
        "",
    ),
    (
        "floor: worse wheel ignored",
        FLOOR,
        "far += math.radians(stop.turned_deg)",
        "far += 0 * math.radians(stop.turned_deg)",
    ),
    (
        "floor: only ever one stage",
        FLOOR,
        "if alone - best < 25 *",
        "if alone - best < 1e9 *",
    ),
    (
        "floor: noise taken for a second stage",
        FLOOR,
        "if alone - best < 25 *",
        "if alone - best < 0 *",
    ),
    (
        "floor: turn from the motors' own timing counted",
        FLOOR,
        'speed * TURNS / config("track")',
        '0 * TURNS / config("track")',
    ),
    (
        "floor: old readings kept",
        RUN,
        "    while source.read(4096):\n        pass\n",
        "    source.read(4096)\n",
    ),
    (
        "floor: person needn't have looked",
        RUN,
        "    if looked:\n",
        "    if True:\n",
    ),
    ("floor: held once, stuck for good", RUN, " | Hazard.PUSHING", ""),
    (
        "floor: drives off with a bump still there",
        RUN,
        "if s.hazards & DIRECTIONAL:",
        "if False:",
    ),
    (
        "floor: faults cleared too",
        RUN,
        "if s.causes & ~mine:",
        "if not looked and s.causes & ~mine:",
    ),
    (
        "floor: bump while stopping ignored",
        FLOOR,
        'if moving and s["state"] == "STOPPED"',
        'if False and s["state"] == "STOPPED"',
    ),
    (
        "floor: floor with nothing good forgotten",
        FLOOR,
        'floors |= {stop.plan["floor"] for stop in session.stops}',
        'floors |= {stop.plan["floor"] for stop in session.good}',
    ),
    (
        "floor: long slide cut short",
        FLOOR,
        "np.geomspace(0.01, 0.8, 30)",
        "np.geomspace(0.01, one.lasts * 1.2, 30)",
    ),
    (
        "floor: upside down accepted",
        FLOOR,
        "if max(leans) > 3000:",
        "if max(leans) > 90000:",
    ),
]


def tests(root: Path, file: str) -> list[str]:
    """A component's own tests, the likeliest first, to be quicker. Not the Pi's: a
    rule here has to be noticed here, and they need files that aren't copied."""
    if file in (FLOOR, RUN):
        return ["test/unit/test_bench_floor.py"]
    if file == SENSORS:
        return ["test/unit/test_safety_sensors.py"]
    if file == MOTOR:
        return ["test/unit/test_bench_motor.py"]

    def found(*names: str) -> list[str]:  # from the root, as pytest will name them
        unit = root / "test/unit"
        return [f"test/unit/{f.name}" for n in names for f in sorted(unit.glob(n))]

    if file.startswith("bench/"):
        return found("test_bench_*.py")
    head = ["test_head_*.py", "test_neck_*.py"]
    names = [*head, "test_safety_*.py"]
    if not ("head" in file or "neck" in file):
        names = ["test_safety_*.py", *head]
    return found(*names)


def snapshot(base: Path) -> None:
    """One copy at the start, so that editing meanwhile can't change the answers.
    `build` goes too, dates and all. Then only what a sabotage touches is compiled
    again, because the edited file is newer."""
    rest = shutil.ignore_patterns("emulator", "runs", "raw", "__pycache__")

    def skip(folder: str, names: list[str]) -> set[str]:
        big = {"build"} if Path(folder).name == "firmware" else set[str]()
        return rest(folder, names) | big & {*names}

    folders = (
        "src",
        "test",
        "safety-controller",
        "head-controller",
        "hygiene",
        "bench",
    )
    for folder in folders:
        shutil.copytree(ROOT / folder, base / folder, ignore=skip)
    shutil.copy(ROOT / "pyproject.toml", base)


def noticed(copy: Path, tests: list[str]) -> tuple[str | None, str]:
    """The first of these tests to fail, or none. If they never ran, why not."""
    how = "-x", "-p", "no:cacheprovider"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *how, *tests],
        cwd=copy,
        env={**os.environ, "PYTHONPATH": str(copy / "src")},
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return None, ""
    for line in result.stdout.splitlines():
        if line.startswith("FAILED "):
            name = line.removeprefix("FAILED ").split(" - ")[0].split("[")[0]
            return name.removeprefix("test/unit/"), ""
    # A compile error or an import error isn't a test noticing.
    last = (result.stdout + result.stderr).strip().splitlines()[-1:]
    return None, f"exit {result.returncode}, {last}"


def attempt(base: Path, item: Rule, last: str | None) -> tuple[bool, str]:
    """Did a test notice? Which, or what went wrong."""
    _, file, old, new = item
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / "copy"
        shutil.copytree(base, copy)
        target = copy / file
        text = target.read_text()
        if text.count(old) == 0:
            return False, "OUT OF DATE: that text is no longer in the code"
        target.write_text(text.replace(old, new, 1))
        if last and (copy / "test/unit" / last.split("::")[0]).exists():
            again, _ = noticed(copy, [f"test/unit/{last}"])
            if again:
                return True, again
        test, why = noticed(copy, tests(copy, file))
    if test:
        return True, test
    return False, f"BROKEN: {why}" if why else "SURVIVED: no test noticed"


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    chosen = [s for s in SABOTAGE if wanted in s[0]]
    # These break nothing. If the tests fail anyway, the rest means nothing.
    nothing: list[Rule] = [("nothing", file, "", "") for file in (CORE, BENCH)]
    last: dict[str, str] = json.loads(KEPT.read_text()) if KEPT.exists() else {}
    now: dict[str, str] = {}
    broken: list[str] = []
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch) / "base"
        snapshot(base)
        every = [*nothing, *chosen]
        answers = side_by_side(lambda s: attempt(base, s, last.get(s[0])), every)
        for item, (ok, said) in zip(every, answers, strict=True):
            if item in nothing:
                if "SURVIVED" not in said:
                    broken.append(said)
                continue
            if ok:
                now[item[0]] = said
            said = said.split("::")[-1]
            print(f"{'caught ' if ok else 'MISSED '} {item[0]:34} {said}", flush=True)
    names = {s[0] for s in SABOTAGE}
    kept = {k: v for k, v in sorted({**last, **now}.items()) if k in names}
    KEPT.write_text(json.dumps(kept, indent=1) + "\n")
    print(f"{len(now)} of {len(chosen)} caught")
    if broken:
        print(f"MEANS NOTHING: the tests fail with nothing broken. {broken}")
        return 1
    return 0 if len(now) == len(chosen) else 1


if __name__ == "__main__":
    sys.exit(main())
