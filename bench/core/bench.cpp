#include "bench.hpp"

#include <cstring>

namespace bench {
namespace {
class Writer {
 public:
  void u8(uint32_t v) { p_[n_++] = static_cast<uint8_t>(v); }
  void u16(uint32_t v) { u8(v & 0xFF); u8(v >> 8 & 0xFF); }
  void u32(uint32_t v) { u16(v & 0xFFFF); u16(v >> 16); }
  size_t send(uint8_t* out) const { return sc::encode_packet(p_, n_, out); }

 private:
  uint8_t p_[sc::kMaxPayload];
  size_t n_ = 0;
};
}  // namespace

void Bench::tick(uint32_t now, bool button, uint32_t volts_mv, const uint8_t* rx, size_t n) {
  const uint32_t dt = first_ ? 0 : now - last_;
  last_ = now;
  first_ = false;

  if (quiet_ <= kQuiet) quiet_ += dt;
  for (size_t i = 0; i < n; i++)
    if (push(rx[i])) { heard_ = true; quiet_ = 0; }

  // Only a new press counts: a button that's stuck, or held from before, gives nothing.
  steady_ = button == raw_ ? steady_ + dt : 0;
  raw_ = button;
  bool pressed_now = false;
  if (steady_ >= kDebounce && raw_ != pressed_) {
    pressed_ = raw_;
    pressed_now = pressed_;
  }

  if (!up()) {
    needs_off_ = true;
    permitted_ = false;
    power_ = false;
    return;
  }
  if (cmd_.batch != batch_) {
    batch_ = cmd_.batch;
    permitted_ = false;
    pressed_now = false;
  }
  if (pressed_now && !permitted_ && batch_ != 0) {
    permitted_ = true;
    used_ = 0;
  }
  if (permitted_ && (used_ += dt) > kBatch) {
    permitted_ = false;
    needs_off_ = true;
  }

  const bool known = cmd_.profile < kProfileCount;
  const bool allowed = known && (!kProfiles[cmd_.profile].needs_press || permitted_);
  if (!cmd_.power) needs_off_ = false;
  over_for_ = known && volts_mv > kProfiles[cmd_.profile].trip_mv ? over_for_ + dt : 0;
  if (over_for_ > kOverFor) needs_off_ = over_ = true;
  if (cmd_.power && !allowed) needs_off_ = true;  // nothing comes on by itself, later, because of a press
  power_ = cmd_.power && allowed && !needs_off_;
  if (power_) over_ = false;
}

bool Bench::push(uint8_t byte) {
  if (byte != 0) {
    if (n_ < sizeof buf_) buf_[n_++] = byte;
    else overflow_ = true;
    return false;
  }
  const size_t n = n_;
  const bool whole = !overflow_ && n > 0;
  n_ = 0;
  overflow_ = false;
  if (!whole) return false;
  uint8_t d[sizeof buf_];
  size_t out = 0;
  for (size_t i = 0; i < n;) {
    const size_t end = i + buf_[i];
    if (end > n) return false;
    for (i++; i < end; i++) d[out++] = buf_[i];
    if (end < n) d[out++] = 0;
  }
  if (out != 10 || sc::crc16(d, 8) != (d[8] | d[9] << 8)) return false;
  if (d[0] != kCommand || d[1] != kVersion) return false;
  Command c;
  c.seq = static_cast<uint16_t>(d[2] | d[3] << 8);
  if (heard_ && c.seq == cmd_.seq) return false;  // a repeat is not news
  c.profile = d[4];
  c.power = d[5] & 1;
  c.record = d[5] & 2;
  c.batch = d[6];
  c.outputs = d[7];
  // Changing what's on the bench needs the power off, and seen to be off, first.
  if (c.profile != cmd_.profile && power_) needs_off_ = true;
  cmd_ = c;
  return true;
}

size_t Bench::state(uint32_t now_us, uint16_t dropped, uint8_t* out) const {
  Writer w;
  w.u8(kState);
  w.u8(kVersion);
  w.u16(cmd_.seq);
  w.u8((up() ? kLinkUp : 0) | (power_ ? kPower : 0) | (permitted_ ? kPermitted : 0) | (pressed_ ? kButton : 0) |
       (needs_off_ ? kNeedsOff : 0) | (over_ ? kOver : 0));
  w.u8(cmd_.profile);
  w.u8(batch_);
  w.u8(outputs());
  w.u16(dropped);
  w.u32(now_us);
  return w.send(out);
}

size_t Bench::profile(int i, uint8_t* out) {
  const Profile& p = kProfiles[i];
  Writer w;
  w.u8(kProfile);
  w.u8(kVersion);
  w.u8(static_cast<uint32_t>(i));
  w.u8(kProfileCount);
  w.u16(p.max_mv);
  w.u16(p.max_ma);
  w.u16(p.trip_mv);
  w.u8(p.needs_press);
  for (const char* c = p.name; *c; c++) w.u8(static_cast<uint8_t>(*c));
  return w.send(out);
}

size_t samples(uint32_t first_us, const uint16_t (*at)[kChannels], int n, uint8_t* out) {
  Writer w;
  w.u8(kSamples);
  w.u8(static_cast<uint32_t>(n));
  w.u32(first_us);
  for (int i = 0; i < n; i++)
    for (int c = 0; c < kChannels; c++) w.u16(at[i][c]);
  return w.send(out);
}

size_t events(const Event* e, int n, uint8_t* out) {
  Writer w;
  w.u8(kEvents);
  w.u8(static_cast<uint32_t>(n));
  for (int i = 0; i < n; i++) {
    w.u32(e[i].us);
    w.u8(e[i].kind);
    w.u8(e[i].value);
  }
  return w.send(out);
}

}  // namespace bench
