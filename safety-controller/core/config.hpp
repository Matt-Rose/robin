// Every number the safety controller uses, with where it came from.
// Frame: x forward from the drive axle, y to the ROBOT'S OWN left, z up from the floor. mm.
// Left and right are the robot's own everywhere, here and in the 3D model's part names.
#pragma once
#include <cstdint>

namespace sc {

constexpr int kFloor = 8;  // mux channels available for downward drop sensors
constexpr int kDepth = 2;  // forward VL53L5CX: 0 looks up, 1 looks down
constexpr int kZones = 64;
constexpr uint16_t kUnsure = 0xFFFF;  // from a depth zone: an echo that it doesn't trust. 0 = no echo at all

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
  // in each corner in turn. One alone fits two of the eight settings. The breakout's rotation on its mount decides these.
  bool transpose, flip_rows, flip_cols;
  // Which of the sensor's own zones is in this row and column, as the robot sees it. 0, 0 is top left.
  int zone(int row, int col) const {
    const int i = flip_rows ? 7 - row : row, j = flip_cols ? 7 - col : col;
    return transpose ? j * 8 + i : i * 8 + j;
  }
};

struct Config {
  // --- Geometry: 3D model, 22 Dec 2026 ---
  float wheel_radius = 50.35f;
  float track = 407.0f;         // between tyre centres
  float bumper_front = 88.0f;   // bumper's leading face, ahead of the axle
  float bumper_half_width = 236.5f;
  float bumper_low = 39, bumper_high = 59, bumper_thick = 20;  // the bar, as the depth sensors see it
  // His outline from above, behind the bumper: three boxes in line, each this far behind the axle and this far to
  // either side. Nothing of him is outside them at any height, wires and a swivelling caster included. 3D model, 29 Dec 2026.
  // For the simulator and the Mac. Nothing on the Pico uses them.
  float sides_back = 90;        // wheels and sensor arms: as wide as the bumper
  float body_back = 180, body_half_width = 140;  // roomy: he's 110 or less from 120 back
  float tail_back = 345, tail_half_width = 75;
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
  // For the Pi and the Mac, which read them from here. Nothing on the Pico uses them.
  float lidar_x = -92, lidar_y = 0, lidar_z = 186;  // the middle of where it measures from
  float gyro_x = -41, gyro_y = 0, gyro_z = 123;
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

  // --- Which part is at fault. Only reported: none of this stops him ---
  uint32_t floor_every = 29, depth_every = 67, battery_every = 200;  // half as long again is a missed reading. MEASURE.
  uint32_t starting = 10000;  // a sensor that hasn't spoken yet may still be setting up. After this, it's at fault

  // --- Stopping and clearing, ms. README, "What depends on the relay" ---
  uint32_t stop_dwell = 500;  // at least this long, and until the relay's contact is seen to open
  // Must outlast the hold (260 to 460 as designed) and the motors' own capacitors. After that, a contact seen closed or a
  // motor still answering means the relay is stuck.
  uint32_t relay_open = 1500;
  bool check_relay = true;    // false only for a bench rig that powers the motors separately
  uint32_t clear_hold = 200;  // hazard must be gone this long before full movement returns

  // --- The relay's contact, seen through the motors' supply (GP26). mV and ms ---
  // Provisional until the relay is measured. Where they come from: HARDWARE.md, "The motor relay", and order 09.
  uint16_t relay_on = 10000;       // less than this and it's surely open: the battery's cut-off is 11.2 V
  uint16_t relay_drop = 1000;      // this far below its level at the last pulse: open
  uint16_t relay_rise = 500;       // this far above its lowest since: closed again
  uint16_t relay_falling = 100;    // in 4 readings, 20 ms. Less than this is noise
  uint32_t relay_test = 1000;      // one long pulse must have let go by now. The slowest healthy one takes 750
  uint32_t relay_full = 500;       // closed for this long before the hold is at its longest
  uint32_t relay_soonest = 240, relay_latest = 500;  // a release, from the last pulse
  uint32_t relay_soonest_cut = 150;  // when the button or the charger cut the coil: no pump, and two contacts
  uint32_t relay_pump = 50;        // the pump has let go by now
  uint8_t relay_strikes = 3;       // badly timed releases in a row, before only a person can clear it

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
  float tell_within = 1000;   // ahead of the axle. Further off he doesn't tell the Pi that it's open: a zone is 100 mm high there. Only told
  float edge_depth = 50;      // floor this far below expected counts as missing
  float edge_range = 350;     // ahead of the bumper
  // Remembered obstacles, mm. Chosen in simulation: forward-depth.md
  float remember_within = 450;  // ahead of the bumper. Further off, a zone is too wide to say where a thing is
  float remember_same = 25;     // nearer together than this: the same point
  float remember_margin = 8;    // beside the bumper
  float remember_gone = 100;    // the view reaches this far past it...
  uint8_t remember_looks = 3;   // ...in this many of a sensor's pictures running: it's gone
  float forget_after = 1500;    // travelled without seeing it

  // --- Motors ---
  float runaway_margin = 100;   // mm/s above what was asked
  uint32_t runaway_time = 150;  // ms
  // Either motor working this hard for this long: he's pushing on something that he can't move. GUESSES: order 80 and a
  // real floor will say. Above what driving on carpet takes, 0.3 A, and below 0.5, where his wheels would slide on a slippery
  // floor: HARDWARE.md, "What the motors say about pushing". A strip in a doorway takes as much as a wall, but not for so long.
  float push_amps = 0.4f;
  uint32_t push_time = 400;     // ms
};

}  // namespace sc
