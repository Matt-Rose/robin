// A simulated bench: the bench Pico's real decisions, wired to the simulated robot, with a C interface.
// The supply's front end is simulated in Python (simulated.py), because it's a serial port. 1 ms steps.
#include <array>

#include "../../safety-controller/sim/sim.cpp"
#include "../core/bench.hpp"

namespace {
constexpr double kNever = 1e18;

struct World {
  Sim robot;
  bench::Bench pico;
  // What a test can set. volts: at the supply's terminals. hand_switch: the one in the positive lead.
  // pico_alive: 0 and the bench Pico has crashed, with its pins let go. rc_ms: with a known resistor and capacitor on
  // channel 0 instead of the robot, their time constant. clock_error: of the bench Pico's clock, as a fraction.
  double volts = 0, hand_switch = 1, button = 0, pico_alive = 1, rc_ms = 0, clock_error = 0, gain = 1, lose = 0;
  double probe_supply = 0;  // channel 0 on the supply, to calibrate it, and not after the robot's relay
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
    pico.tick(static_cast<uint32_t>(now), button != 0, static_cast<uint32_t>(std::max(robot.rail, lead * 1000)), rx.data(), pico_alive ? rx.size() : 0);
    rx.clear();
    const uint8_t set = pico_alive ? pico.outputs() : 0;
    lead = pico_alive && pico.power() && hand_switch ? volts : 0;

    robot.p.button = !(set & bench::kStopReleased) || !(set & bench::kCoilContact);
    robot.p.charger = !(set & bench::kChargerPinClear) || !(set & bench::kChargerWireClear);
    robot.p.bump_left = !(set & bench::kLeftReleased);
    robot.p.bump_right = !(set & bench::kRightReleased);
    robot.p.battery_mv = lead * 1000;
    const bool running = lead > 9 && set & bench::kRunning;
    if (running && !was_running) robot.reset_at = robot.t;
    if (!running) {
      robot.ctl.reset();
      robot.pin = false;
      robot.reset_at = kNever;
      robot.resets = 0;
    }
    if (lead < 9) robot.coil_hold = robot.coil_on = robot.pump = 0;
    was_running = running;
    const double asked = robot.asked_at;
    robot.step();

    const bool record = pico_alive && pico.record();
    if (robot.pin != was_pin) note(record, now, bench::kPulse, robot.pin);
    was_pin = robot.pin;
    if (robot.asked_at != asked) bytes(record, now, bench::kToMotors, robot.asked);
    for (const Reply& r : robot.bus)
      if (r.due == robot.t + 1) bytes(record, r.due, bench::kFromMotors, r.bytes.data());

    if (rc_ms > 0) cap = set & bench::kTimingCheck ? 3.3 : cap * exp(-1 / rc_ms);
    gate = robot.pump > 0 ? 4.5 : gate * 0.8;
    if (record) {
      if (pending.empty()) pending_from = us(now);
      for (int i = 0; i < 10; i++) {
        const double fall = rc_ms > 0 ? cap * exp(-i / 10.0 / rc_ms) : probe_supply != 0 ? lead : robot.rail / 1000;
        pending.push_back({counts(fall, 15.0 / 115), counts(lead, 15.0 / 115), counts(gate, 0.5)});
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
    return nullptr;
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
  return w->robot.get(s);
}
}
