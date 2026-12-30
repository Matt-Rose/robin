// The decisions. Pure logic: give tick() what the hardware saw, and it says what to do.
// Called every 5 ms from the firmware's main loop, and from the simulator.
#pragma once
#include "ahead.hpp"
#include "config.hpp"
#include "lights.hpp"
#include "memory.hpp"
#include "protocol.hpp"
#include "relay.hpp"

namespace sc {

enum class State : uint8_t {
  Parked,   // motors unpowered. The normal idle state.
  Arming,   // testing the relay, then closing it and waiting for both motors to answer
  Run,      // following the Pi's speeds, within limits
  Stopped,  // something tripped. Needs clearing AND acknowledging.
};

enum Hazard : uint32_t {
  kDrop0 = 1u << 0,  // ... kDrop0 << 7
  kDropAll = 0xFFu,
  kBumpLeft = 1u << 8,
  kBumpRight = 1u << 9,
  kStopButton = 1u << 10,
  kCharger = 1u << 11,
  kLinkLost = 1u << 12,
  kFloorSilent = 1u << 13,
  kDepthSilent = 1u << 14,
  kMotorSilent = 1u << 15,
  kMotorFault = 1u << 16,
  kRunaway = 1u << 17,
  kLoopLate = 1u << 18,
  kRecoverySpent = 1u << 19,
  kWatchdog = 1u << 20,
  kRelayStuck = 1u << 21,   // the contact is closed when it should be open
  kRelayTiming = 1u << 22,  // it let go too soon or too late
  kRelayUnseen = 1u << 23,  // pulsed, and the motors' supply never came up: relay, pump or sense wire
  kRelayLocked = 1u << 24,  // badly timed three times running. Only switching the robot off and on clears it
  kPushing = 1u << 25,      // a motor works too hard for too long: his tail, a side or a wheel is against something
};
// These have a safe way out, so they can be acknowledged while still present.
constexpr uint32_t kDirectional = kDropAll | kBumpLeft | kBumpRight;
constexpr int kDirectionalBits = 10;  // the lowest ones
static_assert(kDirectional == (1u << kDirectionalBits) - 1);

// Which part is at fault. Only for the Pi to report: the hazards above are what stop him.
enum Part : int { kFloorPart = 0, kDepthPart = kFloor, kBatteryPart = kDepthPart + kDepth, kMotorPart, kParts = kMotorPart + 2 };
constexpr uint32_t silent(int part) { return 1u << part; }
constexpr uint32_t kMotorError = 1u << kParts;           // the left one's. The right one's is the next bit up
constexpr uint32_t kMotorRunaway = 1u << (kParts + 2);   // the same

enum Limit : uint8_t {  // why the wheels are slower than asked
  kLimSpeed = 1, kLimObstacle = 2, kLimEdge = 4, kLimRecover = 8, kLimOverruled = 16,
  kLimRemembered = 32,  // an obstacle that has left the view. If it's gone, only backing away will show that
};

struct FloorIn { uint8_t count; bool valid; uint16_t mm; };  // count changes on each new reading
struct DepthIn { uint8_t count; uint16_t mm[kZones]; };      // 0 = nothing there, or kUnsure

struct BatteryIn { uint8_t count; uint16_t mv; int16_t ma; };

struct Inputs {
  uint32_t now_ms;
  bool bump_left, bump_right, stop_button, charger;
  FloorIn floor[kFloor];
  DepthIn depth[kDepth];
  BatteryIn battery;
  int setting_up = -1;  // the Part that's being set up, if one is. The others can't be read meanwhile
  uint16_t relay_mv;  // the motors' supply, after the relay's contact
  const uint8_t* pi_rx; size_t pi_rx_n;
  const uint8_t* motor_rx; size_t motor_rx_n;
};

struct Outputs {
  bool relay_pin;  // toggles every tick while the motors may have power. Held high once, to test the relay
  uint8_t motor_tx[kMotorFrame];
  uint8_t pi_tx[kMaxPacket]; size_t pi_tx_n;  // 0 when nothing is due
};

class Controller {
 public:
  // bad_releases: from before a crash, so that a restart can't wipe them. 0 when the power comes on.
  // boot: different after every restart, so that the Pi knows that the counts have begun again.
  explicit Controller(const Config& cfg, bool watchdog_reset = false, uint8_t bad_releases = 0, uint8_t boot = 0);
  void tick(const Inputs& in, Outputs& out);

  State state() const { return state_; }
  uint32_t hazards() const { return hazards_; }
  uint32_t causes() const { return causes_; }
  uint32_t tolerated() const { return tolerated_; }
  uint8_t bad_releases() const { return bad_releases_; }
  LightState lights() const;
  int remembered() const { return memory_.count(); }

 private:
  struct Motor {
    uint32_t age = UINT32_MAX;
    MotorReply last{};
    bool have_position = false;
    int32_t odometer = 0;  // 32768 per turn, + is forwards
    float speed = 0;       // mm/s, + is forwards
    float amps = 0;        // + pushes him forwards
  };

