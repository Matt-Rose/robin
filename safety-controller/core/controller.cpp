#include "controller.hpp"

#include <algorithm>
#include <cmath>

namespace sc {
namespace {
constexpr float kPi = 3.14159265f;
constexpr float kFar = 4000.0f;

uint32_t older(uint32_t age, uint32_t dt) { return age > UINT32_MAX - dt ? UINT32_MAX : age + dt; }
float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
float toward(float v, float to, float step) { return to > v ? fminf(v + step, to) : fmaxf(v - step, to); }
}  // namespace

Controller::Controller(const Config& cfg, bool watchdog_reset, uint8_t bad_releases, uint8_t boot)
    : cfg_(cfg), memory_(cfg_), relay_(cfg_), bad_releases_(bad_releases), boot_(boot) {
  for (auto& a : floor_age_) a = UINT32_MAX;
  for (auto& a : depth_age_) a = UINT32_MAX;
  for (auto& g : gap_) g = UINT32_MAX;
  for (auto& c : clearance_) c = kFar;
  if (watchdog_reset) stop(kWatchdog);
}

void Controller::tick(const Inputs& in, Outputs& out) {
  const uint32_t dt = first_ ? 0 : in.now_ms - last_now_;  // right across the 49-day wrap
  last_now_ = in.now_ms;
  first_ = false;

  read_link(in, dt);
  read_sensors(in, dt);
  read_motors(in, dt);
  read_battery(in, dt);
  read_relay(in, dt);
  hazards_ = find_hazards(in, dt);
  update_tolerated(dt);
  step_state(dt);
  set_speeds(dt);

  // One request per tick, left and right in turn: the bus allows one conversation at a time.
  asked_ = asked_ == 0 ? 1 : 0;
  rx_n_ = 0;
  const uint8_t id = static_cast<uint8_t>(asked_ + 1);
  if (state_ == State::Run) {
    const float mm_s = asked_ == 0 ? left_ : -right_;
    const float rpm = mm_s * 60.0f / (2 * kPi * cfg_.wheel_radius);
    motor_speed(out.motor_tx, id, static_cast<int16_t>(rpm));  // rounds towards zero
  } else {
    motor_brake(out.motor_tx, id);  // also the first thing said after any reset
  }

  // The relay's pulse. Reached only if everything above ran and agreed. When it ends, the
  // capacitor holds the relay for ~0.25 s, which is the time the brake has to work.
  using Drive = RelayWatch::Drive;
  const bool testing = state_ == State::Arming && arm_ == Arm::Test;
  const bool power = state_ == State::Run || (state_ == State::Arming && !testing);
  drive_ = testing ? Drive::High : power ? Drive::Pulsed : Drive::Off;
  pin_ = testing || (power && !pin_);
  out.relay_pin = pin_;

  out.pi_tx_n = 0;
  status_in_ += dt;
  if (status_in_ >= 20) {
    status_in_ = 0;
    out.pi_tx_n = write_status(in.now_ms, out.pi_tx);
  } else {
    const bool linked = link_age_ <= cfg_.link_timeout, show = linked && cmd_.show_depth && state_ == State::Parked;
    if (!show) next_row_ = 8;
    if (linked && cmd_.tell_ahead) out.pi_tx_n = write_ahead(in, out.pi_tx);
    if (show && out.pi_tx_n == 0) out.pi_tx_n = write_depth_row(in, out.pi_tx);
  }
}

// ---------------------------------------------------------------- inputs

void Controller::read_link(const Inputs& in, uint32_t dt) {
  link_age_ = older(link_age_, dt);
  fresh_ack_ = false;
  Command c;
  for (size_t i = 0; i < in.pi_rx_n; i++) {
    if (!reader_.push(in.pi_rx[i], c)) continue;
    if (any_cmd_ && c.seq == cmd_.seq) continue;  // a repeat is not news
    cmd_ = c;
    any_cmd_ = true;
    link_age_ = 0;
    fresh_ack_ = c.ack && !c.enable && c.still();  // step_state() checks the number
  }
}

void Controller::read_sensors(const Inputs& in, uint32_t dt) {
  for (int i = 0; i < kFloor; i++) {
    const FloorIn& f = in.floor[i];
    floor_age_[i] = older(floor_age_[i], dt);
    const bool is_new = floor_seen_[i] ? f.count != floor_count_[i] : f.count != 0;
    note_reading(kFloorPart + i, is_new, cfg_.floor_every, dt, in.setting_up);
    if (!is_new) continue;
    floor_seen_[i] = true;
    floor_count_[i] = f.count;
    floor_age_[i] = quiet_ = 0;
    floor_mm_[i] = f.valid ? f.mm : 0;
    if (!f.valid) {
      if (floor_miss_[i] < 255) floor_miss_[i]++;
      if (floor_miss_[i] >= cfg_.floor_misses) floor_bad_[i] = true;
      continue;
    }
    floor_miss_[i] = 0;
    const int off = static_cast<int>(f.mm) - cfg_.floor[i].baseline_mm;
    floor_bad_[i] = off > cfg_.floor_far || off < -static_cast<int>(cfg_.floor_near);
  }

  carry_memory();  // to where he is now, before anything new is added
  bool fresh[kDepth] = {}, any = false;
  for (int i = 0; i < kDepth; i++) {
    const DepthIn& d = in.depth[i];
    depth_age_[i] = older(depth_age_[i], dt);
    const bool is_new = depth_seen_[i] ? d.count != depth_count_[i] : d.count != 0;
    note_reading(kDepthPart + i, is_new, cfg_.depth_every, dt, in.setting_up);
    if (!is_new) continue;
    depth_seen_[i] = true;
    depth_count_[i] = d.count;
    depth_age_[i] = quiet_ = 0;
    fresh[i] = any = unshown_[i] = untold_[i] = true;
  }
  if (any) look_ahead(in, fresh);
}

// Counts a reading as missed when it's half as long again overdue, and another for each one after that.
void Controller::note_reading(int part, bool fresh, uint32_t every, uint32_t dt, int setting_up) {
  uint32_t& gap = gap_[part];
  if (fresh) gap = 0;
  if (fresh || (setting_up >= 0 && setting_up != part)) return;  // another's being set up: it's only waiting its turn
  if (gap == UINT32_MAX) {  // never heard from
    waited_[part] = older(waited_[part], dt);
    return;
  }
  const auto missed = [&] { return gap < every / 2 ? 0 : (gap - every / 2) / every; };
  const uint32_t before = missed();
  gap = older(gap, dt);
  misses_[part] = static_cast<uint8_t>(misses_[part] + missed() - before);
}

void Controller::carry_memory() {
  float mm[2];
  for (int i = 0; i < 2; i++) {
    mm[i] = static_cast<float>(motor_[i].odometer - carried_[i]) / 32768 * 2 * kPi * cfg_.wheel_radius;
    carried_[i] = motor_[i].odometer;
  }
  memory_.carry(mm[0], mm[1]);
}

// Turns the two depth frames into "nearest obstacle" and "is the floor there".
// The sensor reports distance along its own axis, not along each zone's ray (ST calls it
// perpendicular distance), so a zone's point is d * (1, tan az, tan el).
void Controller::look_ahead(const Inputs& in, const bool* fresh) {
  edge_ahead_ = false;
  for (int s = 0; s < kDepth; s++) {
    const DepthCfg& c = cfg_.depth[s];
    clearance_[s] = kFar;
    if (!c.fitted) continue;
    const float sp = sinf(c.pitch_deg * kPi / 180), cp = cosf(c.pitch_deg * kPi / 180);
    int missing = 0;
    Memory::Point at[kZones];
    bool obstacle[kZones] = {};
    for (int k = 0; k < kZones; k++) {
      const int row = k / 8, col = k % 8, i = c.zone(row, col);
      const float te = tanf((3.5f - static_cast<float>(row)) * 5.625f * kPi / 180);
      const float ta = tanf((3.5f - static_cast<float>(col)) * 5.625f * kPi / 180);
      const float ux = cp - te * sp, uz = sp + te * cp;  // per mm of reported distance
      const float d = in.depth[s].mm[i] == kUnsure ? 0 : in.depth[s].mm[i];
      const float x = c.x + d * ux, y = c.y + d * ta, z = c.z + d * uz;

      if (d > 0) {
        if (x < cfg_.bumper_front + 15 && z < 75 && z > 0) continue;  // our own bumper
        at[i] = {x, y, z};
        obstacle[i] = z > cfg_.obstacle_low && z < cfg_.obstacle_high;
        if (obstacle[i] && fabsf(y) < cfg_.corridor)
          clearance_[s] = fminf(clearance_[s], fmaxf(0, x - cfg_.bumper_front));
      }
      if (uz < 0) {  // this zone should meet the floor
        const float df = -c.z / uz;
        const float xf = c.x + df * ux - cfg_.bumper_front, yf = c.y + df * ta;
        if (xf < cfg_.edge_range && fabsf(yf) < cfg_.corridor &&
            (d <= 0 || z < -cfg_.edge_depth))
          missing++;
      }
    }
    if (missing >= 2) edge_ahead_ = true;
    if (fresh[s]) memory_.look(s, in.depth[s].mm, at, obstacle);  // an old picture says where things were
  }
}

void Controller::read_motors(const Inputs& in, uint32_t dt) {
  for (auto& m : motor_) m.age = older(m.age, dt);
  for (size_t i = 0; i < in.motor_rx_n; i++) {
    if (rx_n_ == sizeof rx_) {
      for (size_t k = 1; k < rx_n_; k++) rx_[k - 1] = rx_[k];
      rx_n_--;
    }
    rx_[rx_n_++] = in.motor_rx[i];
  }
  if (asked_ < 0) return;
  bool answered = false;
  for (size_t at = 0; at + kMotorFrame <= rx_n_; at++) {
    MotorReply r;
    if (!parse_motor(rx_ + at, r) || r.id != asked_ + 1) continue;
    Motor& m = motor_[asked_];
    const float sign = asked_ == 0 ? 1.0f : -1.0f;
    if (m.have_position) {
      int d = static_cast<int>(r.position) - m.last.position;
      if (d > 16384) d -= 32768;
      if (d < -16384) d += 32768;
      m.odometer += asked_ == 0 ? d : -d;
    }
    m.have_position = true;
    m.last = r;
    m.speed = sign * r.rpm * 2 * kPi * cfg_.wheel_radius / 60;
    m.amps = sign * r.amps;
    m.age = 0;
    answered = true;
    break;
  }
  if (!answered && state_ == State::Run) misses_[kMotorPart + asked_]++;
}

void Controller::read_battery(const Inputs& in, uint32_t dt) {
  battery_age_ = older(battery_age_, dt);
  note_reading(kBatteryPart, in.battery.count != battery_count_, cfg_.battery_every, dt, in.setting_up);
  if (in.battery.count != battery_count_) {
    battery_count_ = in.battery.count;
    const bool first = battery_age_ > cfg_.battery_timeout;
    battery_age_ = 0;
    battery_ma_ = in.battery.ma;
    const float mv = in.battery.mv;
    battery_mv_ = first ? mv : battery_mv_ + (mv - battery_mv_) * cfg_.battery_smoothing;
  }
  if (battery_age_ > cfg_.battery_timeout) {
    battery_ = Battery::Unknown;
    return;
  }
  // A worse level is believed at once, a better one only past the hysteresis.
  const auto level = [&](float mv) {
    return mv < cfg_.battery_empty ? Battery::Empty : mv < cfg_.battery_low ? Battery::Low : Battery::Ok;
  };
  const Battery now = level(battery_mv_), sure = level(battery_mv_ - cfg_.battery_hysteresis);
  if (battery_ == Battery::Unknown || now > battery_) battery_ = now;
  else if (sure < battery_) battery_ = sure;
}

void Controller::read_relay(const Inputs& in, uint32_t dt) {
  // The sensors share their 5 V with what drives the relay. Two whole rounds without a word from any of them: it's the supply
  // that has gone, and nothing has charged the relay's hold since. It lets go sooner then than after the last pulse, until it
  // has been pulsed for long enough again. The supply may be back before it lets go.
  quiet_ = older(quiet_, dt);
  if (quiet_ > 2 * cfg_.floor_every) charged_for_ = 0;
  else if (drive_ == RelayWatch::Drive::Pulsed) charged_for_ = older(charged_for_, dt);

  const auto how = relay_.tick(in.relay_mv, dt, drive_, in.stop_button || in.charger);
  if (!cfg_.check_relay || how == RelayWatch::Release::None) return;
  if (how == RelayWatch::Release::Bad && charged_for_ < cfg_.relay_full) return;
  if (how == RelayWatch::Release::Good) {
    bad_releases_ = 0;
    return;
  }
  if (bad_releases_ < cfg_.relay_strikes) bad_releases_++;
  stop(kRelayTiming);  // from Parked too: it has to be acknowledged before the next arming
}

LightState Controller::lights() const {
  const auto report = [&](int shift) { return static_cast<Report>(cmd_.health >> shift & 3); };
  return {battery_, static_cast<uint8_t>(state_), hazards_, causes_, tolerated_,
          link_age_ <= cfg_.link_timeout, report(0), report(2), report(4)};
}

// ---------------------------------------------------------------- decisions

bool Controller::motor_faulty(const Motor& m, bool just_stopped) const {
  const bool spoke = m.age <= cfg_.motor_timeout;
  const bool powered = just_stopped || state_ == State::Run || (state_ == State::Arming && arm_ == Arm::Close);
  return powered && spoke && ((m.last.error & 0x1F) || m.last.mode != kSpeedLoop);  // brake only works in speed loop
}

uint32_t Controller::find_hazards(const Inputs& in, uint32_t dt) {
  uint32_t h = 0;
  if (dt > cfg_.loop_late) h |= kLoopLate;
  if (in.bump_left) h |= kBumpLeft;
  if (in.bump_right) h |= kBumpRight;
  if (in.stop_button) h |= kStopButton;
  if (in.charger) h |= kCharger;
  if (link_age_ > cfg_.link_timeout) h |= kLinkLost;
  for (int i = 0; i < kFloor; i++) {
    if (!cfg_.floor[i].fitted) continue;
    if (floor_age_[i] > cfg_.floor_timeout) h |= kFloorSilent;
    else if (floor_bad_[i]) h |= kDrop0 << i;
  }
  for (int i = 0; i < kDepth; i++)
    if (cfg_.depth[i].fitted && depth_age_[i] > cfg_.depth_timeout) h |= kDepthSilent;

  // Motors can only be judged while they have power and have spoken.
  for (const auto& m : motor_) {
    if (state_ == State::Run && m.age > cfg_.motor_timeout) h |= kMotorSilent;
    if (motor_faulty(m)) h |= kMotorFault;
  }
  const bool fast[2] = {fabsf(motor_[0].speed) > fabsf(left_) + cfg_.runaway_margin,
                        fabsf(motor_[1].speed) > fabsf(right_) + cfg_.runaway_margin};
  runaway_for_ = state_ == State::Run && (fast[0] || fast[1]) ? runaway_for_ + dt : 0;
  if (runaway_for_ > cfg_.runaway_time) h |= kRunaway;
  // His tail and sides have no sensor. By the current, because on a smooth floor a blocked wheel slides and goes on turning.
  for (int i = 0; i < 2; i++) {
    uint32_t& hard = pushing_for_[i];
    if (state_ != State::Run) hard = 0;
    else if (fabsf(motor_[i].amps) > cfg_.push_amps) hard = older(hard, dt);
    else hard -= std::min(hard, dt);
    if (hard > cfg_.push_time) h |= kPushing;
  }

  // Long after the pulse ended, the contact is still closed, or a motor still answers. It has probably welded.
  if (cfg_.check_relay && relay_.off_for() > cfg_.relay_open &&
      (relay_.closed() || motor_[0].age <= cfg_.motor_timeout || motor_[1].age <= cfg_.motor_timeout))
    h |= kRelayStuck;
  if (cfg_.check_relay && bad_releases_ >= cfg_.relay_strikes) h |= kRelayLocked;
  find_faults(fast);
  return h;
}

// The same rules as the hazards, part by part, except that a sensor isn't blamed for starting up or for waiting its turn.
void Controller::find_faults(const bool* fast) {
  faults_ = 0;
  const auto quiet = [&](int part, uint32_t timeout) {
    if (gap_[part] == UINT32_MAX ? waited_[part] > cfg_.starting : gap_[part] > timeout) faults_ |= silent(part);
  };
  for (int i = 0; i < kFloor; i++)
    if (cfg_.floor[i].fitted) quiet(kFloorPart + i, cfg_.floor_timeout);
  for (int i = 0; i < kDepth; i++)
    if (cfg_.depth[i].fitted) quiet(kDepthPart + i, cfg_.depth_timeout);
  quiet(kBatteryPart, cfg_.battery_timeout);
  // The first motor to fail stops him, and they're asked in turn. So the other is looked at a little sooner, or a little after.
  const uint32_t longest = std::max(motor_[0].age, motor_[1].age);
  const bool just_stopped = state_ == State::Stopped && in_state_ <= kMotorsStillOn;
  for (int i = 0; i < 2; i++) {
    const Motor& m = motor_[i];
    if (state_ == State::Run && longest > cfg_.motor_timeout && m.age > cfg_.motor_timeout / 2) faults_ |= silent(kMotorPart + i);
    if (motor_faulty(m, just_stopped)) faults_ |= kMotorError << i;
    if (runaway_for_ > cfg_.runaway_time && fast[i]) faults_ |= kMotorRunaway << i;
  }
}

void Controller::update_tolerated(uint32_t dt) {
  for (int b = 0; b < 10; b++) {
    const uint32_t bit = 1u << b;
    clear_for_[b] = hazards_ & bit ? 0 : older(clear_for_[b], dt);
    if (clear_for_[b] >= cfg_.clear_hold) tolerated_ &= ~bit;
  }
}

void Controller::stop(uint32_t why) {
  if (state_ == State::Stopped && !(why & ~causes_)) return;
  if (state_ != State::Stopped) {
    state_ = State::Stopped;
    in_state_ = 0;
    causes_ = 0;
    tolerated_ = 0;
    blamed_ = 0;
  }
  causes_ |= why;
  blamed_ |= faults_;
  if (++stop_id_ == 0) stop_id_ = 1;  // a new reason needs a new acknowledgement
  left_ = right_ = 0;
}

void Controller::step_state(uint32_t dt) {
  in_state_ = older(in_state_, dt);
  const uint32_t trouble = hazards_ & ~tolerated_;
  const auto enter = [&](State s) { state_ = s; in_state_ = 0; left_ = right_ = 0; };

  switch (state_) {
    case State::Parked:
      if (!cmd_.enable || (hazards_ & kLinkLost)) break;
      if (trouble) return stop(trouble);
      if (cfg_.check_relay && relay_.closed()) break;  // not until it has opened from last time
      for (auto& m : motor_) m.age = UINT32_MAX;  // replies from before don't count
      arm_ = cfg_.check_relay ? Arm::Test : Arm::Close;
      clicked_ = false;
      enter(State::Arming);
      break;

    case State::Arming:
      if (trouble) return stop(trouble);
      if (!cmd_.enable) return enter(State::Parked);
      if (arm_ == Arm::Test) {  // the pin is held high, and a healthy relay closes once and lets go
        if (relay_.closed()) {
          clicked_ = true;
        } else if (clicked_) {
          arm_ = Arm::Close;
          for (auto& m : motor_) m.age = UINT32_MAX;  // nor do replies from the click
          break;
        }
        if (in_state_ > cfg_.relay_test) return stop(clicked_ ? kRelayStuck : kRelayUnseen);
        break;
      }
      if (cfg_.check_relay && !(relay_.closed() && relay_.closed_for() >= cfg_.relay_full)) {
        if (in_state_ > cfg_.arm_timeout) return stop(kRelayUnseen);  // and until then its hold isn't full
      } else if (motor_[0].age <= cfg_.motor_timeout && motor_[1].age <= cfg_.motor_timeout) {
        if (cmd_.still()) enter(State::Run);  // never start on a speed left over from before
      } else if (in_state_ > cfg_.arm_timeout) {
        for (int i = 0; i < 2; i++)
          if (motor_[i].age > cfg_.motor_timeout) faults_ |= silent(kMotorPart + i);
        return stop(kMotorSilent);
      }
      break;

    case State::Run:
      if (trouble) return stop(trouble);
      if (!cmd_.enable) return enter(State::Parked);
      if (tolerated_) {
        recover_left_ -= (fabsf(motor_[0].speed) + fabsf(motor_[1].speed)) / 2 * static_cast<float>(dt) / 1000;
        if (recover_left_ <= 0) return stop(kRecoverySpent | tolerated_);
      }
      break;

    case State::Stopped:
      stop(hazards_);  // records anything new
      blamed_ |= faults_;
      if (fresh_ack_ && cmd_.ack == stop_id_ && in_state_ >= cfg_.stop_dwell &&
          !(cfg_.check_relay && relay_.closed()) && !(hazards_ & ~kDirectional)) {
        tolerated_ = hazards_;
        overruled_ = cmd_.overrule;
        recover_left_ = cfg_.recover_mm;
        causes_ = 0;
        enter(State::Parked);
      }
      break;
  }
}

void Controller::set_speeds(uint32_t dt) {
  limits_ = 0;
  if (state_ != State::Run) { left_ = right_ = 0; return; }

  float v = (cmd_.left + cmd_.right) / 2.0f;
  float w = (cmd_.right - cmd_.left) / 2.0f;  // rim speed from turning
  const float w_max = cfg_.omega / 1000 * cfg_.track / 2;

  if (tolerated_) {
    if (!overruled_) {  // straight, and away from it
      uint32_t front = kBumpLeft | kBumpRight;
      for (int i = 0; i < kFloor; i++) if (cfg_.floor[i].front) front |= kDrop0 << i;
      if (tolerated_ & front) v = fminf(v, 0);
      if (tolerated_ & ~front) v = fmaxf(v, 0);
      w = 0;
    }
    // Overruled: any direction the Pi likes. A sensor that wasn't part of the acknowledgement
    // still stops it, and at this speed it stops within about 15 mm.
    const float fastest = fabsf(v) + fabsf(w);
    if (fastest > cfg_.v_recover) {
      v *= cfg_.v_recover / fastest;
      w *= cfg_.v_recover / fastest;
    }
    limits_ |= overruled_ ? kLimRecover | kLimOverruled : kLimRecover;
  } else {
    // Limits are on the faster wheel, |v| + |w|: that is the one that reaches an edge first.
    // Both wheels are scaled together, so the path keeps its shape.
    float k = 1;
    const auto limit = [&](float value, float most, uint8_t why) {
      if (value * k > most) { k = most / value; limits_ |= why; }
    };
    limit(fabsf(v) + fabsf(w), cfg_.v_forward, kLimSpeed);
    limit(fabsf(w), w_max, kLimSpeed);
    if (v < 0) limit(-v, cfg_.v_reverse, kLimSpeed);
    if (v > 0 && edge_ahead_) limit(v + fabsf(w), cfg_.v_creep, kLimEdge);
    v *= k;
    w *= k;
    // An obstacle only takes away the forward part, so the robot can still turn away from it.
    const float room = fminf(clearance_[0], clearance_[1]) - cfg_.standoff;
    const float near = room > 0 ? sqrtf(2 * cfg_.approach_decel * room) : 0;
    if (v > near) { v = near; limits_ |= kLimObstacle; }
    // One along the path he's been told to drive slows all of it, turning included, or the bumper's end would
    // swing into what he can no longer see.
    const float fastest = fabsf(v) + fabsf(w);
    const Memory::Room ahead = memory_.room(v, w);
    const float left = ahead.mm - cfg_.standoff;
    const float most = left > 0 ? sqrtf(2 * cfg_.approach_decel * left) : 0;
    if (fastest > most) {
      v *= most / fastest;
      w *= most / fastest;
      limits_ |= ahead.in_view ? kLimObstacle : kLimRemembered;
    }
  }

  const auto ramp = [&](float now, float to) {
    const bool slowing = fabsf(to) < fabsf(now) || now * to < 0;
    return toward(now, to, (slowing ? cfg_.decel : cfg_.accel) * static_cast<float>(dt) / 1000);
  };
  left_ = ramp(left_, v - w);
  right_ = ramp(right_, v + w);
}

// ---------------------------------------------------------------- report to the Pi

// For a person to check which sensor is which, and which way up. Nothing here acts on it. Each row goes out twice: as the
// sensor gave it, and as look_ahead() and the memory use it, turned the way that config.hpp says.
size_t Controller::write_depth_row(const Inputs& in, uint8_t* out) {
  if (next_row_ > 7) {
    // An old one would look like news, if its sensor had died since.
    const auto has_news = [&](int i) { return unshown_[i] && depth_age_[i] <= cfg_.depth_timeout; };
    int s = 1 - showing_from_;  // in turn, if both have a new one
    if (!has_news(s)) s = showing_from_;
    if (!has_news(s)) return 0;
    unshown_[s] = false;
    showing_ = in.depth[s];
    showing_from_ = s;
    next_row_ = 0;
  }
  uint8_t p[5 + 2 * 8 * 2] = {kMsgDepthRow, kLinkVersion, static_cast<uint8_t>(kDepthPart + showing_from_), showing_.count, static_cast<uint8_t>(next_row_)};
  for (int col = 0; col < 8; col++) {
    const uint16_t given = showing_.mm[next_row_ * 8 + col], used = showing_.mm[cfg_.depth[showing_from_].zone(next_row_, col)];
    uint8_t* at = p + 5 + 2 * col;
    at[0] = static_cast<uint8_t>(given);
    at[1] = static_cast<uint8_t>(given >> 8);
    at[16] = static_cast<uint8_t>(used);
    at[17] = static_cast<uint8_t>(used >> 8);
  }
  next_row_++;
  return encode_packet(p, sizeof p, out);
}

// One message for each new picture, if there's a moment for it before the next one comes. Never in a tick that has just taken
// a picture in, which is the longest kind.
size_t Controller::write_ahead(const Inputs& in, uint8_t* out) {
  int s = -1;
  for (int i = 0; i < kDepth; i++) {
    if (depth_age_[i] == 0) return 0;
    if (depth_age_[i] > cfg_.depth_every) untold_[i] = false;  // too late to be news
    if (untold_[i] && (s < 0 || depth_age_[i] > depth_age_[s])) s = i;
  }
  if (s < 0) return 0;
  untold_[s] = false;
  const Ahead a = describe(cfg_, s, in.depth[s].mm, memory_);
  uint8_t p[kMaxPayload];
  size_t n = 0;
  const auto u8 = [&](uint32_t v) { p[n++] = v & 0xFF; };
  const auto s16 = [&](float v) { const auto i = static_cast<uint16_t>(static_cast<int16_t>(lroundf(v))); u8(i); u8(i >> 8u); };
  u8(kMsgAhead);
  u8(kLinkVersion);
  u8(static_cast<uint8_t>(kDepthPart + s));
  u8(in.depth[s].count);
  const uint32_t when = in.now_ms - depth_age_[s];
  for (int i = 0; i < 4; i++) u8(when >> 8 * i);
  s16(cfg_.depth[s].x);
  s16(cfg_.depth[s].y);
  s16(a.from);
  for (const Ahead::Column& c : a.column) {  // no obstacle is 0 high, and nothing is open as far as 0, so those mean none
    for (const float v : {c.x, c.y, c.z}) s16(c.thing ? v : 0);
    for (const float v : {c.to, c.to_y}) s16(c.open ? v : 0);
  }
  static_assert(14 + 8 * 10 <= kMaxPayload, "it fits");
  return encode_packet(p, n, out);
}

size_t Controller::write_status(uint32_t now, uint8_t* out) {
  uint8_t p[kMaxPayload];
  size_t n = 0;
  const auto u8 = [&](uint32_t v) { p[n++] = v & 0xFF; };
  const auto u16 = [&](uint32_t v) { u8(v); u8(v >> 8); };
  const auto u32 = [&](uint32_t v) { u16(v); u16(v >> 16); };
  const auto s16 = [&](float v) { u16(static_cast<uint16_t>(static_cast<int16_t>(clampf(v, -32000, 32000)))); };
  u8(kMsgStatus);
  u8(kLinkVersion);
  u16(status_seq_++);
  u32(now);
  u8(static_cast<uint8_t>(state_));
  u8(state_ == State::Stopped ? stop_id_ : 0);
  u32(hazards_);
  u32(causes_);
  u32(tolerated_);
  u8(limits_ | (edge_ahead_ ? 0x80 : 0));
  u16(cmd_.seq);
  u16(reader_.rejected);
  s16(left_);
  s16(right_);
  s16(motor_[0].speed);
  s16(motor_[1].speed);
  u32(static_cast<uint32_t>(motor_[0].odometer));
  u32(static_cast<uint32_t>(motor_[1].odometer));
  u8(motor_[0].last.error);
  u8(motor_[1].last.error);
  s16(fminf(clearance_[0], clearance_[1]));
  for (int i = 0; i < kFloor; i++) u16(floor_mm_[i]);
  u8(static_cast<uint8_t>(battery_));
  u16(static_cast<uint32_t>(battery_mv_));
  s16(battery_ma_);
  u16(relay_.mv());
  u16(relay_.took());
  u8(bad_releases_);
  u32(faults_ | (state_ == State::Stopped ? blamed_ : 0));
  for (uint8_t m : misses_) u8(m);
  u8(boot_);
  for (const Motor& m : motor_) s16(m.amps * 1000);
  static_assert(95 <= kMaxPayload, "the status fits");
  return encode_packet(p, n, out);
}

}  // namespace sc
