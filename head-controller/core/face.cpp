#include "face.hpp"

namespace head {
namespace {

int32_t light(const Rgb& x) { return x.r + x.g + x.b; }
int32_t light(const Rgb* p, int n) {
  int32_t sum = 0;
  while (n--) sum += light(*p++);
  return sum;
}
void scale(Rgb* p, int n, int32_t to, int32_t from) {  // rounds down, so never past `to`
  for (; n--; p++) {
    p->r = static_cast<uint8_t>(p->r * to / from);
    p->g = static_cast<uint8_t>(p->g * to / from);
    p->b = static_cast<uint8_t>(p->b * to / from);
  }
}
uint8_t strongest(const Rgb& x) {
  const uint8_t m = x.r > x.g ? x.r : x.g;
  return m > x.b ? m : x.b;
}
// White is for stills. Paler than this and it could be mistaken for one.
void tint(Rgb& x) {
  uint8_t& weakest = x.b <= x.r && x.b <= x.g ? x.b : x.r <= x.g ? x.r : x.g;
  const uint8_t most = strongest(x) / 2;
  if (weakest > most) weakest = most;
}

constexpr int kRing[2] = {kLeftEye, kRightEye};
constexpr uint8_t kStill[2] = {kStillLeft, kStillRight};
constexpr int32_t kRounding = kEye * 3;  // the most that scaling one ring can lose

}  // namespace

// Keep to the rules for an eye that's watching: not white, and not dark for longer than a blink.
void Face::open_eye(int eye, Rgb* ring) {
  const uint32_t dark_costs = cfg_.draw_every * cfg_.blink_earn;
  for (int i = 0; i < kEye; i++) tint(ring[i]);
  const int32_t sum = light(ring, kEye);
  if (sum >= least()) {
    blink_[eye] += cfg_.draw_every;
    if (blink_[eye] > cfg_.blink * cfg_.blink_earn) blink_[eye] = cfg_.blink * cfg_.blink_earn;
    return;
  }
  if (blink_[eye] >= dark_costs) {
    blink_[eye] -= dark_costs;
    return;
  }
  // Too dark for too long. Brighten it in its own colours, as far as its brightest light allows.
  if (sum > 0) {
    uint8_t top = 0;
    for (int i = 0; i < kEye; i++) if (strongest(ring[i]) > top) top = strongest(ring[i]);
    const int32_t want = least() + kRounding;
    if (want * top <= 255 * sum) scale(ring, kEye, want, sum);
    else scale(ring, kEye, 255, top);
  }
  if (light(ring, kEye) >= least()) return;
  for (int i = 0; i < kEye; i++) if (light(ring[i]) < light(cfg_.gold)) ring[i] = cfg_.gold;
}

// Fit the Pi's part of the picture into `room`, leaving each open eye its least light.
void Face::dim(int32_t room, const bool open[2], Rgb out[kLights]) {
  Rgb* mouth = out + kMouth + 1;  // its end lights are a sign, not picture
  const int n = kEye - 2;
  int32_t keep[2] = {}, sum[2] = {}, rest = light(mouth, n);
  for (int e = 0; e < 2; e++) {
    if (!open[e]) continue;
    sum[e] = light(out + kRing[e], kEye);
    keep[e] = sum[e] < least() + kRounding ? sum[e] : least() + kRounding;
    room -= keep[e];
    rest += sum[e] - keep[e];
  }
  dimmed = rest > room;
  if (!dimmed) return;
  for (int e = 0; e < 2; e++)
    if (sum[e] > keep[e]) scale(out + kRing[e], kEye, keep[e] + (sum[e] - keep[e]) * room / rest, sum[e]);
  scale(mouth, n, room, rest);
}

// From "the top, then clockwise" to the order that the ring is wired in.
void Face::fit(const RingCfg& how, Rgb* ring) {
  Rgb drawn[kEye];
  for (int i = 0; i < kEye; i++) drawn[i] = ring[i];
  for (int i = 0; i < kEye; i++) ring[i] = drawn[(how.first + (how.clockwise ? i : kEye - i)) % kEye];
}

void Face::draw(uint32_t now, Show show, const Command& c, uint32_t updating_ms, Rgb out[kLights]) {
  for (int i = 0; i < kLights; i++) out[i] = {};
  const uint8_t asked = show == Show::Picture ? c.signs : 0;
  bool open[2] = {};
  signs = 0;

  for (int e = 0; e < 2; e++) {
    if ((asked & kStill[e]) && !(asked_ & kStill[e])) { still_[e] = true; still_since_[e] = now; }
    if (!(asked & kStill[e]) && now - still_since_[e] >= cfg_.still_least) still_[e] = false;
  }
  asked_ = asked;
  const uint8_t white = still_[0] && still_[1] ? cfg_.still_both : cfg_.still;
  for (int e = 0; e < 2; e++) {
    Rgb* ring = out + kRing[e];
    if (!(asked & kEyes)) blink_[e] = 0;  // so that an eye always opens lit
    if (still_[e]) {
      for (int i = 0; i < kEye; i++) ring[i] = {white, white, white};
      signs |= asked & kStill[e];
    } else if (asked & kEyes) {
      open[e] = true;
      for (int i = 0; i < kEye; i++) ring[i] = c.lights[kRing[e] + i];
      open_eye(e, ring);
    }
  }
  signs |= asked & kEyes;

  if (show == Show::Picture) {
    for (int i = 1; i < kEye - 1; i++) out[kMouth + i] = c.lights[kMouth + i];
    if (asked & kEars) {
      out[kMouth] = out[kMouth + kEye - 1] = cfg_.listening;
      signs |= kEars;
    }
    int32_t taken = light(out[kMouth]) + light(out[kMouth + kEye - 1]);
    for (int e = 0; e < 2; e++) if (still_[e]) taken += light(out + kRing[e], kEye);
    dim(cfg_.most_light - taken, open, out);
  } else {
    dimmed = false;
    int at = 3;  // the middle, or as near as eight lights allow
    if (show == Show::Updating) {
      const int32_t half = static_cast<int32_t>(cfg_.sweep / 2);
      const int32_t t = static_cast<int32_t>(updating_ms % cfg_.sweep);
      at = (t < half ? t : 2 * half - 1 - t) * kEye / half;
    }
    out[kMouth + at] = show == Show::Updating ? cfg_.updating : cfg_.own;
  }
  fit(cfg_.right_eye, out + kRightEye);
  fit(cfg_.left_eye, out + kLeftEye);
}

}  // namespace head