  void read_link(const Inputs&, uint32_t dt);
  void read_sensors(const Inputs&, uint32_t dt);
  void read_battery(const Inputs&, uint32_t dt);
  void read_relay(const Inputs&, uint32_t dt);
  void read_motors(const Inputs&, uint32_t dt);
  void note_reading(int part, bool fresh, uint32_t every, uint32_t dt, int setting_up);
  bool motor_faulty(const Motor&, bool just_stopped = false) const;
  void find_faults(const bool* fast);
  void look_ahead(const Inputs&, const bool* fresh);
  void carry_memory();
  uint32_t find_hazards(const Inputs&, uint32_t dt);
  void update_tolerated(uint32_t dt);
  void step_state(uint32_t dt);
  void stop(uint32_t why);
  void set_speeds(uint32_t dt);

  // For the Pi: reports.cpp
  size_t write_status(uint32_t now, uint8_t* out);
  size_t write_depth_row(const Inputs&, uint8_t* out);
  size_t write_ahead(const Inputs&, uint8_t* out);

  const Config cfg_;
  State state_ = State::Parked;
  uint32_t last_now_ = 0;
  bool first_ = true;

  uint32_t hazards_ = 0;    // present now
  uint32_t causes_ = 0;     // what this stop was for
  uint32_t tolerated_ = 0;  // acknowledged, still present: slow, and retreat only unless...
  bool overruled_ = false;  // ...the Pi took the decision on itself. Covers only tolerated_.
  uint8_t stop_id_ = 0;
  uint32_t in_state_ = 0;
  uint32_t clear_for_[kDirectionalBits] = {};
  float recover_left_ = 0;

  CommandReader reader_;
  Command cmd_;
  bool any_cmd_ = false;
  bool fresh_ack_ = false;
  uint32_t link_age_ = UINT32_MAX;

  // Ages count up from the last NEW reading and saturate, so nothing dead ever wraps to fresh.
  uint8_t floor_count_[kFloor] = {}, depth_count_[kDepth] = {};
  bool floor_seen_[kFloor] = {}, depth_seen_[kDepth] = {};
  uint32_t floor_age_[kFloor], depth_age_[kDepth];
  uint32_t quiet_ = 0;        // ms since any of those last said anything
  uint32_t charged_for_ = 0;  // ms that the relay has been pulsed since the sensors' supply was last seen to be gone
  uint8_t floor_miss_[kFloor] = {};
  bool floor_bad_[kFloor] = {};
  uint16_t floor_mm_[kFloor] = {};
  float clearance_[kDepth];  // to the nearest obstacle ahead of the bumper, per sensor
  bool edge_ahead_ = false;
  Memory memory_;
  int32_t carried_[2] = {};  // the odometers, when the memory was last moved

  // Like the ages above, but for saying whose fault it is: they wait while another is set up.
  uint32_t gap_[kMotorPart];
  static constexpr uint32_t kMotorsStillOn = 50;  // ms after a stop. The relay holds for 240 at least
  uint32_t waited_[kMotorPart] = {};  // for its first reading
  uint32_t faults_ = 0;  // now
  uint32_t blamed_ = 0;  // at any time since this stop began. A silent motor can't be seen to be, once it has no power
  uint8_t misses_[kParts] = {};  // readings that never came. They wrap, and the Pi adds up the changes

  Battery battery_ = Battery::Unknown;
  uint8_t battery_count_ = 0;
  uint32_t battery_age_ = UINT32_MAX;
  float battery_mv_ = 0;  // smoothed
  int16_t battery_ma_ = 0;

  Motor motor_[2];  // 0 left (ID 1), 1 right (ID 2, mounted mirrored)
  uint8_t rx_[2 * kMotorFrame];
  size_t rx_n_ = 0;
  int asked_ = -1;  // motor the last request went to
  uint32_t runaway_for_ = 0;
  uint32_t pushing_for_[2] = {};  // goes down again while a motor has it easy, so that one odd reading doesn't start it afresh

  RelayWatch relay_;
  RelayWatch::Drive drive_ = RelayWatch::Drive::Off;
  enum class Arm : uint8_t { Test, Close } arm_ = Arm::Test;
  bool clicked_ = false;  // the test has seen it close
  uint8_t bad_releases_;  // in a row
  const uint8_t boot_;

  float left_ = 0, right_ = 0;  // mm/s now being asked of the wheels
  uint8_t limits_ = 0;
  bool pin_ = false;
  uint32_t status_in_ = 0;
  uint16_t status_seq_ = 0;

  // One depth sensor's picture, kept still while its rows go to the Pi one by one.
  bool unshown_[kDepth] = {};  // it has a picture that the Pi hasn't been shown
  DepthIn showing_{};
  int showing_from_ = 0;  // the sensor
  int next_row_ = 8;      // 8: none under way
  bool untold_[kDepth] = {};  // it has a picture that ahead.hpp hasn't described to the Pi
};

}  // namespace sc
