#include "neck.hpp"

#include <cmath>

namespace head {
namespace {
constexpr float kSteps = 4096 / 360.0f;  // of a servo, in a degree
constexpr int32_t kCentre = 2048;
int32_t size_of(int32_t v) { return v < 0 ? -v : v; }
float clip(float x, float most) { return std::fmax(-most, std::fmin(most, x)); }
int32_t steps(float degrees) { return kCentre + static_cast<int32_t>(std::lround(degrees * kSteps)); }
float degrees(int32_t steps) { return static_cast<float>(steps - kCentre) / kSteps; }
uint8_t id_of(int j) { return static_cast<uint8_t>(j + 1); }
constexpr size_t kPatrols = kCount + 2;  // the limits, the torque and the temperature
}  // namespace

// `kept`: the last event's number, whether it's waiting, which joints wait with it, and its causes.
Neck::Neck(uint32_t kept, const HeadCfg& cfg) : cfg_(cfg) {
  last_event_ = static_cast<uint8_t>(kept);
  if (kept & 1 << 8) event_ = last_event_;
  causes_ = static_cast<uint16_t>(kept >> 16);
  hot_ = (causes_ & kHot) != 0;
  for (int j = 0; j < kJoints; j++) {
    joint_[j].needs_ack = (kept & 1u << (9 + j)) != 0;
    joint_[j].reboot = (causes_ & 1 << (kServoError + j)) != 0;
  }
}

uint32_t Neck::kept() const {
  uint32_t k = last_event_ | (event_ ? 1u << 8 : 0) | static_cast<uint32_t>(causes_) << 16;
  for (int j = 0; j < kJoints; j++) if (joint_[j].needs_ack) k |= 1u << (9 + j);
  return k;
}

void Neck::tick(uint32_t now, const Wish& wish, bool wait, const uint8_t* bus, size_t bus_n, BusOut& out) {
  now_ = now;
  wish_ = wish;
  wait_ = wait;
  out.n = 0;

  dxl::Answer a;
  for (size_t i = 0; i < bus_n; i++) {
    if (!reader_.push(bus[i], a) || !waiting_ || a.id != id_of(asked_)) continue;
    waiting_ = false;
    answered(a);
  }
  if (waiting_ && now_ - asked_at_ > cfg_.answer_timeout) {
    waiting_ = false;
    timed_out();
  }
  decide();
  if (!waiting_ && static_cast<int32_t>(now_ - busy_until_) >= 0) ask(out);
}

// ---------------------------------------------------------------- what to do

void Neck::decide() {
  if (event_ && wish_.heard && wish_.ack == event_) {
    bool cool = true;
    for (const Servo& s : joint_) cool = cool && s.hot < cfg_.cool;
    if (!hot_ || cool) {
      event_ = 0;
      causes_ = 0;
      hot_ = false;
      for (int j = 0; j < kJoints; j++)  // not for a silent servo: it would move as soon as it came back
        if (!dead(j)) joint_[j].needs_ack = joint_[j].fault = false;
    }
  }
  if (hot_ || (wish_.heard && wish_.rest)) resting_ = true;
  else if (wish_.heard && wish_.hold) resting_ = false;

  for (int j = 0; j < kJoints; j++) {
    Servo& s = joint_[j];
    if (s.phase != Phase::Limp) continue;
    const bool left_alone = now_ - s.still_since >= cfg_.still_ms;
    if (s.hold_again && !resting_ ? left_alone : may_hold() && !s.needs_ack) prepare(j);
  }

  // At rest, and settled: let go of everything together.
  if (resting_ && arrived_ && now_ - arrived_at_ >= cfg_.rest_settle)
    for (int j = 0; j < kJoints; j++)
      if (joint_[j].phase == Phase::Hold || joint_[j].phase == Phase::Prepare) let_go(j);
}

void Neck::trouble(int j, int cause) {
  announce(static_cast<uint16_t>(1 << (cause + j)));
  Servo& s = joint_[j];
  s.needs_ack = true;
  if (cause == kServoError) s.reboot = true;
  if (cause == kNoAnswer) s.fault = true;
  // Turning doesn't drop the head, and a hand on it is no reason to leave it swinging.
  const bool by_hand = cause == kHeld || cause == kAstray;
  let_go(j);
  s.hold_again = j == kTurn && by_hand;
}

// Never a number that the Pi is already acknowledging, perhaps from before a restart.
void Neck::announce(uint16_t cause) {
  causes_ |= cause;
  do last_event_++; while (last_event_ == 0 || last_event_ == wish_.ack);
  event_ = last_event_;
}

void Neck::let_go(int j) {
  Servo& s = joint_[j];
  s.phase = Phase::Release;
  s.step = Step::TorqueOff;
  s.hold_again = s.limited = s.astray = false;
  s.bad_readings = 0;
  s.not_before = now_;
  s.v = 0;
}

void Neck::prepare(int j) {
  Servo& s = joint_[j];
  s.phase = Phase::Prepare;
  s.step = s.reboot ? Step::Reboot : Step::Ping;
  s.limit = s.writes = 0;
  s.wrote = s.hold_again = false;
}

void Neck::take_hold(int j, int32_t goal) {
  Servo& s = joint_[j];
  s.phase = Phase::Hold;
  s.goal = goal;
  for (int32_t& g : s.goals) g = goal;
  // Start the plan from what this servo has been told, so that taking hold doesn't move it.
  if (j == kRoll) s.x = roll_head(cfg_, degrees(goal));
  else if (j == kNod) s.x = nod_head(cfg_, degrees(goal), joint_[kRoll].x);
  else s.x = degrees(goal);
  s.v = 0;
}

// ---------------------------------------------------------------- moving

int32_t Neck::goal_for(int j) const {
  if (j == kRoll) return steps(roll_servo(cfg_, joint_[kRoll].x));
  if (j == kNod) return steps(nod_servo(cfg_, joint_[kNod].x, joint_[kRoll].x));
  return steps(joint_[kTurn].x);
}

// Once a period: move each joint's plan on, within its limits. It may change its mind at any moment.
void Neck::plan() {
  const float dt = std::fmin(static_cast<float>(now_ - planned_at_), 50.0f) / 1000;
  planned_at_ = now_;
  const bool by_hand = (causes_ & (7 << kHeld | 7 << kAstray)) != 0;  // someone may still have hold of the head
  const bool stay = hot_ ? false : resting_ ? by_hand : !wish_.heard || event_ || !wish_.hold;
  const bool blocked = wait_ && joint_[kNod].v == 0 && joint_[kRoll].v == 0 && joint_[kTurn].v == 0;
  bool all_there = resting_;  // being where the Pi last wanted is not being at rest
  moving_ = clipped_ = false;

  for (int j = 0; j < kJoints; j++) {
    Servo& s = joint_[j];
    const float wanted = clip(wish_.angle[j], cfg_.range[j]);
    clipped_ = clipped_ || wanted != wish_.angle[j] || wish_.speed[j] > cfg_.top_speed;
    if (s.phase != Phase::Hold) {
      s.x = angle(j);
      s.v = 0;
      all_there = all_there && (s.phase == Phase::Limp || s.phase == Phase::Release || dead(j));
      continue;
    }
    float target = wanted, most = std::fmin(wish_.speed[j], cfg_.top_speed);
    if (resting_) {
      target = j == kNod ? cfg_.rest_nod : j == kRoll ? 0 : s.x;
      most = cfg_.rest_speed;
    }
    const float left = target - s.x, change = cfg_.gain * dt;
    float speed = 0;
    if (!stay && !(resting_ && j == kTurn) && std::fabs(left) > 0.001f) {
      moving_ = moving_ || most > 0;
      if (!blocked) {
        // Never faster than it can still stop from, with a little in hand, nor so fast as to step past it.
        speed = std::fmin(most, std::sqrt(1.6f * cfg_.gain * std::fabs(left)));
        speed = std::copysign(std::fmin(speed, std::fabs(left) / std::fmax(dt, 0.001f)), left);
      }
    }
    s.v += clip(speed - s.v, change);
    s.x += s.v * dt;
    moving_ = moving_ || s.v != 0;
    all_there = all_there && s.v == 0 && (j == kTurn || std::fabs(target - s.x) < 0.01f);
  }
  if (!all_there) arrived_at_ = now_;
  arrived_ = all_there;

  for (int j = 0; j < kJoints; j++) {
    Servo& s = joint_[j];
    if (s.phase != Phase::Hold) continue;
    for (int i = 3; i > 0; i--) s.goals[i] = s.goals[i - 1];
    s.goals[0] = s.goal;
    s.goal = goal_for(j);
  }
}

// ---------------------------------------------------------------- what the servos say

Joint Neck::state(int j) const {
  const Servo& s = joint_[j];
  if (s.fault || dead(j)) return Joint::Fault;
  switch (s.phase) {
    case Phase::Adopt:
    case Phase::Prepare: return Joint::Checking;
    case Phase::Hold: return s.v != 0 ? Joint::Moving : Joint::Holding;
    default: return s.needs_ack ? Joint::LetGo : Joint::Limp;
  }
}

float Neck::angle(int j) const {
  const float s = degrees(joint_[j].present);
  if (j == kTurn) return s;
  const float roll = roll_head(cfg_, degrees(joint_[kRoll].present));
  return j == kRoll ? roll : nod_head(cfg_, s, roll);
}

int32_t Neck::least_distance(const Servo& s) const {
  int32_t low = s.goal, high = s.goal;
  for (int32_t g : s.goals) { if (g < low) low = g; if (g > high) high = g; }
  return s.present < low ? low - s.present : s.present > high ? s.present - high : 0;
}

void Neck::looked(int j, const dxl::Answer& a) {
  Servo& s = joint_[j];
  if (a.error || a.n != dxl::reg::kMotion.size) return timed_out();
  if (dead(j) && s.needs_ack && !event_) announce(static_cast<uint16_t>(1 << (kNoAnswer + j)));
  s.unseen = 0;
  s.ma = a.value(0, 2);
  s.present = a.value(6, 4);
  if (size_of(s.present - s.still_at) > cfg_.still) { s.still_at = s.present; s.still_since = now_; }
  if (!s.on || s.phase == Phase::Release) return;
  if (a.alert) return trouble(j, kServoError);

  const bool limited = size_of(s.ma) >= cfg_.servo.at_limit_ma;
  const bool holding = s.phase == Phase::Hold;
  const int32_t off = holding ? least_distance(s) : 0;
  if (limited && !s.limited) { s.limited_since = now_; s.disturbed++; }
  s.limited = limited;
  if (j == kTurn) {
    const bool astray = off > cfg_.twist_astray;
    s.bad_readings = limited || astray ? s.bad_readings + 1 : 0;
    if (s.bad_readings >= cfg_.twist_readings) { if (astray) s.disturbed++; trouble(j, limited ? kHeld : kAstray); }
    return;
  }
  const bool astray = off > cfg_.servo.astray;
  if (astray && !s.astray) { s.astray_since = now_; s.disturbed++; }
  s.astray = astray;
  if (limited && now_ - s.limited_since >= cfg_.servo.at_limit_ms) return trouble(j, kHeld);
  if (astray && now_ - s.astray_since >= cfg_.servo.astray_ms) return trouble(j, kAstray);
}

void Neck::timed_out() {
  errors_++;
  Servo& s = joint_[asked_];
  if (about_ != About::Motion) { s.not_before = now_ + (dead(asked_) ? cfg_.retry : cfg_.period); return; }
  if (!dead(asked_) && ++s.unseen < cfg_.servo.fails_in_a_row) return;
  s.look_after = now_ + cfg_.retry;
  // Without readings nothing can be judged, so don't go on pushing. Keep saying so: it may still hear.
  if (s.phase == Phase::Hold || s.phase == Phase::Prepare || s.phase == Phase::Adopt ||
      (s.phase == Phase::Boot && now_ > cfg_.servo_boot)) trouble(asked_, kNoAnswer);
}

void Neck::answered(const dxl::Answer& a) {
  if (about_ == About::Motion) looked(asked_, a);
  else if (about_ == About::Patrol) patrolled(asked_, a);
  else step(asked_, a);
}

void Neck::patrolled(int j, const dxl::Answer& a) {
  Servo& s = joint_[j];
  const size_t what = patrol_ / kJoints % kPatrols;
  patrol_++;
  if (what == kCount + 1) {
    if (a.error || a.n != 1) return;
    s.hot = a.data[0];
    if (s.hot >= cfg_.hot && !hot_) {
      hot_ = true;
      announce(kHot);
    }
    return;
  }
  if (s.phase != Phase::Hold || a.error) return;
  if (what == kCount) {
    if (a.n == 1 && a.data[0] == 0) trouble(j, kServoError);  // it switched itself off
    return;
  }
  const Limit& l = kLimits[what];
  if (a.n == l.reg.size && a.value(0, l.reg.size) != wanted(l, cfg_.servo)) trouble(j, kLimitLost);
}

void Neck::step(int j, const dxl::Answer& a) {
  Servo& s = joint_[j];
  const Limit& l = kLimits[s.limit < kCount ? s.limit : 0];
  const bool right = !a.error && a.n == l.reg.size && a.value(0, l.reg.size) == wanted(l, cfg_.servo);

  if (s.phase == Phase::Release) {
    if (s.step == Step::TorqueOff) { s.step = Step::ConfirmOff; return; }
    if (a.error || a.n != 1 || a.data[0]) {
      s.step = Step::TorqueOff;
      if (++s.refused >= cfg_.servo.fails_in_a_row && !s.fault) { trouble(j, kServoError); s.fault = true; }
      s.not_before = now_ + cfg_.retry;
      return;
    }
    s.phase = Phase::Limp;
    s.refused = 0;
    s.on = false;
    s.still_at = s.present;
    s.still_since = now_;
    return;
  }
  if (s.phase == Phase::Boot) {
    if (a.error || a.n != 1) return;
    s.on = a.data[0] != 0;
    s.phase = s.on ? Phase::Adopt : Phase::Limp;
    s.step = Step::CheckLimit;
    s.limit = 0;
    // Nod and roll were being let go of when this board restarted. Turning may have been taken hold of again.
    if (s.on && s.needs_ack && j != kTurn) let_go(j);
    return;
  }
  if (s.phase == Phase::Adopt) {
    if (a.alert) return trouble(j, kServoError);
    switch (s.step) {
      case Step::CheckLimit:
        if (!right) return let_go(j);  // nothing is known about how hard it's pushing
        if (++s.limit == kCount) s.step = Step::WatchdogOff;
        return;
      case Step::WatchdogOff: s.step = Step::ReadGoal; return;
      case Step::ReadGoal:
        if (a.error || a.n != 4) return;
        s.goal = a.value(0, 4);
        s.step = Step::WatchdogOn;
        return;
      default:
        if (!a.error) take_hold(j, s.goal);
        return;
    }
  }

  // Prepare
  if (a.alert && s.step != Step::Ping && s.step != Step::TorqueOff && s.step != Step::HardwareError)
    return trouble(j, kServoError);
  switch (s.step) {
    case Step::Reboot:
      s.reboot = false;
      s.not_before = now_ + cfg_.reboot_ms;
      s.step = Step::Ping;
      return;
    case Step::Ping:
      if (a.value(0, 2) != dxl::kXl330M288) return trouble(j, kServoError);
      s.step = Step::TorqueOff;
      return;
    case Step::TorqueOff: s.step = Step::WatchdogOff; return;
    case Step::WatchdogOff: s.step = Step::HardwareError; return;
    case Step::HardwareError:
      if (a.error || a.n != 1 || a.data[0]) return trouble(j, kServoError);
      s.step = Step::CheckLimit;
      return;
    case Step::CheckLimit:
      if (!right) {
        if (s.writes >= 2 * kCount) return trouble(j, kLimitLost);
        s.step = Step::SetLimit;
        return;
      }
      if (++s.limit < kCount) return;
      s.limit = 0;
      if (s.wrote) { s.wrote = false; return; }  // once more from the top
      s.step = Step::FindPosition;
      return;
    case Step::SetLimit:  // whether it took is for the reading to say
      s.writes++;
      s.wrote = true;
      s.step = Step::CheckLimit;
      return;
    case Step::FindPosition:
      if (a.error || a.n != dxl::reg::kMotion.size) return;
      s.goal = a.value(6, 4);
      if (s.goal < 0 || s.goal > 4095) return trouble(j, kServoError);
      s.step = Step::SetGoal;
      return;
    case Step::SetGoal: s.step = Step::CheckGoal; return;
    case Step::CheckGoal:  // the first pull must be towards where it already is
      if (a.error || a.n != 4 || a.value(0, 4) != s.goal) { s.step = Step::FindPosition; return; }
      s.step = Step::TorqueOn;
      return;
    case Step::TorqueOn:
      if (a.error) return trouble(j, kServoError);
      s.disturbed++;  // it was limp, so anything may have happened
      s.step = Step::WatchdogOn;
      return;
    case Step::WatchdogOn:
      if (a.error) return trouble(j, kServoError);
      s.step = Step::RecheckLimit;
      return;
    default:  // switching on must not have reset them either
      if (!right) return trouble(j, kLimitLost);
      if (++s.limit == kCount) take_hold(j, s.goal);
      return;
  }
}

// ---------------------------------------------------------------- the wire

size_t Neck::ask_step(int j, uint8_t* o) {
  using namespace dxl;
  Servo& s = joint_[j];
  const uint8_t id = id_of(j);
  const Limit& l = kLimits[s.limit < kCount ? s.limit : 0];
  switch (s.step) {
    case Step::ReadTorque:
    case Step::ConfirmOff: return read(o, id, reg::kTorque);
    case Step::CheckLimit:
    case Step::RecheckLimit: return read(o, id, l.reg);
    case Step::WatchdogOff: return write(o, id, reg::kBusWatchdog, 0);
    case Step::WatchdogOn: return write(o, id, reg::kBusWatchdog, cfg_.servo.bus_watchdog);
    case Step::ReadGoal:
    case Step::CheckGoal: return read(o, id, reg::kGoalPosition);
    case Step::Reboot: return reboot(o, id);
    case Step::Ping: return ping(o, id);
    case Step::TorqueOff: return write(o, id, reg::kTorque, 0);
    case Step::HardwareError: return read(o, id, reg::kHardwareError);
    case Step::SetLimit: return write(o, id, l.reg, wanted(l, cfg_.servo));
    case Step::FindPosition: return read(o, id, reg::kMotion);
    case Step::SetGoal: return write(o, id, reg::kGoalPosition, s.goal);
    case Step::TorqueOn: s.on = true; return write(o, id, reg::kTorque, 1);
  }
  return 0;
}

// Most urgent first: letting go, then new goals, then a reading of each servo, then errands in what's left
// of the period.
void Neck::ask(BusOut& out) {
  const auto due = [&](int j) { return static_cast<int32_t>(now_ - joint_[j].not_before) >= 0; };
  const auto send = [&](int j, About about, size_t n) {
    out.n = n;
    about_ = about;
    asked_ = j;
    asked_at_ = now_;
    waiting_ = true;
    reader_.clear();  // a late answer to the last request isn't an answer to this one
  };

  for (int j = 0; j < kJoints; j++)
    if (joint_[j].phase == Phase::Release && due(j)) return send(j, About::Step, ask_step(j, out.bytes));

  if (static_cast<int32_t>(now_ - period_at_) >= 0) {
    period_at_ = now_ + cfg_.period;
    unread_ = (1 << kJoints) - 1;
    plan();
    uint8_t ids[kJoints];
    int32_t goals[kJoints];
    size_t n = 0;
    for (int j = 0; j < kJoints; j++)
      if (joint_[j].phase == Phase::Hold) { ids[n] = id_of(j); goals[n++] = joint_[j].goal; }
    if (n) {  // nobody answers this one, so allow for the time it takes to send
      out.n = dxl::sync_write(out.bytes, dxl::reg::kGoalPosition, ids, goals, n);
      busy_until_ = now_ + 2 + static_cast<uint32_t>(out.n) * 10 / 115;
      return;
    }
  }
  for (int j = 0; j < kJoints; j++) {
    if (!(unread_ & 1 << j)) continue;
    unread_ &= ~(1 << j);
    if (joint_[j].phase == Phase::Prepare && !due(j)) continue;  // restarting
    if (dead(j) && static_cast<int32_t>(now_ - joint_[j].look_after) < 0) continue;
    return send(j, About::Motion, dxl::read(out.bytes, id_of(j), dxl::reg::kMotion));
  }

  if (static_cast<int32_t>(period_at_ - now_) < static_cast<int32_t>(cfg_.errand)) return;
  for (int i = 0; i < kJoints; i++) {
    const int j = (turn_ + i) % kJoints;
    const Phase p = joint_[j].phase;
    if (p == Phase::Limp || p == Phase::Hold || p == Phase::Release || !due(j)) continue;
    turn_ = j + 1;
    return send(j, About::Step, ask_step(j, out.bytes));
  }
  for (size_t tries = 0; tries < kPatrols * kJoints; tries++, patrol_++) {
    const int j = static_cast<int>(patrol_ % kJoints);
    const size_t what = patrol_ / kJoints % kPatrols;
    if (!due(j) || (joint_[j].phase != Phase::Hold && what != kCount + 1)) continue;
    const dxl::Reg r = what < kCount ? kLimits[what].reg : what == kCount ? dxl::reg::kTorque : dxl::reg::kTemperature;
    return send(j, About::Patrol, dxl::read(out.bytes, id_of(j), r));
  }
}

}  // namespace head
