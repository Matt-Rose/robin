#include "sensors.hpp"

#include <cstring>

#include "board.hpp"
#include "hardware/gpio.h"
#include "hardware/i2c.h"
#include "pico/critical_section.h"
#include "pico/multicore.h"
#include "pico/time.h"
#include "vl53l4cd_class.h"
#include "vl53l5cx_class.h"

namespace {
critical_section_t lock;
sc::FloorIn shared_floor[sc::kFloor];
sc::DepthIn shared_depth[sc::kDepth];
sc::BatteryIn shared_battery;
const sc::Config cfg;

TwoWire floor_bus{i2c0}, depth_bus{i2c1};
struct FloorChip : VL53L4CD {
  FloorChip() : VL53L4CD(&floor_bus, -1) {}
  bool reg(uint16_t at, uint8_t* v) { return !VL53L4CD_RdByte(0x52, at, v); }
  bool word(uint16_t at, uint16_t* v) { return !VL53L4CD_RdWord(0x52, at, v); }
  bool result(uint8_t* r, uint32_t n) { return !VL53L4CD_I2CRead(0x52, VL53L4CD_RESULT_RANGE_STATUS, r, n); }
};
FloorChip floor_chip;  // one driver object serves every channel: it holds no state of its own
struct DepthChip : VL53L5CX {
  DepthChip() : VL53L5CX(&depth_bus, -1) {}
  void address(uint16_t a) { _dev.platform.address = a; }
};
VL53L5CX_ResultsData frame;

struct Started {
  bool up;                   // it's set up and measuring, as far as we know
  absolute_time_t retry_at;  // if it isn't
  absolute_time_t heard;     // its last reading
};
struct Drop : Started {
  absolute_time_t sure;  // its last good reading, or when it last still had its settings
  uint16_t timing;       // one of those, to ask whether it still has it
} drop[sc::kFloor];
struct Depth : Started { DepthChip chip; } depth[sc::kDepth];

volatile int busy_with = -1;  // the part being set up, so the others can't be read
volatile uint32_t rounds;  // proof that core 1 is still going round
volatile bool standing = true;  // the motors are off, or being stopped

struct Bus {
  i2c_inst_t* i2c;
  uint sda, scl, hz;
  absolute_time_t answered;  // when anything on it last did
};
Bus floors{i2c0, board::kFloorSda, board::kFloorScl, board::kFloorHz, {}};
Bus depths{i2c1, board::kDepthSda, board::kDepthScl, board::kDepthHz, {}};

bool heard(Bus& b, bool ok) {
  if (ok) b.answered = get_absolute_time();
  return ok;
}

bool longer_than_ms(absolute_time_t since, int64_t ms) {
  return absolute_time_diff_us(since, get_absolute_time()) > ms * 1000;
}

// A sensor that lost power mid-byte can hold SDA low for ever. Nine clocks let it finish.
void open_bus(Bus& b) {
  gpio_init(b.sda);
  gpio_init(b.scl);
  gpio_pull_up(b.sda);
  gpio_pull_up(b.scl);
  for (int i = 0; i < 9; i++) {
    gpio_set_dir(b.scl, GPIO_OUT);  // output latch is 0: drives low
    sleep_us(10);
    gpio_set_dir(b.scl, GPIO_IN);
    sleep_us(10);
  }
  if (&b == &floors) {  // only now: the clocks reach a stuck sensor through the channel that's still open
    gpio_put(board::kMuxReset, false);
    sleep_us(10);
    gpio_put(board::kMuxReset, true);
  }
  i2c_init(b.i2c, b.hz);
  gpio_set_function(b.sda, GPIO_FUNC_I2C);
  gpio_set_function(b.scl, GPIO_FUNC_I2C);
  b.answered = get_absolute_time();
}

// Nothing on it has answered for a second. So it's stuck, or has no power, and trying again does no harm.
void free_if_silent(Bus& b) {
  if (standing && longer_than_ms(b.answered, 1000)) open_bus(b);
}

bool select(int channel) {
  const uint8_t mask = static_cast<uint8_t>(1u << channel);
  return heard(floors, i2c_write_timeout_us(i2c0, board::kMux, &mask, 1, false, 2000) == 1);
}

// ---------------------------------------------------------------- drop sensors

bool floor_begin(int i) {
  if (!select(i)) return false;
  uint16_t id = 0;
  if (floor_chip.VL53L4CD_GetSensorId(&id) || id != 0xEBAA) return false;
  return !floor_chip.VL53L4CD_StopRanging() &&  // still running, if only the Pico was reset
         !floor_chip.VL53L4CD_SensorInit() &&
         !floor_chip.VL53L4CD_SetRangeTiming(20, 0) &&  // 20 ms, continuous
         !floor_chip.VL53L4CD_StartRanging() &&
         floor_chip.word(VL53L4CD_RANGE_CONFIG_A, &drop[i].timing);
}

// ST's GetResult makes six separate reads, ~4 ms at 100 kHz. This takes the same registers in
// one, 0x0089 to 0x0097, and keeps ST's test: raw status 9 is the only fully good one.
void floor_poll(int i) {
  if (!cfg.floor[i].fitted) return;
  Drop& s = drop[i];
  if (!s.up) {
    if (!time_reached(s.retry_at)) return;
    busy_with = sc::kFloorPart + i;
    s.up = floor_begin(i);
    busy_with = -1;
    s.heard = s.sure = get_absolute_time();
    s.retry_at = make_timeout_time_ms(1000);
    return;
  }
  // Silent for a second: it may have lost power and forgotten its settings, so start it again.
  if (longer_than_ms(s.heard, 1000)) s.up = false;

  uint8_t busy = 1, r[15];
  if (!select(i)) return;
  // ST's CheckForDataReady also re-reads the line's polarity every time. SensorInit fixes that as
  // active low, so one read will do: low bit 0 means a new result.
  if (!floor_chip.reg(VL53L4CD_GPIO_TIO_HV_STATUS, &busy) || (busy & 1)) return;
  if (!floor_chip.result(r, sizeof r)) return;
  if (floor_chip.VL53L4CD_ClearInterrupt()) return;
  s.heard = get_absolute_time();

  const bool valid = (r[0] & 0x1F) == 9 && r[3] != 0;  // r[3]: SPADs in use, high byte
  const uint16_t mm = static_cast<uint16_t>(r[13] << 8 | r[14]);
  // Nothing usable for a second: a dark floor, or it lost power so briefly that it never fell silent. One that has
  // forgotten its settings isn't measuring, and may say for ever that it has something new.
  if (valid) s.sure = s.heard;
  uint16_t timing;
  if (longer_than_ms(s.sure, 1000) && floor_chip.word(VL53L4CD_RANGE_CONFIG_A, &timing)) {
    if (timing != s.timing) s.up = false;
    s.sure = s.heard;  // ask again in a second
  }
  critical_section_enter_blocking(&lock);
  shared_floor[i].valid = valid;
  shared_floor[i].mm = mm;
  shared_floor[i].count++;
  critical_section_exit(&lock);
}

// ---------------------------------------------------------------- depth sensors

constexpr uint16_t kDepthAddress[sc::kDepth] = {0x54, 0x56};  // 8-bit form. Both power up at 0x52.

// Give each its own address, with the other one's I2C switched off. After a Pico reset the
// sensors may still have their new addresses, so look there first.
bool depth_begin(int i) {
  for (int k = 0; k < sc::kDepth; k++) {
    gpio_put(board::kDepthEnable[k], k == i);
  }
  sleep_ms(10);
  DepthChip& s = depth[i].chip;
  bool ok = false;
  uint8_t alive = 0, seen;
  if (i2c_read_timeout_us(i2c1, kDepthAddress[i] >> 1, &seen, 1, false, 2000) == 1) {
    s.address(kDepthAddress[i]);
    ok = true;
  } else {
    s.address(VL53L5CX_DEFAULT_I2C_ADDRESS);
    ok = !s.vl53l5cx_is_alive(&alive) && alive && !s.vl53l5cx_set_i2c_address(kDepthAddress[i]);
  }
  for (int k = 0; k < sc::kDepth; k++) gpio_put(board::kDepthEnable[k], true);
  return heard(depths, ok) && !s.vl53l5cx_is_alive(&alive) && alive &&
         !s.vl53l5cx_init() &&  // loads ~84 KB: about 2 s at 400 kHz
         !s.vl53l5cx_set_resolution(VL53L5CX_RESOLUTION_8X8) &&
         !s.vl53l5cx_set_ranging_frequency_hz(15) &&  // the most it does at 8x8
         !s.vl53l5cx_set_target_order(VL53L5CX_TARGET_ORDER_CLOSEST) &&
         !s.vl53l5cx_start_ranging();
}

// It takes seconds, and starves the drop sensors meanwhile. The robot is stopped by then anyway, for the sensor that failed.
void depth_start(int i) {
  busy_with = sc::kDepthPart + i;
  const absolute_time_t began = get_absolute_time();
  depth[i].up = depth_begin(i);
  busy_with = -1;
  // The rest were kept waiting for so long, which isn't their silence: don't restart them for it. Least of all the
  // other depth sensor, or the two would go on restarting each other. But no longer than that, or one that's dead and
  // tried again each second would hide that the rest are silent too.
  const uint64_t took = static_cast<uint64_t>(absolute_time_diff_us(began, get_absolute_time()));
  for (Depth& s : depth) s.heard = delayed_by_us(s.heard, took);
  for (Drop& s : drop) {
    s.heard = delayed_by_us(s.heard, took);
    s.sure = delayed_by_us(s.sure, took);
  }
  depth[i].heard = get_absolute_time();
  depth[i].retry_at = make_timeout_time_ms(1000);
}

void depth_poll(int i) {
  Depth& s = depth[i];
  if (!cfg.depth[i].fitted || !s.up) return;
  uint8_t ready = 0;
  if (!heard(depths, !s.chip.vl53l5cx_check_data_ready(&ready)) || !ready) return;
  if (s.chip.vl53l5cx_get_ranging_data(&frame)) return;
  s.heard = get_absolute_time();
  critical_section_enter_blocking(&lock);
  for (int z = 0; z < sc::kZones; z++) {
    const uint8_t st = frame.target_status[z];
    const bool good = (st == 5 || st == 9) && frame.distance_mm[z] > 0;  // ST: 5 and 9 are valid
    shared_depth[i].mm[z] = good ? static_cast<uint16_t>(frame.distance_mm[z]) : st == 255 ? 0 : sc::kUnsure;  // 255: no target
  }
  shared_depth[i].count++;
  critical_section_exit(&lock);
}

// ---------------------------------------------------------------- battery

// INA260. Only for the light and the Pi, so a failure is simply no reading.
bool battery_reg(uint8_t reg, uint16_t* v) {
  uint8_t b[2];
  if (i2c_write_timeout_us(i2c0, board::kBattery, &reg, 1, true, 1000) != 1) return false;
  if (i2c_read_timeout_us(i2c0, board::kBattery, b, 2, false, 1000) != 2) return false;
  *v = static_cast<uint16_t>(b[0] << 8 | b[1]);
  return heard(floors, true);
}

void battery_poll() {
  static absolute_time_t due;
  static bool up = false;
  if (!time_reached(due)) return;
  due = make_timeout_time_ms(200);
  if (!up) {
    uint16_t id = 0;
    const uint8_t setup[3] = {0x00, 0x67, 0x27};  // continuous, average 64 readings: ~140 ms, past motor ripple
    up = battery_reg(0xFE, &id) && id == 0x5449 &&
         i2c_write_timeout_us(i2c0, board::kBattery, setup, 3, false, 1000) == 3;
    return;
  }
  uint16_t volts, amps, still;
  if (!battery_reg(0x02, &volts) || !battery_reg(0x01, &amps) || !battery_reg(0x00, &still) || still != 0x6727) {
    up = false;  // or it lost power for a moment, and has forgotten to average
    return;
  }
  critical_section_enter_blocking(&lock);
  shared_battery.mv = static_cast<uint16_t>(volts * 5u / 4);  // 1.25 mV and 1.25 mA a step
  shared_battery.ma = static_cast<int16_t>(static_cast<int16_t>(amps) * 5 / 4);
  shared_battery.count++;
  critical_section_exit(&lock);
}

// ---------------------------------------------------------------- core 1

void run() {
  busy_with = -1;  // it may have been stopped part way through
  gpio_init(board::kMuxReset);
  gpio_put(board::kMuxReset, true);  // not in reset yet: see open_bus()
  gpio_set_dir(board::kMuxReset, GPIO_OUT);
  for (uint pin : board::kDepthEnable) {
    gpio_init(pin);
    gpio_set_dir(pin, GPIO_OUT);
  }
  sleep_ms(1);
  open_bus(floors);
  open_bus(depths);
  for (Drop& s : drop) { s.up = false; s.retry_at = get_absolute_time(); }
  for (Depth& s : depth) { s.up = false; s.retry_at = get_absolute_time(); }

  for (;;) {
    rounds = rounds + 1;
    free_if_silent(floors);
    free_if_silent(depths);
    for (int i = 0; i < sc::kDepth; i++) {
      if (!cfg.depth[i].fitted) continue;
      if (depth[i].up && longer_than_ms(depth[i].heard, 2000)) depth[i].up = false;
      if (!depth[i].up && time_reached(depth[i].retry_at)) depth_start(i);
    }
    for (int i = 0; i < sc::kFloor; i++) floor_poll(i);
    battery_poll();
    static int next = 0;  // one depth frame per round, so the drop sensors come round often
    depth_poll(next);
    next ^= 1;
  }
}
}  // namespace

void sensors::start() {
  critical_section_init(&lock);
  multicore_launch_core1(run);
}

int sensors::setting_up() { return busy_with; }

void sensors::tend(bool motors_off, uint32_t now_ms) {
  standing = motors_off;
  if (!motors_off) return;
  static uint32_t seen = 0, since = 0;
  if (rounds != seen || now_ms - since > 60'000) {  // moving, or not checked for a while
    seen = rounds;
    since = now_ms;
  } else if (now_ms - since > 20'000) {
    multicore_reset_core1();
    multicore_launch_core1(run);
    since = now_ms;
  }
}

void sensors::latest(sc::FloorIn* floors_in, sc::DepthIn* depths_in, sc::BatteryIn& battery) {
  // If core 1 ever died holding this lock, core 0 would wait here and the watchdog would bite.
  critical_section_enter_blocking(&lock);
  memcpy(floors_in, shared_floor, sizeof shared_floor);
  memcpy(depths_in, shared_depth, sizeof shared_depth);
  battery = shared_battery;
  critical_section_exit(&lock);
}
