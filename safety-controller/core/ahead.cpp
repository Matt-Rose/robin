#include "ahead.hpp"

#include <cmath>

#include "view.hpp"

namespace sc {
namespace {
constexpr float kHalfZone = 0.0491f;  // of its height, for each mm away
constexpr float kRug = 20;            // mm. An echo from no higher than this is the floor's
}

// Each sensor looks only up or only down from its own height. So its steepest zone that isn't blocked by the bumper leaves the
// heights that matter first, and from there on the sensor sees all the way to that end of them.
Ahead describe(const Config& cfg, int sensor, const uint16_t* mm, const Memory& memory) {
  const DepthCfg& c = cfg.depth[sensor];
  const View view(c);
  float slope[8];
  for (int i = 0; i < 8; i++) slope[i] = View::slope(i);

  Ahead out{};
  for (int col = 0; col < 8; col++) {
    Ahead::Column& it = out.column[col];
    it.open = true;
    // Close to, a table's top passes out of view above, and a thin one can fall between two rows of zones.
    it.to = fminf(cfg.tell_within, memory.first_along(c.x, c.y, slope[col] * view.cp, cfg.remember_same, kHalfZone));
    float from = cfg.tell_within, floor_to = 0;  // how far ahead it has seen the floor
    for (int row = 7; row >= 0; row--) {         // from the nearest floor outwards
      const uint16_t raw = mm[c.zone(row, col)];
      if (raw == kUnsure) { it.open = false; continue; }
      const float ux = view.ahead(slope[row]), uz = view.up(slope[row]);
      const float d = raw, x = c.x + d * ux, z = c.z + d * uz;
      if (raw > 0 && is_own_bumper(cfg, x, z)) continue;
      from = fminf(from, c.x + ((uz > 0 ? cfg.obstacle_high : cfg.obstacle_low) - c.z) / uz * ux);
      if (uz < 0 && (raw == 0 || z < -cfg.edge_depth)) {  // it should have met the floor: it's lower there, or can't be seen
        it.to = fminf(it.to, floor_to);
        // No echo at all may also be something dark, nearer than that.
        if (raw == 0 && c.x - c.z / uz * ux < cfg.tell_within) it.open = false;
        continue;
      }
      if (raw == 0) continue;  // looking up, nothing may be all there is
      if (z <= kRug) { floor_to = fmaxf(floor_to, x); continue; }
      // The thing may be anywhere in its zone, so one that's just out of the heights that matter could reach into them.
      const float half = kHalfZone * d * (1 + uz * uz / (ux * ux));
      if (z + half <= cfg.obstacle_low || z - half >= cfg.obstacle_high) continue;
      it.to = fminf(it.to, x);
      if (z <= cfg.obstacle_low || z >= cfg.obstacle_high) continue;
      if (!it.thing || x < it.x) {
        it.thing = true;
        it.x = x;
        it.y = c.y + d * slope[col];
        it.z = z;
      }
    }
    if (from >= it.to) it.open = false;
    if (it.open) out.from = fmaxf(out.from, from);
    it.to_y = c.y + (it.to - c.x) * slope[col] * view.cp;  // along the level
  }
  return out;
}

}  // namespace sc
