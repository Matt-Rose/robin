// Everything the head decides. Pure logic: call tick() every millisecond with whatever arrived, and send what
// it returns.
#pragma once
#include "brows.hpp"
#include "face.hpp"
#include "neck.hpp"

namespace head {

struct BoardIn {
  const uint8_t* pi = nullptr;
  size_t pi_n = 0;
  const uint8_t* servos = nullptr;  // from the one-wire bus, our own words included
  size_t servos_n = 0;
  uint16_t supply_mv = 0;           // 0 if it isn't wired
};

// What must survive a watchdog restart, but not a power cut.
struct Kept { uint32_t updating = 0, neck = 0; };

struct BoardOut {
  uint8_t pi[kMaxPacket];
  size_t pi_n;
  BusOut servos;
  uint16_t brow_us[2];  // left, right. 0 = no pulses
  bool draw;            // send `lights` now
  Rgb lights[kLights];
  Kept kept;            // give it to the next Board
};

class Board {
 public:
  explicit Board(const Kept& kept = {}, const FaceCfg& cfg = {}, const HeadCfg& head = {});
  void tick(uint32_t now, const BoardIn& in, BoardOut& out);

 private:
  Show show() const;
  Wish wish() const;
  void report(uint32_t now);
  bool pi_heard() const { return heard_ && now_ - heard_at_ <= cfg_.pi_timeout; }

  const FaceCfg cfg_;
  Face face_;
  Neck neck_;
  Brows brows_;
  CommandReader reader_;
  Command cmd_;
  Status status_;
  uint32_t now_ = 0, heard_at_ = 0, drew_at_ = 0, said_at_ = 0;
  bool started_ = false, heard_ = false;
  bool ears_ = false;  // the last command's. They open when he's called
  bool updating_;       // the Pi's latest wish, which outlasts the Pi
  uint32_t updating_ms_;
};

}  // namespace head
