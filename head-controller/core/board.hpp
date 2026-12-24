// Everything the head decides. Pure logic: call tick() every millisecond with whatever arrived from the Pi, and
// send what it returns. The neck and eyebrows are still to come (work order 17): their part of the status is
// zero, which means limp.
#pragma once
#include "face.hpp"

namespace head {

struct BoardOut {
  uint8_t pi[kMaxPacket];
  size_t pi_n;
  bool draw;            // send `lights` now
  Rgb lights[kLights];
  // Keep this where a watchdog restart doesn't lose it but a power cut does, and give it to the next Board.
  uint32_t kept;
};

class Board {
 public:
  explicit Board(uint32_t kept = 0, const FaceCfg& cfg = {});
  void tick(uint32_t now, const uint8_t* pi, size_t pi_n, BoardOut& out);

 private:
  Show show() const;
  bool pi_heard() const { return heard_ && now_ - heard_at_ <= cfg_.pi_timeout; }

  const FaceCfg cfg_;
  Face face_;
  CommandReader reader_;
  Command cmd_;
  Status status_;
  uint32_t now_ = 0, heard_at_ = 0, drew_at_ = 0, said_at_ = 0;
  bool started_ = false, heard_ = false;
  bool updating_;       // the Pi's latest wish, which outlasts the Pi
  uint32_t updating_ms_;
};

}  // namespace head
