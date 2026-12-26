// Everything on I2C. Runs alone on core 1, so a slow or stuck bus can't delay the main loop:
// core 0 just sees readings stop arriving, and stops the robot.
#pragma once
#include "../core/controller.hpp"

namespace sensors {
void start();  // launches core 1
// Copies the newest readings. Never waits on the bus.
void latest(sc::FloorIn floor[sc::kFloor], sc::DepthIn depth[sc::kDepth], sc::BatteryIn& battery);
// The sc::Part that core 1 is setting up, or -1. It can take seconds, and it can't read the others meanwhile.
int setting_up();
// ST's VL53L5CX start-up code loops for ever if its sensor is unplugged part way through. That
// stops the robot, rightly, but it would need a power cycle to recover. This restarts core 1.
void restart_if_stuck(uint32_t now_ms);
}
