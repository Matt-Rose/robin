// Stands in for firmware/sensors.cpp, which the emulator can't run: it has one core and no I2C
// devices. Flat floor, nothing ahead, healthy battery. NEVER put this on a robot.
#include <cmath>

#include "pico/time.h"
#include "sensors.hpp"

constexpr float kDegrees = 3.14159265f / 180;

void sensors::start() {}
void sensors::restart_if_stuck(uint32_t) {}
int sensors::setting_up() { return -1; }

void sensors::latest(sc::FloorIn* floor, sc::DepthIn* depth, sc::BatteryIn& battery) {
  static const sc::Config config;
  const uint32_t n = to_ms_since_boot(get_absolute_time()) / 20 + 1;
  battery = {static_cast<uint8_t>(n / 10 + 1), 13200, 700};
  for (int i = 0; i < sc::kFloor; i++)
    floor[i] = {static_cast<uint8_t>(n), true, config.floor[i].baseline_mm};
  for (int s = 0; s < sc::kDepth; s++) {
    depth[s].count = static_cast<uint8_t>(n / 3 + 1);
    const float pitch = config.depth[s].pitch_deg * kDegrees;
    for (int zone = 0; zone < sc::kZones; zone++) {
      const float up = tanf((3.5f - static_cast<float>(zone / 8)) * 5.625f * kDegrees);
      const float climb = sinf(pitch) + up * cosf(pitch);  // height gained per mm reported
      const float mm = climb < 0 ? -config.depth[s].z / climb : 3000;
      depth[s].mm[zone] = static_cast<uint16_t>(mm < 3000 ? mm : 3000);
    }
  }
}
