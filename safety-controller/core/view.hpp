// Where each zone of a depth sensor looks. The sensor reports distance along its own axis, not along each zone's ray (ST calls
// it perpendicular distance). So a zone's point is d * (1, tan az, tan el), turned by the sensor's pitch.
#pragma once
#include <cmath>

#include "config.hpp"

namespace sc {

constexpr float kPi = 3.14159265f;
constexpr float kFar = 4000.0f;  // mm. Further than he looks: nothing is in the way
constexpr float kZoneAngle = 5.625f * kPi / 180;

struct View {
  explicit View(const DepthCfg& c) : cfg(c), sp(sinf(c.pitch_deg * kPi / 180)), cp(cosf(c.pitch_deg * kPi / 180)) {}
  // Up from the middle of the view for a row, and to his left for a column, for each mm of reported distance. Pitch aside.
  static float slope(int row_or_column) { return tanf((3.5f - static_cast<float>(row_or_column)) * 5.625f * kPi / 180); }
  // Along the floor and up from it, for each mm of reported distance, in a row with this slope.
  float ahead(float slope) const { return cp - slope * sp; }
  float up(float slope) const { return sp + slope * cp; }

  const DepthCfg& cfg;
  const float sp, cp;
};

// An echo from here is from his own bumper, with a little to spare.
inline bool is_own_bumper(const Config& cfg, float x, float z) { return x < cfg.bumper_front + 15 && z < 75 && z > 0; }

}  // namespace sc
