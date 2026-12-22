// I2C for ST's two drivers. Replaces their Arduino platform.cpp files, which retry for ever if
// a sensor is missing. Here every transfer has a deadline and failures are reported upwards.
#include "vl53l4cd_class.h"
#include "vl53l5cx_class.h"

namespace {
constexpr uint32_t kChunk = 256;

uint32_t deadline_us(size_t bytes) { return 2000 + static_cast<uint32_t>(bytes) * 150; }  // 100 kHz is 90 us/byte

uint8_t write_regs(TwoWire* w, uint16_t dev8, uint16_t reg, const uint8_t* data, uint32_t n) {
  uint8_t buf[2 + kChunk];
  for (uint32_t at = 0; at < n;) {
    const uint32_t k = n - at < kChunk ? n - at : kChunk;
    const uint16_t r = static_cast<uint16_t>(reg + at);
    buf[0] = static_cast<uint8_t>(r >> 8);
    buf[1] = static_cast<uint8_t>(r);
    memcpy(buf + 2, data + at, k);
    if (i2c_write_timeout_us(w->bus, dev8 >> 1, buf, k + 2, false, deadline_us(k + 2)) != static_cast<int>(k + 2)) return 1;
    at += k;
  }
  return 0;
}

uint8_t read_regs(TwoWire* w, uint16_t dev8, uint16_t reg, uint8_t* data, uint32_t n) {
  const uint8_t r[2] = {static_cast<uint8_t>(reg >> 8), static_cast<uint8_t>(reg)};
  if (i2c_write_timeout_us(w->bus, dev8 >> 1, r, 2, true, deadline_us(2)) != 2) return 1;
  return i2c_read_timeout_us(w->bus, dev8 >> 1, data, n, false, deadline_us(n)) != static_cast<int>(n);
}
}  // namespace

// ---- VL53L5CX ----
uint8_t VL53L5CX::RdMulti(VL53L5CX_Platform* p, uint16_t reg, uint8_t* v, uint32_t n) { return read_regs(p->dev_i2c, p->address, reg, v, n); }
uint8_t VL53L5CX::WrMulti(VL53L5CX_Platform* p, uint16_t reg, uint8_t* v, uint32_t n) { return write_regs(p->dev_i2c, p->address, reg, v, n); }
uint8_t VL53L5CX::RdByte(VL53L5CX_Platform* p, uint16_t reg, uint8_t* v) { return RdMulti(p, reg, v, 1); }
uint8_t VL53L5CX::WrByte(VL53L5CX_Platform* p, uint16_t reg, uint8_t v) { return WrMulti(p, reg, &v, 1); }
uint8_t VL53L5CX::WaitMs(VL53L5CX_Platform*, uint32_t ms) { sleep_ms(ms); return 0; }
void VL53L5CX::SwapBuffer(uint8_t* b, uint16_t n) {
  for (uint32_t i = 0; i + 3 < n; i += 4) {
    uint32_t w;
    memcpy(&w, b + i, 4);
    w = __builtin_bswap32(w);
    memcpy(b + i, &w, 4);
  }
}

// ---- VL53L4CD ----
uint8_t VL53L4CD::VL53L4CD_I2CRead(uint8_t dev, uint16_t reg, uint8_t* v, uint32_t n) { return read_regs(dev_i2c, dev, reg, v, n); }
uint8_t VL53L4CD::VL53L4CD_I2CWrite(uint8_t dev, uint16_t reg, uint8_t* v, uint32_t n) { return write_regs(dev_i2c, dev, reg, v, n); }
uint8_t VL53L4CD::VL53L4CD_RdByte(uint16_t dev, uint16_t reg, uint8_t* v) { return VL53L4CD_I2CRead(static_cast<uint8_t>(dev), reg, v, 1); }
uint8_t VL53L4CD::VL53L4CD_WrByte(uint16_t dev, uint16_t reg, uint8_t v) { return VL53L4CD_I2CWrite(static_cast<uint8_t>(dev), reg, &v, 1); }
uint8_t VL53L4CD::VL53L4CD_RdWord(uint16_t dev, uint16_t reg, uint16_t* v) {
  uint8_t b[2] = {};
  const uint8_t bad = VL53L4CD_I2CRead(static_cast<uint8_t>(dev), reg, b, 2);
  if (!bad) *v = static_cast<uint16_t>(b[0] << 8 | b[1]);
  return bad;
}
uint8_t VL53L4CD::VL53L4CD_RdDWord(uint16_t dev, uint16_t reg, uint32_t* v) {
  uint8_t b[4] = {};
  const uint8_t bad = VL53L4CD_I2CRead(static_cast<uint8_t>(dev), reg, b, 4);
  if (!bad) *v = static_cast<uint32_t>(b[0]) << 24 | static_cast<uint32_t>(b[1]) << 16 | static_cast<uint32_t>(b[2]) << 8 | b[3];
  return bad;
}
uint8_t VL53L4CD::VL53L4CD_WrWord(uint16_t dev, uint16_t reg, uint16_t v) {
  uint8_t b[2] = {static_cast<uint8_t>(v >> 8), static_cast<uint8_t>(v)};
  return VL53L4CD_I2CWrite(static_cast<uint8_t>(dev), reg, b, 2);
}
uint8_t VL53L4CD::VL53L4CD_WrDWord(uint16_t dev, uint16_t reg, uint32_t v) {
  uint8_t b[4] = {static_cast<uint8_t>(v >> 24), static_cast<uint8_t>(v >> 16), static_cast<uint8_t>(v >> 8), static_cast<uint8_t>(v)};
  return VL53L4CD_I2CWrite(static_cast<uint8_t>(dev), reg, b, 4);
}
void VL53L4CD::WaitMs(uint32_t ms) { sleep_ms(ms); }
