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
  float x, y;            // where the beam lands, mm, robot frame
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
  float bumper_half_width = 236.5f;
  float bumper_low = 39, bumper_high = 59, bumper_thick = 20;  // the bar, as the depth sensors see it
  float caster_x = -277;        // its swivel
  float caster_trail = 30.5f;   // swivel to where the wheel touches the floor (maker). Not measured yet
  float mass_kg = 6.0f;         // from the 3D model, to be weighed. Whole robot, with battery and head
  // Drop sensors: model positions of 22 Dec 2026, with the tail's 7 mm further back (work order 01).
  float floor_beam_deg = 9;     // half the angle that one sees (maker). It reports the nearest thing in it
  FloorCfg floor[kFloor] = {
      {true, true, 40, 75.2f, 212},     // 0 front left, outer
      {true, true, 40, 78.4f, 150},     // 1 front left, inner
      {true, true, 40, 78.4f, -150},    // 2 front right, inner
      {true, true, 40, 75.2f, -212},    // 3 front right, outer
      {true, false, 119, -343, 60},     // 4 tail left: sits at -319, tilted 11.4 deg back
      {true, false, 119, -343, -60},    // 5 tail right
      {true, false, 66, -75, 212},      // 6 behind the left wheel, straight down
      {true, false, 66, -75, -212},     // 7 behind the right wheel
  };
  DepthCfg depth[kDepth] = {
      {true, -25.3f, -14.0f, 144.2f, +20.0f, false, false, false},
      {true, -26.5f, +14.0f, 139.5f, -20.0f, false, false, false},
  };

  // --- Speed limits, mm/s and mrad/s ---
  // Forward: held at 250 by the owner until braking is measured (decisions.md 3). On the guessed braking
  // rate that stops about 23 mm inside the sensors' 75 mm lead: test/unit/test_safety_budget.py.
  // The brake also has to finish before the relay opens, even after a crash: README, "What depends on the relay".
  float v_forward = 250;  // of the faster wheel
  float v_creep = 150;    // edge or unreadable floor seen ahead
  float v_reverse = 100;  // the tail sensors lead the caster by as little as 35 mm: README, "Reverse margin"
  float v_recover = 80;   // either wheel, while an acknowledged drop or bump is still there
  float recover_mm = 300; // furthest either way per acknowledgement
  float omega = 1000;     // mrad/s: the tail sweeps at 0.34 m/s
  float accel = 500, decel = 1500;  // mm/s^2

  // --- How long without news counts as lost, ms ---
  uint32_t link_timeout = 200;   // Pi should send at 20 Hz or faster
  uint32_t floor_timeout = 100;  // 3 missed readings, one every ~29 ms
  uint32_t depth_timeout = 250;  // ~4 missed frames at 15 Hz
  uint32_t motor_timeout = 100;  // 10 missed replies
  uint32_t arm_timeout = 2000;   // relay closing, then both motors answering. UNKNOWN: measure.
  uint32_t loop_late = 25;       // main loop runs every 5 ms

  // --- Stopping and clearing, ms. The first two depend on how long the relay holds: 260 to 460 as
  // designed, not measured. README, "What depends on the relay" ---
  uint32_t stop_dwell = 500;  // must outlast the hold, or a stop can be cleared with the motors still powered
  uint32_t relay_open = 1500; // must outlast the hold and the motors' own capacitors. Still answering: the relay is stuck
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
  float corridor = 250;       // half-width that matters. Wider than the bumper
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
