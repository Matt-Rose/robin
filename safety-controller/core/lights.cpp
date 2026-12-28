#include "lights.hpp"

#include "controller.hpp"

namespace sc {
namespace {
// Dim on purpose. Out of 255.
constexpr Rgb kGreen{0, 32, 0}, kAmber{36, 14, 0}, kRed{44, 0, 0}, kOff{0, 0, 0};

constexpr uint32_t kSelfTrouble = kWatchdog | kLoopLate;
constexpr uint32_t kMotorTrouble = kMotorSilent | kMotorFault | kRunaway | kRelayStuck | kRelayTiming |
                                   kRelayUnseen | kRelayLocked;
constexpr uint32_t kSensorTrouble =
    ~(kSelfTrouble | kMotorTrouble | kLinkLost | kCharger | kRecoverySpent);
}  // namespace

void draw_lights(const LightState& s, uint32_t now, Rgb* out) {
  // Blinking red: no news. Never green, whichever half of the blink a crash might freeze.
  const Rgb no_news = now % 1000 < 500 ? kRed : kOff;
  const uint32_t trouble = s.hazards | s.causes;  // a stop stays red until it's acknowledged

  switch (s.battery) {
    case Battery::Ok:      out[kLightBattery] = kGreen; break;
    case Battery::Low:     out[kLightBattery] = kAmber; break;
    case Battery::Empty:   out[kLightBattery] = kRed; break;
    case Battery::Unknown: out[kLightBattery] = no_news; break;
  }

  // A 2-second swell. NeoPixels keep their last colour if the Pico dies, so STEADY MEANS FROZEN.
  const uint32_t phase = now % 2000;
  const uint32_t up = phase < 1000 ? phase : 2000 - phase;
  const uint8_t level = static_cast<uint8_t>(3 + up * 37 / 1000);
  out[kLightController] = trouble & kSelfTrouble ? Rgb{level, 0, 0} : Rgb{0, level, 0};

  const uint32_t sensors = trouble & kSensorTrouble;
  out[kLightSensors] = sensors & ~s.tolerated ? kRed
                       : (sensors | (trouble & (kCharger | kRecoverySpent))) ? kAmber : kGreen;

  const State state = static_cast<State>(s.state);
  out[kLightMotors] = trouble & kMotorTrouble ? kRed
                      : state == State::Run ? kGreen
                      : state == State::Arming ? kAmber : kOff;

  out[kLightPi] = !s.pi_heard ? kRed : s.causes & kLinkLost ? kAmber : kGreen;

  const auto report = [&](Report r) {
    if (!s.pi_heard) return no_news;  // stale can't stay green
    switch (r) {
      case Report::Ok: return kGreen;
      case Report::Trouble: return kAmber;
      case Report::Down: return kRed;
      default: return no_news;
    }
  };
  out[kLightWifi] = report(s.wifi);
  out[kLightMac] = report(s.mac);
  out[kLightClaude] = report(s.claude);
  // His health comes only from real calls, so no news of him, with the Mac fine, means that nobody is talking.
  if (s.pi_heard && s.mac == Report::Ok && s.claude == Report::Unknown) out[kLightClaude] = kOff;
}

}  // namespace sc
