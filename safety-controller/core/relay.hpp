// Watches the motor supply after the relay's contact, and says whether the contact is closed. It only ever
// refuses to clear a stop or to arm. Nothing here can delay or prevent braking.
//
// It doesn't use the battery's reading, because a failed battery sensor mustn't strand the robot. It compares
// the supply with its own level at the last pulse.
#pragma once
#include "config.hpp"

namespace sc {

class RelayWatch {
 public:
  enum class Drive : uint8_t { Off, High, Pulsed };  // what the relay's pin has been doing since the last call
  enum class Release : uint8_t { None, Good, Bad };

  explicit RelayWatch(const Config& cfg) : cfg_(cfg) {}
  // `cut`: the stop button or the charger, which cut the coil themselves. Returns how a release went, once,
  // when it's over. One that can't be judged is None.
  Release tick(uint16_t mv, uint32_t dt, Drive drive, bool cut);

  bool closed() const { return closed_; }           // true until it's been seen to be open
  uint32_t closed_for() const { return closed_for_; }  // ms, while pulsed
  uint32_t off_for() const { return off_for_; }        // ms since the pin last did anything
  uint32_t took() const { return took_; }              // ms, the last release that was timed. 0 = none yet
  uint16_t mv() const { return mv_; }

 private:
  Release opened();

  const Config& cfg_;
  bool closed_ = true, first_ = true, cut_ = false;
  uint16_t mv_ = 0;
  uint16_t before_[4] = {};  // the readings before this one
  uint8_t oldest_ = 0;
  uint16_t level_ = 0;    // while closed: to fall away from
  uint16_t lowest_ = 0;   // while open: to rise from
  uint8_t in_a_row_ = 0;  // readings that say it has changed
  uint32_t closed_for_ = 0, off_for_ = 0, flat_at_ = 0, took_ = 0;
};

}  // namespace sc
