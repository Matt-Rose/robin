// The neck test (work order 12): one servo, back and forth between two angles, limp at any trouble.
// Pure logic. Call tick() every millisecond with whatever arrived, and send what it returns.
//
// From the Mac, one line each:
//   run <id> <low> <high> <times> <ms> <zero>   angles in hundredths of a degree from <zero>, which is
//                                               in servo steps. <times> there and back, <ms> one way.
//   keep                                        "I'm still here", at least every 500 ms
//   stop
//   number <id>                                 give the only servo on the wire this ID, and 115,200 baud
// To the Mac:
//   refused <why>
//   limits mode=5 pwm=360 current=600 firmware=<n>      as read back from the servo
//   now <angle> <mA> <mV> <C>                           twice a second
//   sweep <n> <from> <to> <peak mA> <peak error> <error at rest> <failed requests so far>
//   end <why> sweeps=<n> limp=<0|1> hardware=<n> sent=<n> silent=<n> garbled=<n> heard_self=<0|1> hottest=<C> lowest_mv=<mV>
//   limp                                                if it wasn't yet at "end"
//   numbered <ok|why> was=<id, or -1> baud=<what it was>  after "number"
#pragma once
#include "config.hpp"
#include "dynamixel.hpp"
#include "number.hpp"

namespace head {

struct Out {
  uint8_t servo[dxl::kMaxPacket];
  size_t servo_n;
  uint32_t baud;   // the speed to send it at, and to listen at from now on
  char host[256];  // no more than the USB port's own buffer holds
  size_t host_n;
};

class NeckTest {
 public:
  explicit NeckTest(const NeckCfg& cfg = {}) : cfg_(cfg) {}
  void tick(uint32_t now, const uint8_t* servo, size_t servo_n, const char* host, size_t host_n, Out& out);

 private:
  enum class Step : uint8_t {
    Boot, Idle, Number,
    Ping, TorqueOff, WatchdogOff, HardwareError,  // getting ready
    CheckLimit, SetLimit,                         // each limit: read, write if wrong, read again
    FindPosition, SetGoal, CheckGoal, TorqueOn, WatchdogOn, RecheckLimit,
    Goal, Look,                                   // moving
    Limp, CheckLimp, AskWhy,                      // stopping, whatever the reason
  };

  void hear(const char* host, size_t n, Out& out);
  void command(Out& out);
  void answered(const dxl::Answer& a, Out& out);
  void failed(Out& out);
  void looked(const dxl::Answer& a, Out& out);
  void ask(Out& out);
  void stop(const char* why);
  void finish(Out& out);
  void say(Out& out, const char* format, ...) __attribute__((format(printf, 3, 4)));
  void next_leg(int32_t to, uint32_t ms);
  uint32_t approach_ms() const;
  int32_t where() const;                // where it should be now
  int32_t hundredths(int32_t steps) const { return (steps - zero_) * 36000 / 4096; }
  bool running() const { return step_ != Step::Boot && step_ != Step::Idle && step_ != Step::Number && !stopping(); }
  bool stopping() const { return step_ == Step::Limp || step_ == Step::CheckLimp || step_ == Step::AskWhy; }

  const NeckCfg cfg_;
  Step step_ = Step::Boot;
  int boots_ = kBoots;
  static constexpr int kBoots = 10;  // half of them at each speed
  uint32_t baud_ = kFactoryBaud;
  bool other_speed_ = false;         // tried it already, in this run
  Number number_;
  uint32_t now_ = 0;

  // The one request in flight: the bus allows one conversation at a time.
  bool waiting_ = false;
  uint32_t asked_at_ = 0, next_goal_at_ = 0;
  dxl::Reader reader_;
  uint32_t fails_ = 0;   // in a row
  uint32_t unseen_ = 0;  // readings missed in a row, while moving
  uint32_t sent_ = 0, silent_ = 0, bad_before_ = 0, echoes_before_ = 0;

  // The run
  uint8_t id_ = 1;
  int32_t low_ = 0, high_ = 0, zero_ = 2048, times_ = 0;
  uint32_t leg_ms_ = 0;
  uint32_t heard_host_ = 0;
  size_t limit_ = 0;     // which one is being checked
  uint32_t writes_ = 0;  // limits written so far
  bool wrote_ = false;   // since the last clean pass
  int32_t firmware_ = 0;

  // The movement
  enum class Leg : uint8_t { Approach, Sweep, Home } leg_ = Leg::Approach;
  int32_t present_ = 0, from_ = 0, to_ = 0, goal_ = 0;
  uint32_t leg_start_ = 0, leg_length_ = 0;
  int32_t sweeps_ = 0, peak_ma_ = 0, peak_error_ = 0;
  bool limited_ = false, astray_ = false;
  uint32_t limited_since_ = 0, astray_since_ = 0, said_now_ = 0;
  int32_t hottest_ = 0, lowest_mv_ = 0;

  // The end
  const char* why_ = "";
  uint32_t stopped_at_ = 0;
  int32_t hardware_ = 0;
  bool ended_ = true;    // the Mac has been told
  bool is_limp_ = false;
  bool switched_on_ = false;  // in this run

  char line_[80];
  size_t line_n_ = 0;
  bool too_long_ = false;
};

}  // namespace head
