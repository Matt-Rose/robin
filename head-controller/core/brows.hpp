// The two eyebrows: hobby servos that can't say where they are. Both may move together only while the neck is
// still, because of the current they draw (HARDWARE.md, "Head"). Once one has had time to arrive its pulses stop, so
// that it doesn't buzz. Its own friction keeps it there, and nothing can feel it if somebody moves it.
#pragma once
#include "config.hpp"

namespace head {

class Brows {
 public:
  explicit Brows(const HeadCfg& cfg = {}) : cfg_(cfg) {}
  // `wanted` in degrees from level, or null until the Pi has said. `neck`: it's moving, or about to.
  void tick(uint32_t now, const int8_t* wanted, bool neck);
  void place_again() { sent_[0] = sent_[1] = 0; }  // somebody may have moved them
  bool both_moving() const { return busy_[0] && busy_[1]; }
  uint16_t pulse_us[2] = {};  // left, right. 0 = no pulses, so limp

 private:
  const HeadCfg cfg_;
  uint16_t sent_[2] = {};    // where each was last sent. 0 = it may be anywhere
  uint32_t moved_at_[2] = {};
  bool busy_[2] = {};
  int turn_ = 0;             // whose go it is, when they have to take turns
  uint32_t turn_since_ = 0;
};

}  // namespace head
