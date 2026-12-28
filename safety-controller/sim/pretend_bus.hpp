// The parts of the Pico SDK and of ST's drivers that firmware/sensors.cpp uses, on a made-up clock, with the sensors
// themselves behind them: they can lose their power, forget their settings, and hold a bus down.
// Where nobody knows how a real one behaves it takes the unkind way, and `KNOBS` says so.
// Core 1 is a thread, but only one of the two ever runs.
#pragma once
#include <algorithm>
#include <condition_variable>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>

#include "../core/config.hpp"
#include "../firmware/board.hpp"

// power: the 5 V. lines_low: without it, the dead sensors pull their bus down, instead of only not answering.
// stuck_floor: this drop sensor holds the bus down whenever its channel is open, until it has had stuck_clocks. stuck_depth: so does a
// depth sensor. sleepy: what a drop sensor that has forgotten its settings says, asked if it has a reading: 0 always yes, 1 never.
// dark: this drop sensor sees no floor. dead: this part is unplugged, 0 to 7 a drop sensor, 8 or 9 a depth sensor. standing: what the main loop says of the motors.
#define KNOBS(X) X(power, 1) X(lines_low, 1) X(stuck_floor, -1) X(stuck_depth, 0) X(stuck_clocks, 9) X(sleepy, 0) \
  X(dark, -1) X(dead, -1) X(standing, 1)

using uint = unsigned;
struct i2c_inst_t { int n; };
struct FloorSensor {
  uint8_t reg[0x120]{};
  uint16_t at = 0;
  bool ranging = false, ready = false;
  uint64_t next = 0;
  int starts = 0;
};
struct DepthSensor {
  uint8_t address = 0x29;
  uint32_t loaded = 0;
  bool ranging = false;
  uint64_t next = 0;
  int starts = 0;
};
struct Killed {};

struct Pretend {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  uint64_t now = 0, until = 0;  // us
  std::mutex lock;
  std::condition_variable turned;
  int turn = 0;  // whose it is: core 0's or core 1's
  bool dying = false;
  std::thread core1;

  bool out[32]{}, latch[32]{}, on_bus[32]{};
  bool wedged[2]{};  // after a time-out the Pico's own side needs starting again too
  uint8_t channels = 0;
  FloorSensor floor[8];
  DepthSensor depth[2];
  uint16_t battery_set = 0x6127;
  uint8_t battery_at = 0;
  int clocks = 0, mux_resets = 0;

  // ---- the two cores ----
  void hand_to(int who) {
    std::unique_lock<std::mutex> l(lock);
    turn = who;
    turned.notify_all();
    turned.wait(l, [&] { return turn != who; });
  }
  void pass(uint64_t us) {  // on core 1
    while (us > 0) {
      const uint64_t k = std::min(us, until - now);
      now += k;
      us -= k;
      if (now < until) continue;
      hand_to(0);
      if (dying) throw Killed{};
    }
  }
  void launch(void (*run)()) {
    dying = false;
    core1 = std::thread([this, run] {
      {
        std::unique_lock<std::mutex> l(lock);
        turned.wait(l, [&] { return turn == 1; });
      }
      try { if (!dying) run(); } catch (const Killed&) {}
      std::unique_lock<std::mutex> l(lock);
      turn = 0;
      turned.notify_all();
    });
  }
  void kill() {
    if (!core1.joinable()) return;
    dying = true;
    hand_to(1);
    core1.join();
  }

  // ---- the wires ----
  bool powered() const { return power != 0; }
  void lose_power() {
    for (auto& f : floor) { const int n = f.starts; f = {}; f.starts = n; }
    for (auto& d : depth) { const int n = d.starts; d = {}; d.starts = n; }
    battery_set = 0x6127;
    channels = 0;
    stuck_floor = -1;
    stuck_depth = 0;
  }
  bool held(int bus) const {
    if (!powered()) return lines_low != 0;
    return bus == 0 ? stuck_floor >= 0 && (channels >> static_cast<int>(stuck_floor) & 1) : stuck_depth != 0;
  }
  void clock(int bus) {
    if (!powered() || !held(bus)) return;
    clocks++;
    if (--stuck_clocks > 0) return;
    (bus == 0 ? stuck_floor : stuck_depth) = bus == 0 ? -1 : 0;
  }
  void pin(uint p, bool is_out, bool level) {
    const bool was_low = out[p] && !latch[p], is_low = is_out && !level;
    out[p] = is_out;
    latch[p] = level;
    if (was_low && !is_low && !on_bus[p]) {
      if (p == board::kFloorScl) clock(0);
      if (p == board::kDepthScl) clock(1);
    }
    if (p == board::kMuxReset && is_low && !was_low) mux_resets++;
    if (p == board::kMuxReset && is_low) channels = 0;
  }
  bool enabled(int i) const { return dead != sc::kFloor + i && (!out[board::kDepthEnable[i]] || latch[board::kDepthEnable[i]]); }

