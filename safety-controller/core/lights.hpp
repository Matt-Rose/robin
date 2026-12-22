// The 8 status lights up his back. A pure function of what the controller already knows, called
// after the main loop's real work, so nothing here can change or delay a decision.
#pragma once
#include <cstdint>

namespace sc {

constexpr int kLights = 8;
enum LightAt { kLightBattery, kLightController, kLightSensors, kLightMotors,
               kLightPi, kLightWifi, kLightMac, kLightClaude };

enum class Battery : uint8_t { Unknown, Ok, Low, Empty };

// What the Pi says about things only it can see. Two bits each in its messages.
enum class Report : uint8_t { Unknown, Ok, Trouble, Down };

struct Rgb { uint8_t r, g, b; };

struct LightState {
  Battery battery;
  uint8_t state;       // sc::State
  uint32_t hazards, causes, tolerated;
  bool pi_heard;
  Report wifi, mac, claude;
};

void draw_lights(const LightState& s, uint32_t now_ms, Rgb out[kLights]);

}  // namespace sc
