#include "relay.hpp"

#include <algorithm>

namespace sc {
namespace {
// So that one bad reading means nothing, high or low. It costs one reading's delay.
uint16_t middle(uint16_t a, uint16_t b, uint16_t c) {
  return std::max(std::min(a, b), std::min(std::max(a, b), c));
}
}  // namespace

RelayWatch::Release RelayWatch::tick(uint16_t raw, uint32_t dt, Drive drive, bool cut) {
  if (first_) last_[0] = last_[1] = raw;
  const uint16_t mv = middle(raw, last_[0], last_[1]);
  last_[0] = last_[1];
  last_[1] = raw;
  if (first_) {
    level_ = mv;  // after a crash it may still be closed, so this is worth having
    for (auto& b : before_) b = mv;
  }
  first_ = false;
  const bool falling = mv + cfg_.relay_falling < before_[oldest_];
  before_[oldest_] = mv;
  oldest_ = static_cast<uint8_t>((oldest_ + 1) % 4);
  mv_ = mv;

  if (drive == Drive::Off) {
    off_for_ = off_for_ > UINT32_MAX - dt ? UINT32_MAX : off_for_ + dt;
    if (off_for_ <= cfg_.relay_pump) cut_ |= cut;  // later than that, it has already let go of the coil
  } else {
    off_for_ = flat_at_ = 0;
    cut_ = cut;
  }

  if (!closed_) {
    lowest_ = std::min(lowest_, mv);
    if (mv < cfg_.relay_on || mv < lowest_ + cfg_.relay_rise) return Release::None;
    closed_ = true;
    closed_for_ = 0;
    level_ = mv;
    return Release::None;
  }

  if (drive == Drive::Pulsed) {  // it should be closed, and the motors' own silence says if it isn't
    level_ = mv;
    closed_for_ += dt;
    return Release::None;
  }
  if (drive == Drive::High) level_ = std::max(level_, mv);
  const bool gone = mv < cfg_.relay_on || mv + cfg_.relay_drop < level_;
  if (!gone && !falling) flat_at_ = off_for_;
  if (!gone) return Release::None;
  closed_ = false;
  lowest_ = mv;
  return opened();
}

RelayWatch::Release RelayWatch::opened() {
  // The hold takes time to build up, and a supply that couldn't be seen can't be timed.
  const bool timed = off_for_ > 0 && closed_for_ >= cfg_.relay_full && level_ >= cfg_.relay_on;
  closed_for_ = 0;
  if (!timed) return Release::None;
  took_ = flat_at_;
  const uint32_t soonest = cut_ ? cfg_.relay_soonest_cut : cfg_.relay_soonest;
  return took_ < soonest || took_ > cfg_.relay_latest ? Release::Bad : Release::Good;
}

}  // namespace sc
