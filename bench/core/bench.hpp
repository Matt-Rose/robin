// The bench Pico's decisions: when the supply may reach the bench, and what the robot's inputs are faked as.
// The Mac asks, and this decides. Pure logic, so the simulator runs the same code. The wiring is in README.md.
#pragma once
#include <cstddef>
#include <cstdint>

#include "../../safety-controller/core/protocol.hpp"

namespace bench {

struct Profile {
  const char* name;
  uint16_t max_mv, max_ma;
  uint16_t trip_mv;   // what a person sets the supply's over-voltage level to, on its panel
  bool needs_press;   // it moves something or draws over 1 A, so somebody must be there
  bool motor_alone;   // this Pico talks to the motor itself, with no safety board there to do it
  bool drives_pulse;  // this Pico may make the relay's pulse, once it's holding the safety Pico in reset
};

// Hard caps, whatever a profile says. The supply could give 30 V.
constexpr uint16_t kCapMv = 20000, kCapMa = 5000;
constexpr Profile kProfiles[] = {
    {"safety_board", 14600, 1000, 15000, false, false, true},
    {"robot", 14600, 3200, 15000, true, false, false},  // the safety board with its motors. Its clamps conduct at about 17 V
    {"motor", 19500, 3200, 20000, true, true, false},  // a motor alone: never with the safety board connected
    {"head", 13500, 4000, 14000, true, false, false},
};
constexpr int kProfileCount = sizeof kProfiles / sizeof kProfiles[0];
constexpr bool within_caps() {
  for (const Profile& p : kProfiles)
    if (p.max_mv > kCapMv || p.max_ma > kCapMa || p.trip_mv > kCapMv || p.trip_mv <= p.max_mv ||
        (p.max_ma > 1000 && !p.needs_press))
      return false;
  return true;
}
static_assert(within_caps(), "a profile breaks a rule of the bench");

constexpr uint32_t kQuiet = 1000;      // ms without a message, and everything goes back to its default
constexpr uint32_t kDebounce = 30;     // ms that the button must be steady
constexpr uint32_t kOverFor = 20;      // ms over a profile's trip level. Shorter spikes come from the relay's own coil
constexpr uint32_t kBatch = 120'000;   // ms that one press is good for, at most

// ---- a motor alone
enum class Turn : uint8_t { kNothing, kAsk, kSpeed, kBrake };  // what to tell it. Nothing: silence, on purpose
constexpr uint8_t kMotorId = 1;           // as it's delivered
constexpr uint32_t kMotorEvery = 10;      // ms between messages to it, as on the robot
constexpr uint32_t kMotorQuiet = 300;     // ms without the Mac, and it's braked. The power goes later, at kQuiet
// Braking lifts its voltage, because the diode stops it going back into the supply. Above 14.6 V, or with no believable
// reading, this is the most that can be asked: from 200 rpm at 19 V it would pass the 20 V trip. Order 31, from hardware.
constexpr int kSlowRpm = 100;
constexpr uint32_t kFastFrom = 9000, kFastTo = 14600;  // mV

// ---- the relay's pulse, on GP9, for testing the gate of the relay's transistor. Nobody decides whether the relay may
// close while this makes it, so it does so only with the safety Pico held in reset, and only in `safety_board`: no motors.
enum class Pulse : uint8_t { kListen, kPulsing, kLow, kHigh };
constexpr uint32_t kPulseHalf = 5;  // ms: 100 Hz, as the safety Pico makes it
constexpr uint32_t kApart = 3;      // ms between one of them letting go of the line and the other taking it

// The robot's inputs. A 1 is healthy. 0, the default, is whatever would stop the robot.
enum Output : uint8_t {
  kStopReleased = 1, kLeftReleased = 2, kRightReleased = 4, kChargerPinClear = 8, kChargerWireClear = 16,
  kCoilContact = 32, kRunning = 64,  // 0 holds the safety Pico in reset
  kTimingCheck = 128,  // charges the known capacitor
};

constexpr uint8_t kVersion = 4;
enum Message : uint8_t { kCommand = 0x11, kState = 0x12, kSamples = 0x13, kEvents = 0x14, kProfile = 0x15 };
enum Flag : uint8_t { kLinkUp = 1, kPower = 2, kPermitted = 4, kButton = 8, kNeedsOff = 16, kOver = 32, kHeld = 64, kPulses = 128 };
enum Kind : uint8_t { kPulse, kToMotors, kFromMotors };  // GP15's level, and bytes on the motors' line

constexpr uint32_t kSampleUs = 100;  // three channels together, 10,000 times a second
constexpr int kChannels = 3;

struct Command {
  uint16_t seq = 0;
  uint8_t profile = 0xFF, batch = 0, outputs = 0;
  bool power = false, record = false;
  Turn turn = Turn::kNothing;
  int16_t rpm = 0;
  Pulse pulse = Pulse::kListen;
};

class Bench {
 public:
  // Call it every millisecond or so. volts_mv: the higher of channels 0 and 1. rx: what came from the Mac.
  void tick(uint32_t now_ms, bool button, uint32_t volts_mv, const uint8_t* rx, size_t n);

