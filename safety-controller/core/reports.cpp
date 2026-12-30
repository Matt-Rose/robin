// What the controller tells the Pi. Nothing here decides anything.
#include <cmath>
#include <initializer_list>

#include "controller.hpp"

namespace sc {

// For a person to check which sensor is which, and which way up. Nothing here acts on it. Each row goes out twice: as the
// sensor gave it, and as look_ahead() and the memory use it, turned the way that config.hpp says.
size_t Controller::write_depth_row(const Inputs& in, uint8_t* out) {
  if (next_row_ > 7) {
    // An old one would look like news, if its sensor had died since.
    const auto has_news = [&](int i) { return unshown_[i] && depth_age_[i] <= cfg_.depth_timeout; };
    int s = 1 - showing_from_;  // in turn, if both have a new one
    if (!has_news(s)) s = showing_from_;
    if (!has_news(s)) return 0;
    unshown_[s] = false;
    showing_ = in.depth[s];
    showing_from_ = s;
    next_row_ = 0;
  }
  uint8_t p[5 + 2 * 8 * 2] = {kMsgDepthRow, kLinkVersion, static_cast<uint8_t>(kDepthPart + showing_from_), showing_.count, static_cast<uint8_t>(next_row_)};
  for (int col = 0; col < 8; col++) {
    const uint16_t given = showing_.mm[next_row_ * 8 + col], used = showing_.mm[cfg_.depth[showing_from_].zone(next_row_, col)];
    uint8_t* at = p + 5 + 2 * col;
    at[0] = static_cast<uint8_t>(given);
    at[1] = static_cast<uint8_t>(given >> 8);
    at[16] = static_cast<uint8_t>(used);
    at[17] = static_cast<uint8_t>(used >> 8);
  }
  next_row_++;
  return encode_packet(p, sizeof p, out);
}

// One message for each new picture, if there's a moment for it before the next one comes. Never in a tick that has just taken
// a picture in, which is the longest kind.
size_t Controller::write_ahead(const Inputs& in, uint8_t* out) {
  int s = -1;
  for (int i = 0; i < kDepth; i++) {
    if (depth_age_[i] == 0) return 0;
    if (depth_age_[i] > cfg_.depth_every) untold_[i] = false;  // too late to be news
    if (untold_[i] && (s < 0 || depth_age_[i] > depth_age_[s])) s = i;
  }
  if (s < 0) return 0;
  untold_[s] = false;
  const Ahead a = describe(cfg_, s, in.depth[s].mm, memory_);
  uint8_t p[kMaxPayload];
  size_t n = 0;
  const auto u8 = [&](uint32_t v) { p[n++] = v & 0xFF; };
  const auto s16 = [&](float v) { const auto i = static_cast<uint16_t>(static_cast<int16_t>(lroundf(v))); u8(i); u8(i >> 8u); };
  u8(kMsgAhead);
  u8(kLinkVersion);
  u8(static_cast<uint8_t>(kDepthPart + s));
  u8(in.depth[s].count);
  const uint32_t when = in.now_ms - depth_age_[s];
  for (int i = 0; i < 4; i++) u8(when >> 8 * i);
  s16(cfg_.depth[s].x);
  s16(cfg_.depth[s].y);
  s16(a.from);
  for (const Ahead::Column& c : a.column) {  // no obstacle is 0 high, and nothing is open as far as 0, so those mean none
    for (const float v : {c.x, c.y, c.z}) s16(c.thing ? v : 0);
    for (const float v : {c.to, c.to_y}) s16(c.open ? v : 0);
  }
  static_assert(14 + 8 * 10 <= kMaxPayload, "it fits");
  return encode_packet(p, n, out);
}

size_t Controller::write_status(uint32_t now, uint8_t* out) {
  uint8_t p[kMaxPayload];
  size_t n = 0;
  const auto u8 = [&](uint32_t v) { p[n++] = v & 0xFF; };
  const auto u16 = [&](uint32_t v) { u8(v); u8(v >> 8); };
  const auto u32 = [&](uint32_t v) { u16(v); u16(v >> 16); };
  const auto s16 = [&](float v) { u16(static_cast<uint16_t>(static_cast<int16_t>(fmaxf(-32000, fminf(v, 32000))))); };
  u8(kMsgStatus);
  u8(kLinkVersion);
  u16(status_seq_++);
  u32(now);
  u8(static_cast<uint8_t>(state_));
  u8(state_ == State::Stopped ? stop_id_ : 0);
  u32(hazards_);
  u32(causes_);
  u32(tolerated_);
  u8(limits_ | (edge_ahead_ ? 0x80 : 0));
  u16(cmd_.seq);
  u16(reader_.rejected);
  s16(left_);
  s16(right_);
  s16(motor_[0].speed);
  s16(motor_[1].speed);
  u32(static_cast<uint32_t>(motor_[0].odometer));
  u32(static_cast<uint32_t>(motor_[1].odometer));
  u8(motor_[0].last.error);
  u8(motor_[1].last.error);
  s16(fminf(clearance_[0], clearance_[1]));
  for (int i = 0; i < kFloor; i++) u16(floor_mm_[i]);
  u8(static_cast<uint8_t>(battery_));
  u16(static_cast<uint32_t>(battery_mv_));
  s16(battery_ma_);
  u16(relay_.mv());
  u16(relay_.took());
  u8(bad_releases_);
  u32(faults_ | (state_ == State::Stopped ? blamed_ : 0));
  for (uint8_t m : misses_) u8(m);
  u8(boot_);
  for (const Motor& m : motor_) s16(m.amps * 1000);
  static_assert(95 <= kMaxPayload, "the status fits");
  return encode_packet(p, n, out);
}

}  // namespace sc
