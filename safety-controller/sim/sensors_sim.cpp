// The Pico's real sensor program, on a pretend bus: pretend_bus.hpp. A C interface for pytest, one robot for each
// copy of the library that's loaded, because the program keeps its state in globals, as firmware does.
#include "pretend_bus.hpp"

#include "../firmware/sensors.cpp"

namespace {
sc::FloorIn floor_in[sc::kFloor];
sc::DepthIn depth_in[sc::kDepth];
sc::BatteryIn battery_in;
}  // namespace

extern "C" {
void bus_start() { sensors::start(); }
void bus_stop() { pretend.kill(); }
void bus_restart() {  // the Pico crashed. The sensors and the multiplexer never lost their power
  multicore_reset_core1();
  sensors::start();
}
void bus_step(int ms) {  // as the main loop: every 5 ms
  for (; ms > 0; ms -= 5) {
    pretend.until += 5000;
    pretend.hand_to(1);
    sensors::latest(floor_in, depth_in, battery_in);
    sensors::tend(pretend.standing != 0, static_cast<uint32_t>(pretend.now / 1000));
  }
}
int bus_set(const char* n, double v) {
#define X(name, value) if (!strcmp(n, #name)) { pretend.name = v; if (!pretend.powered()) pretend.lose_power(); return 1; }
  KNOBS(X)
#undef X
  return 0;
}
// Parts are numbered as in controller.hpp. valid: 1 if the last reading was a good one.
int bus_count(int part) {
  return part < sc::kDepthPart ? floor_in[part].count : part < sc::kBatteryPart ? depth_in[part - sc::kDepthPart].count : battery_in.count;
}
int bus_floor_mm(int i) { return floor_in[i].valid ? floor_in[i].mm : -1; }
int bus_starts(int part) { return part < sc::kDepthPart ? pretend.floor[part].starts : pretend.depth[part - sc::kDepthPart].starts; }
int bus_averages() { return pretend.battery_set == 0x6727; }
int bus_mv() { return battery_in.mv; }
int bus_clocks() { return pretend.clocks; }
int bus_mux_resets() { return pretend.mux_resets; }
int bus_setting_up() { return sensors::setting_up(); }
}