  // A motor alone. What to send it now, if anything: call it after every tick. Then whatever comes back.
  bool to_motor(uint32_t now_ms, uint8_t out[sc::kMotorFrame]);
  void from_motor(uint32_t now_ms, const uint8_t* b, size_t n);
  bool motor_alone() const { return cmd_.profile < kProfileCount && kProfiles[cmd_.profile].motor_alone; }

  bool power() const { return power_; }  // the relay in the supply's positive lead
  uint8_t outputs() const { return up() ? cmd_.outputs & ~(let_go_for_ < kApart ? kRunning : 0) : 0; }
  bool drives_pulse() const { return pulses_; }  // or it only listens
  bool pulse() const { return level_; }
  bool record() const { return up() && cmd_.record; }
  size_t state(uint32_t now_us, uint16_t dropped, uint8_t out[sc::kMaxPacket]) const;
  static size_t profile(int i, uint8_t out[sc::kMaxPacket]);

 private:
  bool up() const { return met_ && quiet_ <= kQuiet; }
  bool push(uint8_t byte);
  void decide_power(uint32_t dt, bool button, uint32_t volts_mv);
  void mind_motor(uint32_t volts_mv);
  void mind_pulse(uint32_t now_ms, uint32_t dt);

  Command cmd_;
  bool met_ = false, power_ = false;
  bool needs_off_ = true;    // the Mac must ask for no power before it's given any
  uint32_t quiet_ = 0, last_ = 0;
  bool first_ = true;

  uint32_t over_for_ = 0;
  bool over_ = false;        // why the power was last cut, until it's next given

  bool raw_ = false, pressed_ = false;
  uint32_t steady_ = 0;
  bool permitted_ = false;
  uint8_t batch_ = 0;        // that the permission, or the wait for it, belongs to
  uint32_t used_ = 0;

  bool pulses_ = false, level_ = false, was_in_reset_ = false;
  uint32_t reset_for_ = 0, let_go_for_ = kApart;  // ms since reset was asked for, and since this let go of the pulse

  bool driven_ = false;      // it has been asked to turn, in this batch
  bool held_ = false;        // something went wrong: brake it, until the Mac asks for that too
  uint8_t motor_batch_ = 0;
  uint32_t sent_ = 0, answered_ = 0;
  Turn last_sent_ = Turn::kNothing;
  uint8_t heard_[sc::kMotorFrame] = {};
  int16_t rpm_ = 0, ma_ = 0;  // ma_: the current that it says turns it, + in the direction of rpm_
  uint8_t mode_ = 0, errors_ = 0, at_ = 0;  // mode 0: it hasn't answered in this batch. errors: any, in this batch

  uint8_t buf_[sc::kMaxPacket];
  size_t n_ = 0;
  bool overflow_ = false;
};

// Packs readings and events for the Mac.
size_t samples(uint32_t first_us, const uint16_t (*at)[kChannels], int n, uint8_t out[sc::kMaxPacket]);
struct Event { uint32_t us; uint8_t kind, value; };
size_t events(const Event* e, int n, uint8_t out[sc::kMaxPacket]);
constexpr int kMostSamples = 14, kMostEvents = 15;

}  // namespace bench
