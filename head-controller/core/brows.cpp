#include "brows.hpp"

namespace head {

void Brows::tick(uint32_t now, const int8_t* wanted, bool neck) {
  for (int i = 0; i < 2; i++) {
    if (now - moved_at_[i] >= cfg_.brow_ms) busy_[i] = false;
    if (now - moved_at_[i] >= cfg_.brow_ms + cfg_.brow_hold) pulse_us[i] = 0;
  }
  if (!wanted) return;

  uint16_t to[2];
  bool wants[2];
  for (int i = 0; i < 2; i++) {
    int32_t d = wanted[i];
    if (d > cfg_.brow_range) d = cfg_.brow_range;
    if (d < -cfg_.brow_range) d = -cfg_.brow_range;
    to[i] = static_cast<uint16_t>(1500 + d * cfg_.brow_us);
    wants[i] = to[i] != sent_[i];
  }
  // A move from an unknown place is a jump, so those take turns too.
  const bool take_turns = neck || !sent_[0] || !sent_[1];
  if (take_turns) {
    // Give way after one move's time, so that one busy eyebrow can't keep the other waiting for ever.
    const int other = 1 - turn_;
    if (wants[other] && (!wants[turn_] || now - turn_since_ >= cfg_.brow_ms) && !busy_[turn_]) {
      turn_ = other;
      turn_since_ = now;
    }
    wants[1 - turn_] = false;
    if (busy_[1 - turn_] || (wants[turn_] && now - turn_since_ >= cfg_.brow_ms && to[1 - turn_] != sent_[1 - turn_]))
      wants[turn_] = false;
  }
  for (int i = 0; i < 2; i++) {
    if (!wants[i]) continue;
    pulse_us[i] = sent_[i] = to[i];
    moved_at_[i] = now;
    busy_[i] = true;
  }
}

}  // namespace head
