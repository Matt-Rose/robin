// Every number the safety controller uses, with where it came from.
// Frame: x forward from the drive axle, y to the ROBOT'S OWN left, z up from the floor. mm.
// Left and right are the robot's own everywhere, here and in the 3D model's part names.
#pragma once
#include <cstdint>

namespace sc {

constexpr int kFloor = 8;  // mux channels available for downward drop sensors
constexpr int kDepth = 2;  // forward VL53L5CX: 0 looks up, 1 looks down
constexpr int kZones = 64;

struct FloorCfg {
  bool fitted;
  bool front;            // which way is "away", for an ordinary retreat
  uint16_t baseline_mm;  // reading over flat floor. CALIBRATE on the real robot.
};

struct DepthCfg {
  bool fitted;
  float x, y, z;    // mm, robot frame
  float pitch_deg;  // + looks up
  // Zone 0 should come out top-left as the robot sees it. CHECK on the bench: hold a hand
  // in one corner. The breakout's rotation on its mount decides these.
  bool transpose, flip_rows, flip_cols;
};

struct Config {
  // --- Geometry: 3D model, 22 Dec 2026 ---
  float wheel_radius = 50.35f;
  float track = 407.0f;         // between tyre centres
  float bumper_front = 88.0f;   // bumper's leading face, ahead of the axle
  // Drop sensors: final model positions, 22 Dec 2026. (forward, left) is where the beam lands.
  FloorCfg floor[kFloor] = {
      {true, true, 40},     // 0 front left, outer   (+75, +212)
      {true, true, 40},     // 1 front left, inner   (+78, +150)
      {true, true, 40},     // 2 front right, inner  (+78, -150)
      {true, true, 40},     // 3 front right, outer  (+75, -212)
      {true, false, 119},   // 4 tail left           (-336, +60): sits at -312, tilted 11.4 deg back
      {true, false, 119},   // 5 tail right          (-336, -60)
      {true, false, 66},    // 6 behind the left wheel   (-75, +212), straight down
      {true, false, 66},    // 7 behind the right wheel  (-75, -212)
  };
  DepthCfg depth[kDepth] = {
      {true, -25.3f, -14.0f, 144.2f, +20.0f, false, false, false},
      {true, -26.5f, +14.0f, 139.5f, -20.0f, false, false, false},
  };

  // --- Speed limits, mm/s and mrad/s ---
  // Forward: held at 250 by the owner until braking is measured (decisions.md 3). On the guessed braking
  // rate that stops about 23 mm inside the sensors' 75 mm lead: test/unit/test_safety_budget.py.
  float v_forward = 250;  // of the faster wheel
  float v_creep = 150;    // edge or unreadable floor seen ahead
  float v_reverse = 100;  // rear sensors lead the caster by as little as 35 mm
  float v_recover = 80;   // either wheel, while an acknowledged drop or bump is still there
  float recover_mm = 300; // furthest either way per acknowledgement
  float omega = 1000;     // mrad/s: the tail sweeps at 0.34 m/s
  float accel = 500, decel = 1500;  // mm/s^2

  // --- How long without news counts as lost, ms ---
  uint32_t link_timeout = 200;   // Pi should send at 20 Hz or faster
  uint32_t floor_timeout = 100;  // 3 missed readings, one every ~29 ms
  uint32_t depth_timeout = 250;  // ~4 missed frames at 15 Hz
  uint32_t motor_timeout = 100;  // 10 missed replies
  uint32_t arm_timeout = 2000;   // relay closed -> both motors answering. UNKNOWN: measure.
  uint32_t loop_late = 25;       // main loop runs every 5 ms

  // --- Stopping and clearing, ms ---
  uint32_t stop_dwell = 500;  // relay needs ~250 to open after the pulse ends
  uint32_t relay_open = 1500; // motors silent by now, or the relay is stuck
  bool check_relay = true;    // false only for a bench rig that powers the motors separately
  uint32_t clear_hold = 200;  // hazard must be gone this long before full movement returns

  // --- Drop sensors, mm from baseline ---
  // An ordinary change in floor height moves readings by up to 19 mm. A drop moves them far more.
  uint16_t floor_far = 35;
  uint16_t floor_near = 30;   // something under the sensor: it can't see the floor
  uint8_t floor_misses = 2;   // consecutive readings with no usable return (dark floor, void)

  // --- Battery, mV. For the light and the Pi's information: it never stops the robot. ---
  // LiFePO4 holds its voltage until nearly flat, so amber comes late. Counting charge is better.
  uint16_t battery_low = 12500, battery_empty = 12000;  // at 12.5 V the motors are near their 12 V minimum
  uint16_t battery_hysteresis = 200;
  float battery_smoothing = 0.04f;   // per reading, 5 a second: about 5 s
  uint32_t battery_timeout = 3000;   // ms

  // --- Forward depth ---
  float corridor = 250;       // half-width that matters; the bumper's is 236.5
  float obstacle_low = 40, obstacle_high = 480;
  float standoff = 50;        // stop this far short of an obstacle
  float approach_decel = 500;
  float edge_depth = 50;      // floor this far below expected counts as missing
  float edge_range = 350;     // ahead of the bumper

  // --- Motors ---
  float runaway_margin = 100;   // mm/s above what was asked
  uint32_t runaway_time = 150;  // ms
};

}  // namespace sc
