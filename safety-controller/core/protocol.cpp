#include "protocol.hpp"

namespace sc {

uint8_t crc8_maxim(const uint8_t* p, size_t n) {
  uint8_t c = 0;
  while (n--) {
    c ^= *p++;
    for (int i = 0; i < 8; i++) c = (c & 1) ? (c >> 1) ^ 0x8C : c >> 1;
  }
  return c;
}

static void motor_drive(uint8_t* f, uint8_t id, int16_t rpm, uint8_t brake) {
  const uint16_t u = static_cast<uint16_t>(rpm);
  f[0] = id;
  f[1] = 0x64;
  f[2] = static_cast<uint8_t>(u >> 8);
  f[3] = static_cast<uint8_t>(u);
  f[4] = f[5] = 0;
  f[6] = 0;  // the motor's own ramp stays at its fastest; Controller does the ramping
  f[7] = brake;
  f[8] = 0;
  f[9] = crc8_maxim(f, 9);
}
void motor_speed(uint8_t* f, uint8_t id, int16_t rpm) { motor_drive(f, id, rpm, 0); }
void motor_brake(uint8_t* f, uint8_t id) { motor_drive(f, id, 0, 0xFF); }

bool parse_motor(const uint8_t* f, MotorReply& r) {
  if (crc8_maxim(f, 9) != f[9]) return false;
  r.id = f[0];
  r.mode = f[1];
  r.amps = static_cast<float>(static_cast<int16_t>((f[2] << 8) | f[3])) * 8 / 32767;  // the maker gives this scale for commands
  r.rpm = static_cast<int16_t>((f[4] << 8) | f[5]);
  r.position = static_cast<uint16_t>((f[6] << 8) | f[7]);
  r.error = f[8];
  return true;
}

uint16_t crc16(const uint8_t* p, size_t n) {
  uint16_t c = 0xFFFF;
  while (n--) {
    c = static_cast<uint16_t>(c ^ (*p++ << 8));
    for (int i = 0; i < 8; i++) c = static_cast<uint16_t>((c << 1) ^ (c & 0x8000 ? 0x1021 : 0));
  }
  return c;
}

size_t encode_packet(const uint8_t* payload, size_t n, uint8_t* out) {
  if (n > kMaxPayload) return 0;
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
  // type, version, seq(2), flags, ack, left(2), right(2), health, crc(2)
  ok = ok && w == 13 && d[0] == kMsgCommand && d[1] == kLinkVersion &&
       crc16(d, 11) == (d[11] | (d[12] << 8));
  if (!ok) { rejected++; return false; }
  out.seq = static_cast<uint16_t>(d[2] | (d[3] << 8));
  out.enable = d[4] & 1;
  out.overrule = d[4] & 2;
  out.show_depth = d[4] & 4;
  out.tell_ahead = d[4] & 8;
  out.ack = d[5];
  out.health = d[10];
  out.left = static_cast<int16_t>(d[6] | (d[7] << 8));
  out.right = static_cast<int16_t>(d[8] | (d[9] << 8));
  return true;
}

}  // namespace sc
