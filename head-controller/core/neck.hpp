// The three neck servos: easing, limits, letting go. README.md, "Starting, stopping and trouble", is the
// specification. Pure logic. Call tick() every millisecond, and send what it returns to the servos' wire.
#pragma once
#include "dynamixel.hpp"
#include "linkage.hpp"
#include "servo_limits.hpp"

namespace head {

constexpr int kNod = 0, kRoll = 1, kTurn = 2, kJoints = 3;  // servo IDs are one more

enum class Joint : uint8_t { Limp, Checking, Holding, Moving, LetGo, Fault };  // as in the status

// Why there's an event. For each of these, bit 0 is nod, 1 is roll and 2 is turn.
constexpr int kHeld = 0, kAstray = 3, kServoError = 6, kLimitLost = 9, kNoAnswer = 12;
constexpr uint16_t kHot = 1 << 15;

// What the Pi wants, in the head's degrees.
struct Wish {
  bool heard = false;   // lately
  bool hold = false, rest = false;
  uint8_t ack = 0;
  float angle[kJoints] = {}, speed[kJoints] = {};
};

struct BusOut { uint8_t bytes[dxl::kMaxPacket]; size_t n; };

class Neck {
 public:
  explicit Neck(uint32_t kept = 0, const HeadCfg& cfg = {});
  // `wait`: don't start moving yet, if the neck is still.
  void tick(uint32_t now, const Wish& wish, bool wait, const uint8_t* bus, size_t bus_n, BusOut& out);

  // For the status
  Joint state(int j) const;
  float angle(int j) const;                      // measured, the head's
  int32_t current(int j) const { return joint_[j].ma; }
  int32_t temperature(int j) const { return joint_[j].hot; }
  uint8_t disturbed(int j) const { return joint_[j].disturbed; }
  uint8_t event() const { return event_; }
  uint16_t causes() const { return causes_; }
  bool clipped() const { return clipped_; }
  bool resting() const { return resting_; }
  uint32_t bus_errors() const { return errors_ + reader_.bad; }
  bool moving() const { return moving_; }        // or about to
  uint32_t kept() const;                         // for the next Neck, if this board restarts

 private:
  enum class Phase : uint8_t {
    Boot,      // this board has just started: is the servo holding from before?
    Adopt,     // it is. If its limits are right, it keeps holding
    Limp,
    Prepare,   // limits, then torque
    Hold,
    Release,   // torque off, until the servo confirms it
  };
  enum class Step : uint8_t {
    ReadTorque,
    CheckLimit, WatchdogOff, ReadGoal, WatchdogOn,  // Adopt, and most of Prepare
    Reboot, Ping, TorqueOff, HardwareError, SetLimit, FindPosition, SetGoal, CheckGoal, TorqueOn, RecheckLimit,
    ConfirmOff,
  };
  struct Servo {
    Phase phase = Phase::Boot;
    Step step = Step::ReadTorque;
    size_t limit = 0;           // which one is being checked
    uint32_t writes = 0;
    bool wrote = false;         // since the last clean pass
    bool on = false;            // it may be pushing
    bool reboot = false;        // first, next time
    bool needs_ack = false;     // before it may hold again
    bool hold_again = false;    // once whoever turned it has let go
    bool fault = false;
    uint32_t not_before = 0;    // leave it alone until then
    uint32_t look_after = 0;    // the same, for readings
    uint32_t refused = 0;       // times it hasn't switched off when told

    uint32_t unseen = 3;        // readings missed in a row
    int32_t present = 2048, ma = 0, hot = 0;
    uint8_t disturbed = 1;
    int32_t goal = 2048, goals[4] = {2048, 2048, 2048, 2048};
    uint32_t bad_readings = 0;  // turning, in a row
    bool limited = false, astray = false;
    uint32_t limited_since = 0, astray_since = 0;
    int32_t still_at = 0;
    uint32_t still_since = 0;

    float x = 0, v = 0;         // where the head's joint is meant to be now, and how fast it's going
  };

  void answered(const dxl::Answer& a);
  void timed_out();
  void looked(int j, const dxl::Answer& a);
  void patrolled(int j, const dxl::Answer& a);
  void step(int j, const dxl::Answer& a);
  void trouble(int j, int cause);
  void announce(uint16_t cause);
  bool dead(int j) const { return joint_[j].unseen >= cfg_.servo.fails_in_a_row; }
  void let_go(int j);
  void prepare(int j);
  void take_hold(int j, int32_t goal);
  void decide();
  void plan();
  void ask(BusOut& out);
  size_t ask_step(int j, uint8_t* out);
  int32_t goal_for(int j) const;
  int32_t least_distance(const Servo& s) const;  // from where it's been told to be lately
  bool may_hold() const { return wish_.heard && wish_.hold && !wish_.rest && !resting_; }

  const HeadCfg cfg_;
  Servo joint_[kJoints];
  Wish wish_;
  uint32_t now_ = 0;
  bool wait_ = false;

  // The wire: one conversation at a time.
  enum class About : uint8_t { Motion, Step, Patrol } about_ = About::Motion;
  dxl::Reader reader_;
  bool waiting_ = false;
  int asked_ = 0;               // which joint
  uint32_t asked_at_ = 0, period_at_ = 0, planned_at_ = 0;
  uint32_t busy_until_ = 10;    // ms: a servo may still be answering what this board asked before it restarted
  uint32_t errors_ = 0;
  int unread_ = 0;              // joints not yet read in this period, one bit each
  int turn_ = 0;                // whose errand is next
  uint32_t patrol_ = 0;

  uint8_t event_ = 0, last_event_ = 0;
  uint16_t causes_ = 0;
  bool hot_ = false, resting_ = false, clipped_ = false, moving_ = false;
  uint32_t arrived_at_ = 0;
  bool arrived_ = false;
};

}  // namespace head
