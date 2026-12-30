// Remembers obstacles that have left the depth sensors' view, and carries them along as the wheels turn.
// It can only slow him. It never causes a stop, and he may always back straight away.
// Why, and what it costs: forward-depth.md. The rules' numbers are in config.hpp, "Remembered obstacles".
#pragma once
#include "config.hpp"

namespace sc {

class Memory {
 public:
  static constexpr int kPoints = 32;
  struct Point { float x, y, z; };  // robot's frame, mm
  struct Room {
    float mm;      // how far the faster wheel may go before the bumper meets something remembered
    bool in_view;  // a depth sensor's latest picture still shows it
  };

  explicit Memory(const Config& cfg) : cfg_(cfg) {}
  void carry(float left, float right);  // mm that each wheel has rolled since the last call
  // One new picture. mm: as the sensor gave it, kUnsure included. at, obstacle: where each zone's point is, and whether it's one.
  void look(int sensor, const uint16_t* mm, const Point* at, const bool* obstacle);
  void add(int sensor, const Point& at);
  Room room(float v, float w) const;  // along the path of this speed and turn, mm/s at the rim
  int count() const;
  // How far ahead the nearest one is that's within `beside` mm of this line, and `widens` more for each mm along it. kFar: none.
  float first_along(float x, float y, float slope, float beside, float widens) const;

 private:
  struct Seen {
    bool used;
    Point at;
    float travelled;  // since it was last seen
    uint8_t gone[kDepth];  // pictures running, from each sensor, that saw past it
    uint8_t view;     // one bit for each sensor whose latest picture shows it
  };
  void forget_seen_past(int sensor, const uint16_t* mm, const bool* obstacle);

  const Config& cfg_;
  Seen seen_[kPoints] = {};
};

}  // namespace sc