  // The sensor that answers to this address now, or -1. -2: two do, and spoil each other's words.
  int floor_open() const {
    for (int i = 0; i < 8; i++) if (channels == 1 << i && dead != i) return i;
    return -1;
  }
  int depth_at(uint8_t address) const {
    const bool a = enabled(0) && depth[0].address == address, b = enabled(1) && depth[1].address == address;
    return a && b ? -2 : a ? 0 : b ? 1 : -1;
  }

  // Returns what the SDK does: how many bytes went, or a negative number.
  int talk(int bus, size_t bytes, uint32_t patience) {
    const uint sda = bus == 0 ? board::kFloorSda : board::kDepthSda, scl = bus == 0 ? board::kFloorScl : board::kDepthScl;
    if (held(bus) || wedged[bus] || !on_bus[sda] || !on_bus[scl]) {
      wedged[bus] = true;
      pass(patience);
      return -1;
    }
    pass((bytes + 1) * (bus == 0 ? 90 : 23));
    if (held(bus)) { wedged[bus] = true; return -1; }  // it lost its power meanwhile
    return powered() ? static_cast<int>(bytes) : -2;
  }
  int write(int bus, uint8_t address, const uint8_t* b, size_t n, uint32_t patience) {
    const int went = talk(bus, n, patience);
    if (went < 0) return went;
    if (bus == 1) {
      const int i = depth_at(address);
      if (i < 0) return -2;
      if (n > 2) depth[i].loaded += static_cast<uint32_t>(n - 2);
      return went;
    }
    if (address == board::kMux) { channels = b[0]; return went; }
    if (address == board::kBattery) {
      battery_at = b[0];
      if (n == 3) battery_set = static_cast<uint16_t>(b[1] << 8 | b[2]);
      return went;
    }
    const int i = floor_open();
    if (address != 0x29 || i < 0) return -2;
    FloorSensor& f = floor[i];
    f.at = static_cast<uint16_t>(b[0] << 8 | b[1]);
    for (size_t k = 2; k < n; k++) {
      const size_t at = f.at + k - 2;
      f.reg[at] = b[k];
      if (at == 0x87) {
        f.ranging = b[k] == 0x21;
        f.starts += f.ranging;
        f.next = now + 28'000;
      }
      if (at == 0x86) f.ready = false;
    }
    return went;
  }
  int read(int bus, uint8_t address, uint8_t* b, size_t n, uint32_t patience) {
    const int went = talk(bus, n, patience);
    if (went < 0) return went;
    if (bus == 1) {
      if (depth_at(address) < 0) return -2;
      memset(b, 0, n);
      return went;
    }
    if (address == board::kBattery) {
      const uint16_t v = battery_at == 0xFE ? 0x5449 : battery_at == 0 ? battery_set : battery_at == 2 ? 10560 : 560;
      b[0] = static_cast<uint8_t>(v >> 8);
      b[1] = static_cast<uint8_t>(v);
      return went;
    }
    const int i = floor_open();
    if (address != 0x29 || i < 0) return -2;
    FloorSensor& f = floor[i];
    if (f.ranging && now >= f.next) {
      f.ready = true;
      f.next = now + 28'000;
      const bool sees = dark != i;
      f.reg[0x89] = sees ? 9 : 4;
      f.reg[0x8C] = 1;
      f.reg[0x97] = static_cast<uint8_t>(100 + i);
    }
    f.reg[0x31] = f.ranging ? !f.ready : sleepy != 0;
    f.reg[0x10F] = 0xEB;
    f.reg[0x110] = 0xAA;
    memcpy(b, f.reg + f.at, n);
    return went;
  }
};
inline Pretend pretend;

