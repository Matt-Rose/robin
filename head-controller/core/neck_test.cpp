#include "neck_test.hpp"

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace head {
namespace {
struct Limit { dxl::Reg reg; int32_t NeckCfg::*from_config; int32_t fixed; };

// In this order: changing the mode resets the PWM limit and the goals (Robotis' manual, "Operating
// Mode"). A second pass over the whole list then proves that nothing undid an earlier one.
constexpr Limit kLimits[] = {
    {dxl::reg::kMode, nullptr, dxl::kCurrentBasedPosition},
    {dxl::reg::kDriveMode, nullptr, 0},      // not reversed, and never "torque on" by a mere goal
    {dxl::reg::kHomingOffset, nullptr, 0},
    {dxl::reg::kPwmLimit, &NeckCfg::pwm, 0},
    {dxl::reg::kCurrentLimit, &NeckCfg::current_ma, 0},
    {dxl::reg::kShutdown, nullptr, 53},      // switches itself off on overload, heat, shock or voltage
    {dxl::reg::kGoalPwm, &NeckCfg::pwm, 0},
    {dxl::reg::kGoalCurrent, &NeckCfg::current_ma, 0},
    {dxl::reg::kProfileAcceleration, nullptr, 0},  // the easing is done here
    {dxl::reg::kProfileVelocity, nullptr, 0},
};
constexpr size_t kCount = sizeof kLimits / sizeof *kLimits;

int32_t wanted(const Limit& l, const NeckCfg& c) { return l.from_config ? c.*l.from_config : l.fixed; }
int32_t size_of(int32_t v) { return v < 0 ? -v : v; }
}  // namespace

void NeckTest::say(Out& out, const char* format, ...) {
  const size_t room = sizeof out.host - out.host_n;
  va_list args;
  va_start(args, format);
  const int n = vsnprintf(out.host + out.host_n, room, format, args);
  va_end(args);
  if (n > 0 && static_cast<size_t>(n) < room) out.host_n += static_cast<size_t>(n);
}

void NeckTest::tick(uint32_t now, const uint8_t* servo, size_t servo_n, const char* host, size_t host_n, Out& out) {
  now_ = now;
  out.servo_n = out.host_n = 0;
  hear(host, host_n, out);
  if (running() && now_ - heard_host_ > cfg_.host_timeout) stop("host_silent");

  dxl::Answer a;
  for (size_t i = 0; i < servo_n; i++) {
    if (!reader_.push(servo[i], a) || !waiting_ || a.id != id_) continue;
    waiting_ = false;
    answered(a, out);
  }
  if (waiting_ && now_ - asked_at_ > cfg_.answer_timeout) {
    waiting_ = false;
    failed(out);
  }
  if (stopping() && !ended_ && now_ - stopped_at_ > 500) finish(out);  // tell the Mac, and keep trying
  if (!waiting_) ask(out);
}

// ---------------------------------------------------------------- the Mac

void NeckTest::hear(const char* host, size_t n, Out& out) {
  for (size_t i = 0; i < n; i++) {
    if (host[i] == '\n') {
      line_[line_n_] = 0;
      if (!too_long_) command(out);
      line_n_ = 0;
      too_long_ = false;
    } else if (line_n_ + 1 < sizeof line_) {
      line_[line_n_++] = host[i];
    } else {
      too_long_ = true;
    }
  }
}

void NeckTest::command(Out& out) {
  if (!strcmp(line_, "keep")) { heard_host_ = now_; return; }
  if (!strcmp(line_, "stop")) { if (running()) stop("asked"); return; }
  int id, low, high, times, ms, zero;
  char extra;
  if (sscanf(line_, "run %d %d %d %d %d %d %c", &id, &low, &high, &times, &ms, &zero, &extra) != 6)
    return say(out, "refused not_understood\n");
  if (step_ != Step::Idle) return say(out, "refused busy\n");
  if (id < 0 || id > 252 || zero < 0 || zero > 4095) return say(out, "refused bad_id_or_zero\n");
  if (abs(low) > 18000 || abs(high) > 18000 || high - low < 100) return say(out, "refused bad_angles\n");
  const int32_t a = low * 4096 / 36000, b = high * 4096 / 36000;
  if (a < -cfg_.furthest || b > cfg_.furthest) return say(out, "refused too_far\n");
  if (times < 1 || times > cfg_.most_times) return say(out, "refused bad_times\n");
  if (ms < 500 || ms > 60000 || static_cast<uint32_t>(ms) * 4096u < static_cast<uint32_t>(b - a) * cfg_.fastest_ms_per_turn)
    return say(out, "refused too_fast\n");

  id_ = static_cast<uint8_t>(id);
  zero_ = zero;
  low_ = zero + a;
  high_ = zero + b;
  times_ = times;
  leg_ms_ = static_cast<uint32_t>(ms);
  heard_host_ = now_;
  sweeps_ = peak_ma_ = peak_error_ = hottest_ = lowest_mv_ = hardware_ = 0;
  limited_ = astray_ = wrote_ = is_limp_ = ended_ = switched_on_ = false;
  fails_ = unseen_ = sent_ = silent_ = writes_ = 0;
  limit_ = 0;
  bad_before_ = reader_.bad;
  echoes_before_ = reader_.echoes;
  step_ = Step::Ping;
}

// ---------------------------------------------------------------- the servo

void NeckTest::ask(Out& out) {
  using namespace dxl;
  if (step_ == Step::Idle) return;
  if (step_ == Step::Goal && static_cast<int32_t>(now_ - next_goal_at_) < 0) return;
  if (stopping() && ended_ && now_ - asked_at_ < 100) return;  // still not limp: keep trying, gently

  uint8_t* o = out.servo;
  const Limit& l = kLimits[limit_ < kCount ? limit_ : 0];
  switch (step_) {
    case Step::Boot:  // This board restarted, so a servo may still be holding. No servo answers this,
      if (now_ - asked_at_ < 20) return;  // so say it several times.
      asked_at_ = now_;
      out.servo_n = write(o, kEveryone, reg::kTorque, 0);
      if (--boots_ == 0) step_ = Step::Idle;
      return;
    case Step::Idle: return;
    case Step::Ping: out.servo_n = ping(o, id_); break;
    case Step::TorqueOff: out.servo_n = write(o, id_, reg::kTorque, 0); break;
    case Step::WatchdogOff: out.servo_n = write(o, id_, reg::kBusWatchdog, 0); break;
    case Step::HardwareError: out.servo_n = read(o, id_, reg::kHardwareError); break;
    case Step::CheckLimit:
    case Step::RecheckLimit: out.servo_n = read(o, id_, l.reg); break;
    case Step::SetLimit: out.servo_n = write(o, id_, l.reg, wanted(l, cfg_)); break;
    case Step::FindPosition: out.servo_n = read(o, id_, reg::kPresent); break;
    case Step::SetGoal: out.servo_n = write(o, id_, reg::kGoalPosition, present_); break;
    case Step::CheckGoal: out.servo_n = read(o, id_, reg::kGoalPosition); break;
    case Step::TorqueOn:
      switched_on_ = true;
      out.servo_n = write(o, id_, reg::kTorque, 1);
      break;
    case Step::WatchdogOn: out.servo_n = write(o, id_, reg::kBusWatchdog, cfg_.bus_watchdog); break;
    case Step::Goal:
      next_goal_at_ = now_ + cfg_.period;
      goal_ = where();
      out.servo_n = write(o, id_, reg::kGoalPosition, goal_);
      break;
    case Step::Look: out.servo_n = read(o, id_, reg::kPresent); break;
    case Step::Limp: out.servo_n = write(o, id_, reg::kTorque, 0); break;
    case Step::CheckLimp: out.servo_n = read(o, id_, reg::kTorque); break;
    case Step::AskWhy: out.servo_n = read(o, id_, reg::kHardwareError); break;
  }
  reader_.clear();  // a late answer to the last request isn't an answer to this one
  waiting_ = true;
  asked_at_ = now_;
  sent_++;
}

void NeckTest::failed(Out& out) {
  silent_++;
  fails_++;
  if (step_ == Step::AskWhy && fails_ >= cfg_.fails_in_a_row) return finish(out);
  if (stopping()) return;  // never give up on going limp
  if (fails_ >= cfg_.fails_in_a_row) return stop(step_ == Step::Ping ? "no_answer" : "lost_contact");
  if (step_ != Step::Look) return;
  // Goals that get through would hide this from fails_, and without readings nothing can be judged.
  if (++unseen_ >= cfg_.fails_in_a_row) return stop("lost_contact");
  step_ = Step::Goal;  // carry on moving smoothly
}

void NeckTest::answered(const dxl::Answer& a, Out& out) {
  fails_ = 0;
  if (stopping()) {
    if (step_ == Step::Limp) step_ = Step::CheckLimp;
    else if (step_ == Step::CheckLimp) step_ = a.error == 0 && a.n == 1 && a.data[0] == 0 ? Step::AskWhy : Step::Limp;
    else { hardware_ = a.n == 1 ? a.data[0] : -1; finish(out); }
    if (step_ == Step::AskWhy && !is_limp_) {
      is_limp_ = true;
      if (ended_) say(out, "limp\n");
    }
    return;
  }

  const Limit& l = kLimits[limit_ < kCount ? limit_ : 0];
  switch (step_) {
    case Step::Ping:
      if (a.value(0, 2) != dxl::kXl330M288) return stop("wrong_servo");
      firmware_ = a.value(2, 1);
      step_ = Step::TorqueOff;
      return;
    case Step::TorqueOff: step_ = Step::WatchdogOff; return;
    case Step::WatchdogOff: step_ = Step::HardwareError; return;
    case Step::HardwareError:  // only switching its power off and on, or a reboot, clears it
      if (a.error || a.n != 1 || a.data[0]) return stop("servo_error");
      step_ = Step::CheckLimit;
      return;

    case Step::CheckLimit:
      if (a.error || a.n != l.reg.size) return stop("servo_refused");
      if (a.value(0, l.reg.size) != wanted(l, cfg_)) {
        if (writes_ >= 2 * kCount) return stop("limits_not_kept");
        step_ = Step::SetLimit;
        return;
      }
      if (++limit_ < kCount) return;
      limit_ = 0;
      if (wrote_) { wrote_ = false; return; }  // once more from the top
      say(out, "limits mode=%d pwm=%ld current=%ld firmware=%ld\n", dxl::kCurrentBasedPosition,
          static_cast<long>(cfg_.pwm), static_cast<long>(cfg_.current_ma), static_cast<long>(firmware_));
      step_ = Step::FindPosition;
      return;
    case Step::SetLimit:  // whether it took is for the reading to say
      writes_++;
      wrote_ = true;
      step_ = Step::CheckLimit;
      return;

    case Step::FindPosition:
      if (a.error || a.n != dxl::reg::kPresent.size) return stop("servo_refused");
      present_ = a.value(6, 4);
      if (size_of(present_ - zero_) > cfg_.furthest) return stop("out_of_range");
      step_ = Step::SetGoal;
      return;
    case Step::SetGoal: step_ = Step::CheckGoal; return;
    case Step::CheckGoal:  // the first pull must be towards where it already is
      if (a.error || a.n != 4 || a.value(0, 4) != present_) return stop("servo_refused");
      step_ = Step::TorqueOn;
      return;
    case Step::TorqueOn:
      if (a.error || a.alert) return stop("servo_refused");
      step_ = Step::WatchdogOn;
      return;
    case Step::WatchdogOn:
      if (a.error) return stop("servo_refused");
      step_ = Step::RecheckLimit;
      return;
    case Step::RecheckLimit:  // switching on must not have reset them either
      if (a.error || a.n != l.reg.size || a.value(0, l.reg.size) != wanted(l, cfg_)) return stop("limits_not_kept");
      if (++limit_ < kCount) return;
      leg_ = Leg::Approach;
      to_ = present_;
      next_leg(low_, approach_ms());
      next_goal_at_ = now_;
      step_ = Step::Goal;
      return;

    case Step::Goal:
      if (a.alert) return stop("servo_error");
      if (a.error) return stop("servo_refused");
      step_ = Step::Look;
      return;
    case Step::Look: looked(a, out); return;
    default: return;
  }
}

// ---------------------------------------------------------------- moving

void NeckTest::next_leg(int32_t to, uint32_t ms) {
  from_ = to_;
  to_ = to;
  leg_length_ = ms;
  leg_start_ = now_;
}

// Half the speed of the run itself, however far there is to go: nobody knows yet what's in the way.
uint32_t NeckTest::approach_ms() const {
  const uint32_t far = static_cast<uint32_t>(size_of(low_ - present_)), range = static_cast<uint32_t>(high_ - low_);
  const uint64_t ms = 2ull * leg_ms_ * far / range;
  return ms < 500 ? 500 : static_cast<uint32_t>(ms);
}

int32_t NeckTest::where() const {
  const uint32_t t = now_ - leg_start_;
  if (t >= leg_length_) return to_;
  const float x = static_cast<float>(t) / static_cast<float>(leg_length_);
  const float eased = x * x * x * (10 - 15 * x + 6 * x * x);  // starts and stops gently
  return from_ + static_cast<int32_t>(static_cast<float>(to_ - from_) * eased);
}

void NeckTest::looked(const dxl::Answer& a, Out& out) {
  if (a.alert) return stop("servo_error");
  if (a.error || a.n != dxl::reg::kPresent.size) return stop("servo_refused");
  unseen_ = 0;
  const int32_t ma = size_of(a.value(0, 2)), mv = a.value(18, 2) * 100, hot = a.value(20, 1);
  present_ = a.value(6, 4);
  const int32_t error = size_of(present_ - goal_);
  if (ma > peak_ma_) peak_ma_ = ma;
  if (error > peak_error_) peak_error_ = error;
  if (hot > hottest_) hottest_ = hot;
  if (lowest_mv_ == 0 || mv < lowest_mv_) lowest_mv_ = mv;

  if (ma < cfg_.at_limit_ma) limited_ = false;
  else if (!limited_) { limited_ = true; limited_since_ = now_; }
  if (error <= cfg_.astray) astray_ = false;
  else if (!astray_) { astray_ = true; astray_since_ = now_; }
  if (limited_ && now_ - limited_since_ >= cfg_.at_limit_ms) return stop("held");
  if (astray_ && now_ - astray_since_ >= cfg_.astray_ms) return stop("astray");

  if (now_ - said_now_ >= 500) {
    said_now_ = now_;
    say(out, "now %ld %ld %ld %ld\n", static_cast<long>(hundredths(present_)), static_cast<long>(ma),
        static_cast<long>(mv), static_cast<long>(hot));
  }
  step_ = Step::Goal;
  if (now_ - leg_start_ < leg_length_ + cfg_.rest) return;
  // Not there yet: wait, and let "held" or "astray" run its second. Otherwise a jammed joint would be
  // rescued by the next movement each time, and the test would grind on to "finished".
  if (error > cfg_.astray) return;

  if (leg_ == Leg::Home) return stop("finished");
  if (leg_ == Leg::Sweep) {
    sweeps_++;
    say(out, "sweep %ld %ld %ld %ld %ld %ld %lu\n", static_cast<long>(sweeps_), static_cast<long>(hundredths(from_)),
        static_cast<long>(hundredths(to_)), static_cast<long>(peak_ma_), static_cast<long>(peak_error_ * 36000 / 4096),
        static_cast<long>(error * 36000 / 4096), static_cast<unsigned long>(silent_));
  }
  peak_ma_ = peak_error_ = 0;
  if (sweeps_ == 2 * times_) {
    leg_ = Leg::Home;  // to the middle, so that going limp there drops the head least
    next_leg((low_ + high_) / 2, 2 * leg_ms_);
  } else {
    leg_ = Leg::Sweep;
    next_leg(to_ == low_ ? high_ : low_, leg_ms_);
  }
}

// ---------------------------------------------------------------- stopping

void NeckTest::stop(const char* why) {
  why_ = why;
  step_ = Step::Limp;
  stopped_at_ = now_;
  fails_ = 0;
}

void NeckTest::finish(Out& out) {
  if (!ended_)
    say(out, "end %s sweeps=%ld limp=%d hardware=%ld sent=%lu silent=%lu garbled=%lu heard_self=%d hottest=%ld lowest_mv=%ld\n",
        why_, static_cast<long>(sweeps_), is_limp_, static_cast<long>(hardware_), static_cast<unsigned long>(sent_),
        static_cast<unsigned long>(silent_), static_cast<unsigned long>(reader_.bad - bad_before_),
        reader_.echoes != echoes_before_, static_cast<long>(hottest_), static_cast<long>(lowest_mv_));
  ended_ = true;
  if (is_limp_) {
    step_ = Step::Idle;  // and nothing but a new "run" leaves it
  } else if (!switched_on_) {
    // A wrong ID, perhaps. This run never made it hold, so don't wait for ever for it to let go: say
    // "go limp" to every servo, as after a restart, and be ready for another run.
    waiting_ = false;
    boots_ = 5;
    step_ = Step::Boot;
  }
}

}  // namespace head
