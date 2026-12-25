#include "relay.hpp"

#include <algorithm>

namespace sc {
namespace {
constexpr uint8_t kSure = 2;  // readings in a row, so that one bad reading means nothing
}

RelayWatch::Release RelayWatch::tick(uint16_t mv, uint32_t dt, Drive drive, bool cut) {
  if (first_) {
    level_ = mv;  // after a crash it may still be closed, so this is worth having
    for (auto& b : before_) b = mv;
  }
  first_ = false;
  const bool falling = mv + cfg_.relay_falling < before_[oldest_];
  before_[oldest_] = mv;
  oldest_ = (oldest_ + 1) % 4;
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
    in_a_row_ = mv >= cfg_.relay_on && mv >= lowest_ + cfg_.relay_rise ? in_a_row_ + 1 : 0;
    if (in_a_row_ < kSure) return Release::None;
    closed_ = true;
    closed_for_ = 0;
    in_a_row_ = 0;
    level_ = mv;
    return Release::None;
  }

  if (drive == Drive::Pulsed) {  // it should be closed, and the motors' own silence says if it isn't
    level_ = mv;
    closed_for_ += dt;
    in_a_row_ = 0;
    return Release::None;
  }
  if (drive == Drive::High) level_ = std::max(level_, mv);
  const bool gone = mv < cfg_.relay_on || mv + cfg_.relay_drop < level_;
  if (!gone && !falling) flat_at_ = off_for_;
  in_a_row_ = gone ? in_a_row_ + 1 : 0;
  if (in_a_row_ < kSure) return Release::None;
  closed_ = false;
  in_a_row_ = 0;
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