// ---------------------------------------------------------------- the SDK
using absolute_time_t = uint64_t;
inline i2c_inst_t pretend_i2c[2] = {{0}, {1}};
#define i2c0 (&pretend_i2c[0])
#define i2c1 (&pretend_i2c[1])
enum { GPIO_IN = 0, GPIO_OUT = 1, GPIO_FUNC_I2C = 3 };
inline absolute_time_t get_absolute_time() { return pretend.now; }
inline absolute_time_t make_timeout_time_ms(uint32_t ms) { return pretend.now + ms * 1000ull; }
inline bool time_reached(absolute_time_t t) { return pretend.pass(5), pretend.now >= t; }  // or waiting would take no time
inline absolute_time_t delayed_by_us(absolute_time_t t, uint64_t us) { return t + us; }
inline int64_t absolute_time_diff_us(absolute_time_t a, absolute_time_t b) { return static_cast<int64_t>(b - a); }
inline void sleep_us(uint64_t us) { pretend.pass(us); }
inline void sleep_ms(uint32_t ms) { pretend.pass(ms * 1000ull); }
inline void gpio_init(uint p) { pretend.on_bus[p] = false; pretend.pin(p, false, false); }
inline void gpio_pull_up(uint) {}
inline void gpio_put(uint p, bool v) { pretend.pin(p, pretend.out[p], v); }
inline void gpio_set_dir(uint p, bool o) { pretend.pin(p, o, pretend.latch[p]); }
inline void gpio_set_function(uint p, int f) { pretend.on_bus[p] = f == GPIO_FUNC_I2C; }
inline void i2c_init(i2c_inst_t* b, uint) { pretend.wedged[b->n] = false; }
inline int i2c_write_timeout_us(i2c_inst_t* b, uint8_t a, const uint8_t* s, size_t n, bool, uint32_t us) { return pretend.write(b->n, a, s, n, us); }
inline int i2c_read_timeout_us(i2c_inst_t* b, uint8_t a, uint8_t* d, size_t n, bool, uint32_t us) { return pretend.read(b->n, a, d, n, us); }
struct critical_section_t {};
inline void critical_section_init(critical_section_t*) {}
inline void critical_section_enter_blocking(critical_section_t*) {}
inline void critical_section_exit(critical_section_t*) {}
inline void multicore_launch_core1(void (*run)()) { pretend.launch(run); }
inline void multicore_reset_core1() { pretend.kill(); }

// ---------------------------------------------------------------- ST's drivers, much shortened
struct TwoWire { i2c_inst_t* bus; };
enum : uint16_t { VL53L4CD_GPIO_TIO_HV_STATUS = 0x31, VL53L4CD_RANGE_CONFIG_A = 0x5E, VL53L4CD_RESULT_RANGE_STATUS = 0x89 };
class VL53L4CD {
 public:
  VL53L4CD(TwoWire* w, int) : bus_(w->bus) {}
  uint8_t VL53L4CD_I2CRead(uint8_t dev, uint16_t reg, uint8_t* v, uint32_t n) {
    const uint8_t r[2] = {static_cast<uint8_t>(reg >> 8), static_cast<uint8_t>(reg)};
    return i2c_write_timeout_us(bus_, dev >> 1, r, 2, true, 2300) != 2 ||
           i2c_read_timeout_us(bus_, dev >> 1, v, n, false, 2000 + n * 150) != static_cast<int>(n);
  }
  uint8_t VL53L4CD_RdByte(uint8_t dev, uint16_t reg, uint8_t* v) { return VL53L4CD_I2CRead(dev, reg, v, 1); }
  uint8_t VL53L4CD_RdWord(uint8_t dev, uint16_t reg, uint16_t* v) {
    uint8_t b[2];
    if (VL53L4CD_I2CRead(dev, reg, b, 2)) return 1;
    *v = static_cast<uint16_t>(b[0] << 8 | b[1]);
    return 0;
  }
  uint8_t VL53L4CD_GetSensorId(uint16_t* id) { return VL53L4CD_RdWord(0x52, 0x10F, id); }
  uint8_t VL53L4CD_StopRanging() { return put(0x87, 0); }
  uint8_t VL53L4CD_ClearInterrupt() { return put(0x86, 1); }
  uint8_t VL53L4CD_SensorInit() {
    uint8_t bad = 0;
    for (uint16_t at = 0x2D; at < 0x87; at++) bad |= put(at, 1);
    return bad;
  }
  uint8_t VL53L4CD_SetRangeTiming(uint32_t ms, uint32_t) { return put(0x5E, 2) | put(0x5F, static_cast<uint8_t>(ms)); }
  uint8_t VL53L4CD_StartRanging() {
    uint8_t bad = put(0x87, 0x21), busy = 1;
    for (int i = 0; i < 1000 && busy; i++) {
      bad |= VL53L4CD_RdByte(0x52, 0x31, &busy);
      sleep_ms(1);
    }
    return bad | (busy & 1) | VL53L4CD_ClearInterrupt();
  }

