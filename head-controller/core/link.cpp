#include "link.hpp"

namespace head {
namespace {

uint16_t crc16(const uint8_t* p, size_t n) {
  uint16_t c = 0xFFFF;
  while (n--) {
    c = static_cast<uint16_t>(c ^ (*p++ << 8));
    for (int i = 0; i < 8; i++) c = static_cast<uint16_t>((c << 1) ^ (c & 0x8000 ? 0x1021 : 0));
  }
  return c;
}

size_t encode_packet(const uint8_t* payload, size_t n, uint8_t* out) {
  const uint16_t crc = crc16(payload, n);
  size_t code_at = 0, w = 1;
  uint8_t run = 1;
  for (size_t i = 0; i < n + 2; i++) {
    const uint8_t b = i < n ? payload[i] : static_cast<uint8_t>(i == n ? crc : crc >> 8);
    if (b) {
      out[w++] = b;
      run++;
    } else {
      out[code_at] = run;
      code_at = w++;
      run = 1;
    }
  }
  out[code_at] = run;
  out[w++] = 0;
  return w;
}

// Fields one after another, so that neither side counts bytes by hand.
struct Writer {
  uint8_t* p;
  void u8(uint32_t x) { *p++ = static_cast<uint8_t>(x); }
  void u16(uint32_t x) { u8(x); u8(x >> 8); }
  void u32(uint32_t x) { u16(x); u16(x >> 16); }
};
struct Fields {
  const uint8_t* p;
  uint8_t u8() { return *p++; }
  uint16_t u16() { const uint8_t low = u8(); return static_cast<uint16_t>(low | u8() << 8); }
};

}  // namespace

size_t encode_status(const Status& s, uint8_t* out) {
  uint8_t d[kStatusSize];
  Writer w{d};
  w.u8(kMsgStatus);
  w.u8(kLinkVersion);
  w.u16(s.seq);
  w.u32(s.uptime);
  w.u8(s.state);
  w.u8(s.event);
  w.u16(s.causes);
  for (uint8_t x : s.joint) w.u8(x);
  for (int16_t x : s.angle) w.u16(static_cast<uint16_t>(x));
  for (int16_t x : s.current) w.u16(static_cast<uint16_t>(x));
  for (uint8_t x : s.temperature) w.u8(x);
  for (uint8_t x : s.disturbed) w.u8(x);
  w.u8((s.clipped ? 1u : 0u) | (s.dimmed ? 2u : 0u));
  w.u8(static_cast<uint8_t>(s.showing));
  w.u8(s.signs);
  w.u16(s.supply);
  w.u16(s.last_command);
  w.u16(s.rejected);
  w.u16(s.bus_errors);
  return encode_packet(d, sizeof d, out);
}

bool CommandReader::push(uint8_t byte, Command& out) {
  if (byte) {
    if (n_ < sizeof buf_) buf_[n_++] = byte;
    else overflow_ = true;
    return false;
  }
  const size_t n = n_;
  const bool bad = overflow_;
  n_ = 0;
  overflow_ = false;
  if (n == 0 && !bad) return false;  // stray delimiter

  // COBS decode
  uint8_t d[kMaxPacket];
  size_t w = 0, i = 0;
  bool ok = !bad;
  while (ok && i < n) {
    const uint8_t code = buf_[i++];
    if (i + code - 1 > n) { ok = false; break; }
    for (uint8_t k = 1; k < code; k++) d[w++] = buf_[i++];
    if (i < n) d[w++] = 0;
  }
  ok = ok && w == kCommandSize + 2 && d[0] == kMsgCommand && d[1] == kLinkVersion;
  ok = ok && crc16(d, kCommandSize) == (d[kCommandSize] | (d[kCommandSize + 1] << 8));
  ok = ok && d[21] <= static_cast<uint8_t>(Show::Updating);  // a pattern this board doesn't have
  if (!ok) { rejected++; return false; }

  Fields f{d + 2};
  out.seq = f.u16();
  const uint8_t flags = f.u8();
  out.hold = flags & 1;
  out.rest = flags & 2;
  out.signs = f.u8();
  out.ack = f.u8();
  for (int16_t& x : out.angle) x = static_cast<int16_t>(f.u16());
  for (uint16_t& x : out.speed) x = f.u16();
  for (int8_t& x : out.brow) x = static_cast<int8_t>(f.u8());
  out.show = static_cast<Show>(f.u8());
  for (Rgb& x : out.lights) { x.r = f.u8(); x.g = f.u8(); x.b = f.u8(); }
  return true;
}

}  // namespace head
