// Robotis' Dynamixel protocol 2.0, as far as the XL330-M288-T needs it. No hardware code.
// Sources: emanual.robotis.com/docs/en/dxl/protocol2/ and /docs/en/dxl/x/xl330-m288/
#pragma once
#include <cstddef>
#include <cstdint>

namespace dxl {

constexpr size_t kMaxPacket = 64;
constexpr size_t kMaxData = 32;
constexpr uint8_t kEveryone = 0xFE;  // broadcast: obeyed by all, answered by none
constexpr int32_t kXl330M288 = 1200;

struct Reg { uint16_t at; uint8_t size; };
namespace reg {
// Kept when the power goes. Can only be written while the torque is off.
constexpr Reg kDriveMode{10, 1}, kMode{11, 1}, kHomingOffset{20, 4}, kPwmLimit{36, 2}, kCurrentLimit{38, 2},
    kShutdown{63, 1};
// Forgotten when the power goes.
constexpr Reg kTorque{64, 1}, kHardwareError{70, 1}, kBusWatchdog{98, 1}, kGoalPwm{100, 2}, kGoalCurrent{102, 2},
    kProfileAcceleration{108, 4}, kProfileVelocity{112, 4}, kGoalPosition{116, 4};
// Read in one go: current, speed, position, the two trajectories, supply voltage, temperature.
constexpr Reg kPresent{126, 21};
constexpr Reg kMotion{126, 10};     // the first three of those: short enough to read 120 times a second
constexpr Reg kTemperature{146, 1};
}  // namespace reg
constexpr uint8_t kCurrentBasedPosition = 5;  // the only mode in which the current limit limits a position move

uint16_t crc16(const uint8_t* p, size_t n);

// Each writes a whole packet to `out` (kMaxPacket long) and returns its length.
size_t ping(uint8_t* out, uint8_t id);
size_t read(uint8_t* out, uint8_t id, Reg r);
size_t write(uint8_t* out, uint8_t id, Reg r, int32_t value);
size_t reboot(uint8_t* out, uint8_t id);
// One value for each of several servos, in one packet that none of them answers.
size_t sync_write(uint8_t* out, Reg r, const uint8_t* ids, const int32_t* values, size_t count);

struct Answer {
  uint8_t id;
  uint8_t error;      // 0 is fine. It covers this request only.
  bool alert;         // the servo has a hardware error: read kHardwareError
  uint8_t data[kMaxData];
  size_t n;
  int32_t value(size_t at, size_t size) const;  // little-endian, signed unless it is one byte
};

// Bytes in, answers out. Our own requests come back on the one-wire bus, and are skipped.
class Reader {
 public:
  bool push(uint8_t byte, Answer& a);
  void clear() { n_ = 0; }
  uint32_t bad = 0;     // packets with a wrong checksum
  uint32_t echoes = 0;  // our own requests, heard back

 private:
  bool take(Answer& a);
  void drop(size_t k);
  uint8_t buf_[kMaxPacket];
  size_t n_ = 0;
};

}  // namespace dxl
