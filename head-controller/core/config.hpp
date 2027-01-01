// Every number the head's code uses, with where it came from. HARDWARE.md, "Head", has the
// reasons. Angles are in servo steps (4096 a turn) unless the name says otherwise.
#pragma once
#include <cstdint>

namespace head {

struct NeckCfg {
  // --- Limits the servo must confirm before anything moves ---
  // Without them the head can draw 7.6 A from a 5 A supply (calculated, HARDWARE.md).
  int32_t current_ma = 600;
  int32_t pwm = 360;  // of 885. A backstop: what still limits it if the mode is ever wrong.

  // --- When to give up and go limp ---
  int32_t at_limit_ma = 540;      // 90% of the limit, because readings wobble. CHECK on the servo.
  uint32_t at_limit_ms = 1000;    // held, grabbed or jammed
  int32_t astray = 114;           // 10 degrees from where it should be...
  uint32_t astray_ms = 1000;      // ...for this long
  uint32_t host_timeout = 500;    // the Mac has gone quiet
  uint32_t fails_in_a_row = 3;    // requests with no good answer
  // The servo's own: it stops by itself if this board goes quiet. It then HOLDS, it doesn't go limp.
  int32_t bus_watchdog = 10;      // x 20 ms

  // --- What a run may ask for ---
  int32_t furthest = 1479;        // 130 degrees either side of zero. The head's end stops are at 135.
  uint32_t fastest_ms_per_turn = 4500;  // 80 degrees a second, averaged over a movement
  int32_t most_times = 5000;

  // --- Timing, ms ---
  uint32_t period = 25;           // a new goal and a new reading. The two take ~14 ms at 57,600 baud.
  uint32_t answer_timeout = 15;   // the longest answer takes 6.1, after a delay of 0.5
  uint32_t rest = 300;            // at each end, so that a late arrival still counts
};

struct Rgb { uint8_t r, g, b; };

// How a ring is fitted, seen from in front of the robot. Not known until one is bought (HARDWARE.md).
struct RingCfg {
  int first = 0;           // how far clockwise from the top its first light is, in lights
  bool clockwise = true;   // GUESS
};

// The real neck, all three joints. README.md, "Limits it keeps" and "Starting, stopping and trouble".
// The servos' own limits are NeckCfg's. Angles are the head's, in degrees, unless the name says otherwise,
// and always in the order nod, roll, turn: up, left and left are positive.
struct HeadCfg {
  NeckCfg servo{};
  float range[3] = {35, 20, 120};     // either way (HARDWARE.md)
  float top_speed = 80;               // degrees a second
  float gain = 300;                   // GUESS. Speed gained each second
  float rest_nod = 14;                // where the head balances (calculated, HARDWARE.md). Roll rests level
  float rest_speed = 30;
  uint32_t rest_settle = 300;         // still for this long before letting go

  // Turning goes straight into plastic gears, so it lets go sooner than NeckCfg's 1 second. Both GUESS.
  int32_t twist_astray = 57;          // servo steps: 5 degrees
  uint32_t twist_readings = 3;        // running, 25 ms apart
  int32_t still = 11;                 // servo steps, 1 degree: let go of when it moves less than this...
  uint32_t still_ms = 500;            // ...for this long

  int32_t hot = 60, cool = 55;        // GUESS. The servo gives up by itself at 70 (maker)

  // --- The wire, 115,200 baud ---
  uint32_t period = 25;               // new goals, and a reading of each servo: about 14 ms of it
  uint32_t answer_timeout = 8;        // the longest exchange takes 3.6
  uint32_t errand = 5;                // room to leave for one more exchange before the next period
  uint32_t reboot_ms = 500;           // GUESS
  uint32_t retry = 100;               // a silent or stubborn servo gets a turn this often, so the others keep theirs
  uint32_t servo_boot = 3000;         // GUESS. One that first answers later than this was plugged in by someone

  // --- Nod and roll: each servo's arm pushes a rod. In mm, from the joint's centre (HARDWARE.md) ---
  float rod = 40.5f;
  float nod_arm = 14.5f, nod_x = 5.5f, nod_y = 40.5f, nod_lever = 20;
  float roll_arm = 12.5f, roll_x = 15.5f, roll_y = 40.05f, roll_lever = 22;

  // --- Eyebrows ---
  uint32_t brow_ms = 200;             // GUESS: how long one takes to get anywhere
  uint32_t brow_hold = 300;           // GUESS: how much longer its pulses go on, in case it was slow
  int32_t brow_range = 30;            // GUESS, degrees either way
  int32_t brow_us = 10;               // GUESS, microseconds of pulse for each degree from the middle, 1500
};

// The face and the link. README.md, "What the lights show", has the reasons.
struct FaceCfg {
  // All 24 lights together, a quarter of full: 360 mA (HARDWARE.md, "Head"). In steps of one colour.
  int32_t most_light = 24 * 3 * 255 / 4;

  RingCfg right_eye{}, left_eye{};

  // --- Colours: guesses, to be chosen by eye ---
  Rgb listening{0, 0, 60};
  Rgb gold{40, 28, 0};            // an open eye with nothing else to show. Eight of these are its least light.
  uint8_t still = 127;            // white: this much of each colour
  uint8_t still_both = 85;        // two white rings at 127 would go past most_light
  Rgb own{60, 25, 0};             // "the head can't hear the Pi"
  Rgb updating{120, 50, 0};

  // --- Timing, ms ---
  uint32_t draw_every = 20;
  uint32_t still_least = 1000;    // a ring stays white this long, however short the request
  uint32_t blink = 200;           // the longest an open eye may be dark...
  uint32_t blink_earn = 4;        // ...each ms of which takes this many ms of light to earn again
  uint32_t sweep = 2000;          // the updating light, there and back
  uint32_t updating_most = 30 * 60 * 1000;
  uint32_t pi_timeout = 500;
  uint32_t status_every = 50;
};

}  // namespace head
