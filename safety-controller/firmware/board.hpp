// Pin map for the Pico 2. PROPOSED: nothing is wired yet. GP numbers, not physical pins.
//
// Inputs only ever use pull-ups. The RP2350's pull-downs have a silicon fault (erratum E9)
// that can hold a pin half-high.
#pragma once
#include "pico/types.h"

namespace board {
// GP16 and GP17 are kept free for a charging dock (HARDWARE.md, "His two circuit boards").
// GP19 is kept free for a switch in his tail. Nothing is on it, and nothing may read it until something is.
// Motors: an RS485 chip on UART0. On his own board a THVD1400, on the bench Waveshare's board.
constexpr uint kMotorTx = 0, kMotorRx = 1, kMotorDrive = 2;  // drive is high to talk (RSE on Waveshare's)

// Drop sensors: I2C0 -> PCA9548 multiplexer (Adafruit 5626), one sensor per channel
constexpr uint kMuxReset = 3;  // low resets it. The breakout's own pull-up keeps it high.
constexpr uint kFloorSda = 4, kFloorScl = 5;
constexpr uint kFloorHz = 100'000;  // slow, for noise immunity near the motors. 400k saves ~15 ms a round.
constexpr uint8_t kMux = 0x70;
constexpr uint8_t kBattery = 0x40;  // INA260, on the same bus, ahead of the multiplexer

// Forward depth sensors: straight onto I2C1, short wires
constexpr uint kDepthSda = 6, kDepthScl = 7;
constexpr uint kDepthHz = 400'000;
constexpr uint kDepthEnable[2] = {8, 9};  // each breakout's LP pad: 0 looks up, 1 looks down

// Bumper switches: use the NORMALLY CLOSED contact to ground, so a broken wire reads as a bump
constexpr uint kBumpLeft = 10, kBumpRight = 11;  // the ROBOT'S left and right. High = pressed.
constexpr uint kStopButton = 12;                 // normally closed to ground. High = pressed, or a broken wire.
constexpr uint kCharger = 13;                    // XLR pin 3, linked to negative. Low = plugged in.

constexpr uint kRelayPulse = 15;  // to the capacitor-and-diode pump. 100 Hz square wave.
constexpr uint kRelaySense = 26;  // ADC0. The motors' supply after the relay's contact, through 100k over 22k
constexpr uint32_t kSenseTop = 100, kSenseBottom = 22;
constexpr uint kLed = 25;

// Status lights: 8 NeoPixels, through a 74AHCT125 level shifter. Kept well away from GP15: a stray
// bridge between the two would feed the relay's pump with light data.
constexpr uint kLights = 22;
}  // namespace board
