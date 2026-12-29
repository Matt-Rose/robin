// A simulated bench: the bench Pico's real decisions, wired to the simulated robot, with a C interface.
// The supply's front end is simulated in Python (simulated.py), because it's a serial port. 1 ms steps.
#include <array>

#include "../../safety-controller/sim/sim.cpp"
#include "../core/bench.hpp"

namespace {
constexpr double kNever = 1e18;

// A motor alone on the bench, with the supply's diode and capacitor. What it does isn't known yet, so every guess is a
// knob. alone: 1 and it's there, instead of the robot. per_volt: rpm, flat out. tracks: how much of the speed asked for
// it reaches. cord: 1 and its wheel is held by a scale, which pulls newtons. when_quiet: 0 it holds its speed, 1 coasts,
// 2 brakes. slows: rpm lost each second while braking, slow_after: ms before it starts. wakes_turning: rpm, until it's
// spoken to. inertia: kg m2. All of its energy goes into the capacitor, which is the unkind guess. trouble: error bits. cable_out: nothing gets through. deaf: it answers, and turns as it did.
// says: how much of the current that turns it, it reports. Nobody knows yet if it's all.
struct Alone {
  double alone = 0, per_volt = 11.1, tracks = 1, cord = 0, newtons = 38, when_quiet = 1, slows = 600, slow_after = 3;
  double stalled_amps = 1.9, wakes_as = 2, wakes_turning = 0, trouble = 0, cable_out = 0, deaf = 0, says = 1;
  double inertia = 7.2e-4;  // so that 200 rpm at 19.0 V would reach 20.7, as hardware worked out: order 31
  double boot = 0, rpm = 0, target = 0, turns = 0, volts = 0, amps = 0, pull = 0, stalled = 0, resting = 0, spoken = 0;
  double told_to_brake = 0, turning = 0;  // turning: A, in its coils
  bool braking = false;
  std::deque<Reply> bus;

  double* knob(const std::string& n) {
    const std::pair<const char*, double*> all[] = {{"alone", &alone}, {"per_volt", &per_volt}, {"tracks", &tracks}, {"cord", &cord},
        {"newtons", &newtons}, {"when_quiet", &when_quiet}, {"slows", &slows}, {"slow_after", &slow_after}, {"stalled_amps", &stalled_amps},
        {"wakes_as", &wakes_as}, {"wakes_turning", &wakes_turning}, {"trouble", &trouble}, {"cable_out", &cable_out}, {"deaf", &deaf}, {"inertia", &inertia},
        {"says", &says}, {"rpm", &rpm}, {"amps", &amps}, {"pull", &pull}, {"motor_volts", &volts}};
    for (const auto& [name, at] : all)
      if (n == name) return at;
    return nullptr;
  }
  bool awake() const { return boot > 300; }

