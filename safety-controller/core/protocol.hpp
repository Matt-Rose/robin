// Byte formats: DDSM115 motors on RS485, and the USB link to the Pi. No I/O here.
#pragma once
#include <cstddef>
#include <cstdint>

namespace sc {

// ---------- DDSM115, from waveshare.com/wiki/DDSM115 (read 22 Dec 2026) ----------
// 115200 8N1. Every frame is 10 bytes. One request, one reply. Speed loop at power-on.
constexpr size_t kMotorFrame = 10;
constexpr uint8_t kSpeedLoop = 0x02;

uint8_t crc8_maxim(const uint8_t* p, size_t n);
void motor_speed(uint8_t out[kMotorFrame], uint8_t id, int16_t rpm);
void motor_brake(uint8_t out[kMotorFrame], uint8_t id);

struct MotorReply {
  uint8_t id, mode, error;
  int16_t rpm;
  float amps;         // what turns it. Its sign goes with the direction of the push, as rpm's does
  uint16_t position;  // 0..32767 is one turn
};
bool parse_motor(const uint8_t in[kMotorFrame], MotorReply& out);

// ---------- Pi link ----------
// Little-endian payload + CRC-16/CCITT-FALSE, COBS-encoded, ended by a zero byte.
constexpr uint8_t kLinkVersion = 7;
constexpr uint8_t kMsgCommand = 1, kMsgStatus = 2, kMsgDepthRow = 3, kMsgAhead = 4;
constexpr size_t kMaxPayload = 96;
constexpr size_t kMaxPacket = kMaxPayload + 5;

uint16_t crc16(const uint8_t* p, size_t n);
size_t encode_packet(const uint8_t* payload, size_t n, uint8_t out[kMaxPacket]);

struct Command {
  uint16_t seq = 0;
  bool enable = false;
  uint8_t ack = 0;             // stop_id being acknowledged, 0 for none
  bool overrule = false;       // with ack: "I've looked, and I'll choose the way out"
  bool show_depth = false;     // send what the depth sensors see. Only while parked
  bool tell_ahead = false;     // send what's in front of him, parked or driving: ahead.hpp
  uint8_t health = 0;          // Report for Wi-Fi (bits 0-1), Mac (2-3), Claude (4-5)
  int16_t left = 0, right = 0; // wheel rim speeds, mm/s, + is forwards
  bool still() const { return left == 0 && right == 0; }
};

class CommandReader {
 public:
  bool push(uint8_t byte, Command& out);  // true when a valid command completes
  uint16_t rejected = 0;

 private:
  uint8_t buf_[kMaxPacket];
  size_t n_ = 0;
  bool overflow_ = false;
};

}  // namespace sc
