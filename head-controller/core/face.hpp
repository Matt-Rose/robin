// The 24 lights. The Pi draws the picture. This keeps it within the power limit, and makes sure that people
// can see when he's listening or watching, whatever the picture is (README.md, "Signs").
#pragma once
#include "link.hpp"

namespace head {

class Face {
 public:
  explicit Face(const FaceCfg& cfg = {}) : cfg_(cfg) {}

  // Call every cfg.draw_every ms, and send `out` to the lights, in the chain's order. In the Pi's picture each
  // ring starts at the top and goes clockwise, seen from in front, however it's fitted. Afterwards `signs` says which of the
  // signs asked for are showing, and `dimmed` whether the picture had to be.
  void draw(uint32_t now, Show show, const Command& c, uint32_t updating_ms, Rgb out[kLights]);
  uint8_t signs = 0;
  bool dimmed = false;

 private:
  int32_t least() const { return kEye * (cfg_.gold.r + cfg_.gold.g + cfg_.gold.b); }
  void open_eye(int eye, Rgb* ring);
  void dim(int32_t room, const bool open[2], Rgb out[kLights]);
  static void fit(const RingCfg& how, Rgb* ring);

  const FaceCfg cfg_;
  uint8_t asked_ = 0;                // last time
  bool still_[2] = {};               // left, right: this ring is white
  uint32_t still_since_[2] = {};
  uint32_t blink_[2] = {};           // light saved up for being dark, in ms of light
};

}  // namespace head
