// The few Arduino names ST's driver headers mention, so the drivers compile unmodified.
// Their I2C functions are the user's to supply: see st_port.cpp.
#pragma once
#include <cstdint>
#include <cstring>

#include "hardware/i2c.h"
#include "pico/time.h"

struct TwoWire { i2c_inst_t* bus; };
enum { INPUT, OUTPUT, LOW = 0, HIGH = 1 };
inline void pinMode(int, int) {}       // enable pins are handled in sensors.cpp
inline void digitalWrite(int, int) {}
inline void delay(uint32_t ms) { sleep_ms(ms); }
