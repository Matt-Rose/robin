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
// Every round of the main loop. Only while the motors are off, it lets core 1 free a bus that a sensor holds
// down, and restarts core 1 if it hangs: ST's VL53L5CX start-up code loops for ever if its sensor goes away part
// way through. Either has stopped the robot by then, rightly, but he'd have to be switched off to recover.
void tend(bool motors_off, uint32_t now_ms);
}
