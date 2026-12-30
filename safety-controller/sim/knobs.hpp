// What a test can change about the simulated world: Robot(edge_on=1), or robot.set("edge_on", 1). Lengths are mm, times ms, and
// parts are numbered as Part in controller.hpp. What's true or false is 1 or 0.
#pragma once
#include <string>

#define KNOBS(X) \
  /* ---- the floor ---- */ \
  X(edge_on, 0) X(edge_nx, 1) X(edge_ny, 0) X(edge_d, 1e9)  /* an edge: the floor ends where x * nx + y * ny > d */ \
  X(edge_drop, 180)       /* how far down it is from there */ \
  X(rug_on, 0) X(rug_x0, 0) X(rug_x1, 0) X(rug_h, 0) \
  X(dark_from, 1e9)       /* floor beyond this x returns nothing to any sensor */ \
  X(strip_x, 1e9) X(strip_h, 0)  /* a strip across a doorway, that his wheels climb */ \
  /* ---- things in his way. More of them, of any shape: test/room.py ---- */ \
  X(wall_on, 0) X(wall_x, 1e9) X(wall_h, 400) \
  X(wall_unseen, 0)       /* no sensor sees it */ \
  X(post_on, 0) X(post_x, 1e9) X(post_y, 0)  /* upright and round. Only the bumper's bar can touch it */ \
  X(post_w, 60)           /* across */ \
  X(post_h, 700) X(post_from, 0)  /* its top, and its foot, which is off the floor for a bar or a shelf */ \
  X(post_fades, 0)        /* nearer than this, its echo can't be trusted */ \
  X(post_share, 0.25)     /* of a zone's width: a zone sees anything upright that fills this much of it. A guess */ \
  X(push_back, 5)         /* N, for each mm that he's in something of the room's. 0: he goes through it, and so he does while his motors have no power */ \
  /* ---- how he moves ---- */ \
  X(brake, 1500) X(coast, 196)  /* mm/s^2 */ \
  X(track_tau, 40)        /* how soon a wheel follows what it's told */ \
  X(slip_left, 0) X(slip_right, 0)  /* how much further a wheel turns than it carries him, as a fraction */ \
  X(grip_left, 1e9) X(grip_right, 1e9)  /* mm/s^2: the most that the floor can change his speed by at that wheel. Past it, the wheel slides */ \
  X(drag, 0.2)            /* A that a wheel needs just to turn: about this on carpet */ \
  /* ---- the motors ---- */ \
  X(motor_boot, 300)      /* from getting its power to answering */ \
  X(amps_noise, 0.05)     /* A, each way, on what a motor reports */ \
  X(motor_error, 0) X(motor_mode, 2) X(motor_deaf, 0)  /* what it reports, and whether it ignores its speed */ \
  X(only_motor, 0)        /* 1 left, 2 right: those three are that one's alone */ \
  X(cut_rs485_left, 0) X(cut_rs485_right, 0) \
  X(rs485_noise, 0)       /* how likely each byte is to be damaged */ \
  /* ---- the relay, and the motors' supply after it ---- */ \
  X(relay_hold, 250)      /* how long it stays closed once nothing drives it */ \
  X(hold_builds, 500)     /* after closing, until relay_hold is reached, evenly from nothing */ \
  X(relay_close, 0)       /* from the first pulse to the contact closing */ \
  X(relay_welded, 0) \
  X(pump_hold, 40)        /* how long the pump drives it after its pin's last change */ \
  X(pump_high, 200)       /* the same, if the pin has stuck high */ \
  X(pump_shorted, 0)      /* a pin that's stuck high holds it for ever */ \
  X(rail_falls, 100)      /* mV that the motors' supply loses each ms once the contact opens */ \
  X(sag, 300) X(regen, 300)  /* mV, while driving and while braking */ \
  X(sense, 0)             /* the wire that reads that supply: 1 reads 0 V, 2 reads full scale */ \
  /* ---- the drop sensors ---- */ \
  X(floor_period, 29) X(floor_lag, 20) \
  X(noise, 1.5)           /* mm */ \
  X(dead_floor, -1) X(blind_floor, -1)  /* this one says nothing, or sees nothing */ \
  X(dead_drops, 0)        /* all eight and the battery's, which share a bus */ \
  X(sleepy, 0)            /* one that has forgotten its settings says nothing, instead of seeing no floor */ \
  /* ---- the depth sensors ---- */ \
  X(depth_period, 67) X(depth_lag, 20) \
  X(depth_noise, 0)       /* mm, each way, on every zone */ \
  X(dead_depth, -1) X(dead_depths, 0)  /* one of them, or both */ \
  X(depth_restarts, 0)    /* 1: a dead one is restarted, as the firmware does it, 2 s in every 3, and nothing else can be read meanwhile. 2: that hangs, for 20 s at a time */ \
  X(hand_on, -1) X(hand_row, 0) X(hand_col, 0) X(hand_mm, 150)  /* a hand held up close, in one corner of this part's view. Row and column are 0 or 1, top and left first, as he sees it */ \
  X(mount_up, -1) X(mount_down, -1)  /* how each one's board is really turned: 1 transposed, 2 rows flipped, 4 columns flipped, added up. -1: as config.hpp says */ \
  /* ---- the rest of his electronics ---- */ \
  X(miss_part, -1)        /* one reading in ten from this part never comes */ \
  X(no_5v, 0)             /* the 5 V that the sensors, the lights and the relay's driver share is gone. When it's back the sensors have forgotten their settings, and the firmware sets them up again one by one */ \
  X(battery_mv, 13200) X(battery_ma, 700)  /* mA that flow out of the battery. Negative charges it */ \
  X(dead_battery, 0) \
  X(button, 0) X(charger, 0) X(bump_left, 0) X(bump_right, 0) \
  X(hang_sensors, 0) \
  X(hang_main, 0)         /* his program: 1 frozen, 2 with the relay's pin stuck high, 3 with it stuck low */ \
  X(stall_ms, 0)          /* the same as 1, and then it goes on */ \
  X(watchdog, 1)

struct Knobs {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  double* find(const std::string& n) {
#define X(name, value) if (n == #name) return &name;
    KNOBS(X)
#undef X
    return nullptr;
  }
};