  void hear(double t, const uint8_t* f) {
    if (!awake() || cable_out != 0 || f[0] != 1 || crc_table_free(f, 9) != f[9]) return;
    const bool ask = f[1] == 0x74;
    if (f[1] == 0x64 && deaf == 0) {
      const bool brake = f[7] == 0xFF && wakes_as == 2;
      if (brake && !braking) told_to_brake = t;
      braking = brake;
      target = static_cast<int16_t>(f[2] << 8 | f[3]) * tracks;
    }
    if (!ask) spoken = t;
    const int16_t v = static_cast<int16_t>(lround(rpm));
    const double turn = turns - floor(turns);
    const uint16_t at = static_cast<uint16_t>(turn * 32767);
    const auto own = static_cast<int16_t>(lround(turning * says * 32767 / 8));
    std::vector<uint8_t> r = {1, static_cast<uint8_t>(wakes_as), static_cast<uint8_t>(own >> 8), static_cast<uint8_t>(own), static_cast<uint8_t>(v >> 8), static_cast<uint8_t>(v),
                              static_cast<uint8_t>(ask ? 25 : at >> 8), static_cast<uint8_t>(ask ? static_cast<int>(turn * 255) : at & 255),
                              static_cast<uint8_t>(static_cast<int>(trouble) | (resting > 0 ? 8 : 0)), 0};
    r[9] = crc_table_free(r.data(), 9);
    bus.push_back({t + 2, r});
  }
  void step(double t, double lead) {
    constexpr double kFarads = 0.0047;
    const double from = lead - 0.3 - 0.07 * amps;
    if (volts < from) volts += (from - volts) / 5;
    else volts = std::max(0.0, volts - (amps + 0.015) / kFarads / 1000);
    boot = volts > 9 ? boot + 1 : 0;
    if (boot == 300) { rpm = target = wakes_turning; braking = false; spoken = t; }
    const double was = rpm, top = per_volt * volts;
    bool drag = !awake(), brake = awake() && braking && t - told_to_brake >= slow_after;
    if (awake() && !braking && t - spoken > 100 && wakes_turning == 0) { drag = when_quiet == 1; brake = when_quiet == 2; }
    if (resting > 0) { resting -= 1; drag = true; brake = false; }
    pull = 0;
    if (drag) rpm -= std::copysign(std::min(fabs(rpm), 0.02), rpm);
    else if (brake) rpm -= std::copysign(std::min(fabs(rpm), slows / 1000), rpm);
    else if (!braking) rpm += (std::clamp(target, -top, top) - rpm) / 60;
    if (cord != 0) {
      rpm = 0;
      if (awake() && !drag && !braking && target != 0) pull = newtons;
    }
    stalled = pull > 0 ? stalled + 1 : 0;
    if (stalled > 5000) resting = 5000;
    if (brake) {  // the energy has nowhere else to go
      const double w = was * M_PI / 30, v = rpm * M_PI / 30;
      volts = sqrt(volts * volts + inertia * (w * w - v * v) / kFarads);
    }
    turns += rpm / 60000;
    const double pushing = std::max(0.0, fabs(rpm) - fabs(was)) * 1.2;
    // The maker's 0.75 Nm for each A, at a rim of 50.35 mm. 0.1 A to turn with nothing on it. It takes a while to build up (a guess).
    const double needs = !awake() || drag || braking ? 0 : pull > 0 ? std::copysign(pull * 0.05035 / 0.75, target) : rpm != 0 ? std::copysign(0.1, rpm) : 0;
    turning += (needs - turning) / 300;
    amps = !awake() ? 0.02 : brake && rpm != 0 ? 0 : pull > 0 ? stalled_amps : drag || brake || braking ? 0.05 : 0.05 + fabs(rpm) * 0.0015 + pushing;
  }
};

struct World {
  Sim robot;
  Alone motor;
  bench::Bench pico;
  // What a test can set. volts: at the supply's terminals. hand_switch: the one in the positive lead.
  // pico_alive: 0 and the bench Pico has crashed, with its pins let go. rc_ms: with a known resistor and capacitor on
  // channel 0 instead of the robot, their time constant. clock_error: of the bench Pico's clock, as a fraction.
  double volts = 0, hand_switch = 1, button = 0, pico_alive = 1, rc_ms = 0, clock_error = 0, gain = 1, lose = 0;
  double probe_supply = 0;  // channel 0 on the supply, to calibrate it, and not after the robot's relay
  double probe_loose = 0;   // with a motor alone: channel 0 on nothing
  // The gate of the relay's transistor: its voltage while pulsing, with the charger's wire grounded too, and how long
  // it takes to fall to 0.65 V after the last edge, with the pulse stuck low or high.
  double gate_volts = 3.7, gate_grounded = 0.2, gate_low_ms = 40, gate_high_ms = 225;
  double since_edge = 1e9, fights = 0;  // fights: ms in which both Picos could drive the pulse
  double cap = 0, gate = 0, lead = 0;
  bool was_running = false, was_pin = false;
  std::vector<uint8_t> rx, tx;
  std::vector<std::array<uint16_t, bench::kChannels>> pending;
  uint32_t pending_from = 0;
  std::vector<bench::Event> events;
  uint32_t rng = 7;
  int turn = 0;
  uint16_t dropped = 0;