 private:
  uint8_t put(uint16_t reg, uint8_t v) {
    const uint8_t b[3] = {static_cast<uint8_t>(reg >> 8), static_cast<uint8_t>(reg), v};
    return i2c_write_timeout_us(bus_, 0x29, b, 3, false, 2450) != 3;
  }
  i2c_inst_t* bus_;
};

enum { VL53L5CX_DEFAULT_I2C_ADDRESS = 0x52, VL53L5CX_RESOLUTION_8X8 = 64, VL53L5CX_TARGET_ORDER_CLOSEST = 1 };
struct VL53L5CX_ResultsData { int16_t distance_mm[64]; uint8_t target_status[64]; };
class VL53L5CX {
 public:
  VL53L5CX(TwoWire* w, int) : bus_(w->bus) {}
  uint8_t vl53l5cx_is_alive(uint8_t* alive) { return *alive = ask(), !*alive; }
  uint8_t vl53l5cx_set_i2c_address(uint16_t a) {
    const int i = pretend.depth_at(dev());
    if (!ask() || i < 0) return 1;
    pretend.depth[i].address = static_cast<uint8_t>(a >> 1);
    _dev.platform.address = a;
    return 0;
  }
  uint8_t vl53l5cx_init() {
    const int i = pretend.depth_at(dev());
    if (i >= 0) pretend.depth[i].loaded = 0;
    static const uint8_t part[258] = {};
    bool ok = true;
    for (int sent = 0; sent < 84 * 1024; sent += 256) ok &= i2c_write_timeout_us(bus_, dev(), part, 258, false, 40'000) == 258;
    while (!ask()) sleep_ms(10);  // ST's own waits for the right answer for ever
    return !ok;
  }
  uint8_t vl53l5cx_set_resolution(uint8_t) { return !ask(); }
  uint8_t vl53l5cx_set_ranging_frequency_hz(uint8_t) { return !ask(); }
  uint8_t vl53l5cx_set_target_order(uint8_t) { return !ask(); }
  uint8_t vl53l5cx_start_ranging() {
    const int i = pretend.depth_at(dev());
    if (!ask() || i < 0 || pretend.depth[i].loaded < 84 * 1024) return 1;
    pretend.depth[i].ranging = true;
    pretend.depth[i].starts++;
    return 0;
  }
  uint8_t vl53l5cx_check_data_ready(uint8_t* ready) {
    *ready = 0;
    if (!ask()) return 1;
    const int i = pretend.depth_at(dev());
    if (i >= 0) *ready = pretend.depth[i].ranging && pretend.now >= pretend.depth[i].next;
    return 0;
  }
  uint8_t vl53l5cx_get_ranging_data(VL53L5CX_ResultsData* r) {
    uint8_t raw[290];
    const int i = pretend.depth_at(dev());
    if (i < 0 || i2c_read_timeout_us(bus_, dev(), raw, sizeof raw, false, 45'000) != sizeof raw) return 1;
    pretend.depth[i].next = pretend.now + 66'000;
    for (int z = 0; z < 64; z++) { r->distance_mm[z] = static_cast<int16_t>(500 + i); r->target_status[z] = 5; }
    return 0;
  }

 protected:
  struct { struct { uint16_t address = VL53L5CX_DEFAULT_I2C_ADDRESS; } platform; } _dev;

 private:
  uint8_t dev() const { return static_cast<uint8_t>(_dev.platform.address >> 1); }
  bool ask() {
    uint8_t x;
    return i2c_read_timeout_us(bus_, dev(), &x, 1, false, 2150) == 1;
  }
  i2c_inst_t* bus_;
};
