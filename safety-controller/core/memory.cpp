#include "memory.hpp"

#include <cmath>

namespace sc {
namespace {
constexpr float kPi = 3.14159265f;
constexpr float kFar = 4000.0f;
}  // namespace

void Memory::carry(float left, float right) {
  const float along = (left + right) / 2, turn = (right - left) / cfg_.track;
  if (left == 0 && right == 0) return;
  const float c = cosf(turn), s = sinf(turn);
  for (Seen& o : seen_) {
    if (!o.used) continue;
    const float x = o.at.x - along, y = o.at.y;
    o.at.x = x * c + y * s;
    o.at.y = y * c - x * s;
    o.travelled += (fabsf(left) + fabsf(right)) / 2;
    if (o.at.x < 0 || o.travelled > cfg_.forget_after) o.used = false;
  }
}

void Memory::look(int sensor, const uint16_t* mm, const Point* at, const bool* obstacle) {
  const uint8_t bit = static_cast<uint8_t>(1u << sensor);
  for (Seen& o : seen_) o.view = static_cast<uint8_t>(o.view & ~bit);
  forget_seen_past(sensor, mm, obstacle);
  for (int i = 0; i < kZones; i++)
    if (obstacle[i]) add(sensor, at[i]);
}

// Keeps the nearest few. Each zone's point is its own, so that a wide thing stays wide.
void Memory::add(int sensor, const Point& at) {
  if (at.x < cfg_.bumper_front || at.x > cfg_.bumper_front + cfg_.remember_within) return;
  const uint8_t bit = static_cast<uint8_t>(1u << sensor);
  Seen* spare = nullptr;
  Seen* furthest = nullptr;
  for (Seen& o : seen_) {
    if (!o.used) { spare = &o; continue; }
    if (furthest == nullptr || o.at.x > furthest->at.x) furthest = &o;
    const float dx = o.at.x - at.x, dy = o.at.y - at.y;
    if (dx * dx + dy * dy > cfg_.remember_same * cfg_.remember_same) continue;
    if (fabsf(dy) > cfg_.remember_margin) continue;  // or a thing's end moves in by more than the margin allows for
    if (at.x < o.at.x) o.at = at;  // the nearer one, or a wide thing shrinks as it leaves the view
    o.travelled = 0;
    o.gone[sensor] = 0;
    o.view = static_cast<uint8_t>(o.view | bit);
    return;
  }
  if (spare == nullptr && furthest != nullptr && furthest->at.x > at.x) spare = furthest;
  if (spare != nullptr) *spare = {true, at, 0, {}, bit};
}

// Forgets what this picture looks at again, because it's about to be put back where it is now, and what it looks
// straight past. At the edges of the view it can't be sure of that, so it doesn't.
void Memory::forget_seen_past(int sensor, const uint16_t* mm, const bool* obstacle) {
  const DepthCfg& c = cfg_.depth[sensor];
  const float sp = sinf(c.pitch_deg * kPi / 180), cp = cosf(c.pitch_deg * kPi / 180);
  const float step = 5.625f * kPi / 180;
  // The edges of the two views together: where theirs meet, one sensor takes over from the other.
  const int top = c.pitch_deg > 0 ? 1 : 0, bottom = c.pitch_deg < 0 ? 6 : 7;
  for (Seen& o : seen_) {
    if (!o.used) continue;
    const float ahead = o.at.x - c.x, left = o.at.y - c.y, up = o.at.z - c.z;
    const float d = ahead * cp + up * sp;
    if (d < 20) continue;
    const int col = static_cast<int>(lroundf(3.5f - atanf(left / d) / step));
    const int row = static_cast<int>(lroundf(3.5f - atanf((up * cp - ahead * sp) / d) / step));
    if (col < 1 || col > 6 || row < top || row > bottom) continue;
    const int i = c.zone(row, col);
    const float beyond = mm[i] == 0 ? kFar : mm[i] - d;  // how far past it this zone sees
    if (obstacle[i] && fabsf(beyond) < cfg_.remember_same) { o.used = false; continue; }
    // Less than that beyond it may be a wall that it stands against, so it's kept.
    bool past = beyond >= cfg_.remember_gone;
    // Not if something here, or in the next zone, where a thin one may have moved, is as near or can't be trusted:
    // it may be shiny or dark, and still there.
    for (int r = row > 0 ? row - 1 : 0; r <= row + 1 && r < 8; r++)
      for (int k = col - 1; k <= col + 1; k++) {
        const int n = c.zone(r, k);
        if (mm[n] == kUnsure || (obstacle[n] && mm[n] < d + cfg_.remember_gone)) past = false;
      }
    uint8_t& gone = o.gone[sensor];
    gone = past ? static_cast<uint8_t>(gone + 1) : uint8_t{0};
    if (gone >= cfg_.remember_looks) o.used = false;
  }
}

Memory::Room Memory::room(float v, float w) const {
  Room room{kFar, false};
  const float fastest = fabsf(v) + fabsf(w);
  if (fastest <= 0 || count() == 0) return room;
  if (v < 0 && w > -0.001f && w < 0.001f) return room;  // straight back, whatever it remembers

  constexpr float kStep = 10;
  constexpr int kSteps = 24;  // further than the room needed to stop from full speed
  const float back = cfg_.bumper_front - cfg_.bumper_thick, half = cfg_.bumper_half_width + cfg_.remember_margin;
  struct { float c, s, x, y; } at[kSteps + 1];  // where each step would put him
  for (int i = 1; i <= kSteps; i++) {
    const float s = kStep * static_cast<float>(i), along = v / fastest * s, turn = 2 * w / fastest * s / cfg_.track;
    const bool bends = fabsf(turn) > 1e-4f;
    at[i] = {cosf(turn), sinf(turn), 0, 0};
    at[i].x = bends ? along * at[i].s / turn : along;
    at[i].y = bends ? along * (1 - at[i].c) / turn : 0;
  }
  for (const Seen& o : seen_) {
    if (!o.used) continue;
    float was = o.at.x;
    bool inside = o.at.x > back && o.at.x < cfg_.bumper_front && fabsf(o.at.y) < half;
    for (int i = 1; i <= kSteps; i++) {
      const float s = kStep * static_cast<float>(i);
      if (s - kStep > room.mm) break;
      const float dx = o.at.x - at[i].x, dy = o.at.y - at[i].y;
      const float x = dx * at[i].c + dy * at[i].s, y = dy * at[i].c - dx * at[i].s;
      const bool in = x > back && x < cfg_.bumper_front && fabsf(y) < half;
      const bool deeper = inside && x < was;  // already touching, and this pushes
      if (deeper || (in && !inside)) {
        const float mm = deeper ? 0 : s - kStep;
        // Of two just as near, the one he can see: the Pi needn't back away to look again.
        if (mm < room.mm || (o.view != 0 && !room.in_view)) room = {mm, o.view != 0};
        break;
      }
      inside = in;
      was = x;
    }
  }
  return room;
}

float Memory::first_along(float x, float y, float slope, float beside, float widens) const {
  float first = kFar;
  for (const Seen& o : seen_)
    if (o.used && fabsf(o.at.y - y - (o.at.x - x) * slope) <= beside + widens * (o.at.x - x)) first = fminf(first, o.at.x);
  return first;
}

int Memory::count() const {
  int n = 0;
  for (const Seen& o : seen_) n += o.used;
  return n;
}

}  // namespace sc