  World() { robot.reset_at = kNever; }
  double noise() { rng = rng * 1664525u + 1013904223u; return (rng >> 8) / 16777216.0 - 0.5; }
  uint32_t us(double ms) { return static_cast<uint32_t>(static_cast<uint64_t>(ms * 1000 * (1 + clock_error))); }
  uint16_t counts(double v, double share) {
    return static_cast<uint16_t>(std::clamp(v * share * gain / 3.3 * 4095 + noise() * 3, 0.0, 4095.0));
  }
  void send(const uint8_t* b, size_t n) { tx.insert(tx.end(), b, b + n); }

  void step() {
    const double now = robot.t + 1;
    uint8_t out[kMaxPacket];
    pico.tick(static_cast<uint32_t>(now), button != 0, static_cast<uint32_t>(motor.alone != 0 ? (probe_loose != 0 ? 0 : motor.volts * 1017) : std::max(robot.rail, lead * 1000)), rx.data(), pico_alive ? rx.size() : 0);
    rx.clear();
    const uint8_t set = pico_alive ? pico.outputs() : 0;
    lead = pico_alive && pico.power() && hand_switch ? volts : 0;

    robot.p.button = !(set & bench::kStopReleased) || !(set & bench::kCoilContact);
    robot.p.charger = !(set & bench::kChargerPinClear) || !(set & bench::kChargerWireClear);
    robot.p.bump_left = !(set & bench::kLeftReleased);
    robot.p.bump_right = !(set & bench::kRightReleased);
    robot.p.battery_mv = lead * 1000;
    const bool running = motor.alone == 0 && lead > 9 && set & bench::kRunning;
    if (running && !was_running) robot.reset_at = robot.t;
    if (!running) {
      robot.ctl.reset();
      robot.pin = pico_alive && pico.drives_pulse() && pico.pulse();
      robot.reset_at = kNever;
      robot.resets = 0;
    }
    if (lead < 9) robot.coil_hold = robot.coil_on = robot.pump = 0;
    was_running = running;
    const double asked = robot.asked_at;
    robot.step();

    const bool record = pico_alive && pico.record();
    if (motor.alone != 0) {
      uint8_t f[kMotorFrame];
      if (pico_alive && pico.to_motor(static_cast<uint32_t>(now), f)) {
        bytes(record, now, bench::kToMotors, f);
        motor.hear(now, f);
      }
      motor.step(now, lead);
      while (!motor.bus.empty() && motor.bus.front().due <= now) {
        bytes(record, now, bench::kFromMotors, motor.bus.front().bytes.data());
        pico.from_motor(static_cast<uint32_t>(now), motor.bus.front().bytes.data(), kMotorFrame);
        motor.bus.pop_front();
      }
    }
    if (running && pico_alive && pico.drives_pulse()) fights += 1;
    since_edge = robot.pin != was_pin ? 0 : since_edge + 1;
    if (robot.pin != was_pin) note(record, now, bench::kPulse, robot.pin);
    was_pin = robot.pin;
    if (robot.asked_at != asked) bytes(record, now, bench::kToMotors, robot.asked);
    for (const Reply& r : robot.bus)
      if (r.due == robot.t + 1) bytes(record, r.due, bench::kFromMotors, r.bytes.data());

    if (rc_ms > 0) cap = set & bench::kTimingCheck ? 3.3 : cap * exp(-1 / rc_ms);
    const bool grounded = !(set & bench::kChargerWireClear);
    const double falls_in = (robot.pin ? gate_high_ms : gate_low_ms) / log(gate_volts / 0.65);
    gate = grounded ? gate_grounded : gate_volts * exp(-since_edge / falls_in);
    if (record) {
      if (pending.empty()) pending_from = us(now);
      for (int i = 0; i < 10; i++) {
        const double fall = rc_ms > 0 ? cap * exp(-i / 10.0 / rc_ms) : probe_supply != 0 ? lead : robot.rail / 1000;
        if (motor.alone != 0) pending.push_back({counts(probe_supply != 0 ? lead : motor.volts, 15.0 / 115), 0, 0});
        else pending.push_back({counts(fall, 15.0 / 115), counts(lead, 15.0 / 115), counts(grounded ? gate : gate * exp(-i / 10.0 / falls_in), 0.5)});
        if (static_cast<int>(pending.size()) < bench::kMostSamples) continue;
        if (lose > 0) { lose -= 1; dropped++; }
        else send(out, bench::samples(pending_from, reinterpret_cast<const uint16_t(*)[bench::kChannels]>(pending.data()), bench::kMostSamples, out));
        pending.clear();
        pending_from = us(now + (i + 1) / 10.0);
      }
    } else {
      pending.clear();
    }
    while (!events.empty()) {
      const int n = std::min<int>(bench::kMostEvents, static_cast<int>(events.size()));
      send(out, bench::events(events.data(), n, out));
      events.erase(events.begin(), events.begin() + n);
    }
    if (pico_alive && static_cast<long>(robot.t) % 50 == 0) {
      send(out, pico.state(us(now), dropped, out));
      send(out, bench::Bench::profile(turn, out));
      turn = (turn + 1) % bench::kProfileCount;
    }
  }
  void note(bool record, double ms, uint8_t kind, uint8_t value) {
    if (record) events.push_back({us(ms), kind, value});
  }
  void bytes(bool record, double ms, uint8_t kind, const uint8_t* b) {
    for (int i = 0; i < static_cast<int>(kMotorFrame); i++) note(record, ms + i * 0.0868, kind, b[i]);
  }
  double* knob(const std::string& n) {
    if (n == "volts") return &volts;
    if (n == "hand_switch") return &hand_switch;
    if (n == "press") return &button;
    if (n == "pico_alive") return &pico_alive;
    if (n == "rc_ms") return &rc_ms;
    if (n == "clock_error") return &clock_error;
    if (n == "gain") return &gain;
    if (n == "lose") return &lose;
    if (n == "probe_supply") return &probe_supply;
    if (n == "probe_loose") return &probe_loose;
    if (n == "gate_volts") return &gate_volts;
    if (n == "gate_grounded") return &gate_grounded;
    if (n == "gate_low_ms") return &gate_low_ms;
    if (n == "gate_high_ms") return &gate_high_ms;
    return motor.knob(n);
  }
};
}  // namespace

