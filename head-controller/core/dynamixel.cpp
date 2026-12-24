#include "dynamixel.hpp"

namespace dxl {
namespace {
constexpr uint8_t kPing = 1, kRead = 2, kWrite = 3, kReboot = 8, kStatus = 0x55, kSyncWrite = 0x83;

uint8_t low(size_t v) { return static_cast<uint8_t>(v & 0xFF); }
uint8_t high(size_t v) { return static_cast<uint8_t>(v >> 8 & 0xFF); }

size_t packet(uint8_t* out, uint8_t id, uint8_t instruction, const uint8_t* data, size_t count) {
  const uint8_t head[] = {0xFF, 0xFF, 0xFD, 0x00, id, 0, 0, instruction};
  size_t n = 0;
  for (const uint8_t b : head) out[n++] = b;
  for (size_t i = 0; i < count; i++) {
    out[n++] = data[i];
    // A header can't appear inside a packet: FF FF FD is followed by one more FD.
    if (n >= 10 && out[n - 3] == 0xFF && out[n - 2] == 0xFF && out[n - 1] == 0xFD) out[n++] = 0xFD;
  }
  out[5] = low(n - 7 + 2);  // everything after the length, checksum included
  out[6] = high(n - 7 + 2);
  const uint16_t crc = crc16(out, n);
  out[n++] = low(crc);
  out[n++] = high(crc);
  return n;
}
}  // namespace

uint16_t crc16(const uint8_t* p, size_t n) {
  uint32_t crc = 0;
  for (size_t i = 0; i < n; i++) {
    crc ^= static_cast<uint32_t>(p[i]) << 8;
    for (int b = 0; b < 8; b++) crc = (crc << 1) ^ (crc & 0x8000 ? 0x8005u : 0u);
  }
  return static_cast<uint16_t>(crc & 0xFFFF);
}

size_t ping(uint8_t* out, uint8_t id) { return packet(out, id, kPing, nullptr, 0); }

size_t read(uint8_t* out, uint8_t id, Reg r) {
  const uint8_t d[] = {low(r.at), high(r.at), r.size, 0};
  return packet(out, id, kRead, d, sizeof d);
}

size_t write(uint8_t* out, uint8_t id, Reg r, int32_t value) {
  const uint32_t v = static_cast<uint32_t>(value);
  const uint8_t d[] = {low(r.at), high(r.at), low(v), high(v), low(v >> 16), high(v >> 16)};
  return packet(out, id, kWrite, d, 2u + r.size);
}

size_t reboot(uint8_t* out, uint8_t id) { return packet(out, id, kReboot, nullptr, 0); }

size_t sync_write(uint8_t* out, Reg r, const uint8_t* ids, const int32_t* values, size_t count) {
  uint8_t d[kMaxData + 4] = {low(r.at), high(r.at), r.size, 0};
  size_t n = 4;
  for (size_t i = 0; i < count && n + 1 + r.size <= sizeof d; i++) {
    d[n++] = ids[i];
    for (size_t b = 0; b < r.size; b++) d[n++] = low(static_cast<uint32_t>(values[i]) >> (8 * b));
  }
  return packet(out, kEveryone, kSyncWrite, d, n);
}

int32_t Answer::value(size_t at, size_t size) const {
  uint32_t v = 0;
  for (size_t i = 0; i < size && at + i < n; i++) v |= static_cast<uint32_t>(data[at + i]) << (8 * i);
  return size == 2 ? static_cast<int16_t>(v & 0xFFFF) : static_cast<int32_t>(v);
}

void Reader::drop(size_t k) {
  for (size_t i = k; i < n_; i++) buf_[i - k] = buf_[i];
  n_ -= k;
}

bool Reader::push(uint8_t byte, Answer& a) {
  buf_[n_++] = byte;  // take() always leaves room
  return take(a);
}

bool Reader::take(Answer& a) {
  constexpr uint8_t kHeader[] = {0xFF, 0xFF, 0xFD, 0x00};
  while (n_ > 0) {
    bool header = true;
    for (size_t i = 0; i < n_ && i < sizeof kHeader; i++) header = header && buf_[i] == kHeader[i];
    if (!header) { drop(1); continue; }
    if (n_ < 7) return false;
    const size_t whole = 7u + buf_[5] + (static_cast<size_t>(buf_[6]) << 8);
    if (whole < 10 || whole > sizeof buf_) { bad++; drop(1); continue; }
    if (n_ < whole) return false;
    if (crc16(buf_, whole - 2) != (buf_[whole - 2] | buf_[whole - 1] << 8)) { bad++; drop(1); continue; }
    if (buf_[7] != kStatus || whole < 11) { echoes++; drop(whole); continue; }
    a.id = buf_[4];
    a.error = buf_[8] & 0x7F;
    a.alert = (buf_[8] & 0x80) != 0;
    a.n = 0;
    for (size_t i = 9; i < whole - 2; i++) {
      const bool stuffed = i >= 10 && buf_[i] == 0xFD && buf_[i - 1] == 0xFD && buf_[i - 2] == 0xFF && buf_[i - 3] == 0xFF;
      if (!stuffed && a.n < kMaxData) a.data[a.n++] = buf_[i];
    }
    drop(whole);
    return true;
  }
  return false;
}

}  // namespace dxl