extern "C" {
World* bench_new() { return new World; }
void bench_free(World* w) { delete w; }
void bench_step(World* w, int ms) { while (ms--) w->step(); }
void bench_feed(World* w, const uint8_t* b, int n) { w->rx.insert(w->rx.end(), b, b + n); }
int bench_read(World* w, uint8_t* b, int max) {
  const int n = std::min<int>(max, static_cast<int>(w->tx.size()));
  std::copy_n(w->tx.begin(), n, b);
  w->tx.erase(w->tx.begin(), w->tx.begin() + n);
  return n;
}
void bench_robot_feed(World* w, const uint8_t* b, int n) { sim_feed(&w->robot, b, n); }
int bench_robot_read(World* w, uint8_t* b, int max) { return sim_read(&w->robot, b, max); }
int bench_set(World* w, const char* n, double v) {
  if (double* k = w->knob(n)) { *k = v; return 1; }
  return w->robot.set(n, v);
}
double bench_get(World* w, const char* n) {
  const std::string s = n;
  if (s == "lead") return w->lead;
  if (s == "power") return w->pico.power();
  if (s == "outputs") return w->pico.outputs();
  if (s == "fights") return w->fights;
  if (s == "pulses") return w->pico.drives_pulse();
  if (const double* k = w->motor.knob(s)) return *k;
  return w->robot.get(s);
}
}
