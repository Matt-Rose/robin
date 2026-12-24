// The messages between the Pi and the head. README.md, "The link", lists every field. No I/O here.
// Little-endian payload + CRC-16/CCITT-FALSE, COBS-encoded, ended by a zero byte. The framing is copied
// from the safety controller, not shared (decisions.md 12).
#pragma once
#include <cstddef>
#include <cstdint>

#include "config.hpp"

namespace head {

constexpr uint8_t kLinkVersion = 1;
constexpr uint8_t kMsgCommand = 0x21, kMsgStatus = 0x22;  // the safety controller's are 1 and 2
constexpr size_t kCommandSize = 94, kStatusSize = 44;
constexpr size_t kMaxPayload = 96;
constexpr size_t kMaxPacket = kMaxPayload + 5;

constexpr int kEye = 8, kLights = 24;                         // lights in a ring, and in all
constexpr int kRightEye = 0, kLeftEye = 8, kMouth = 16;       // where each starts in the chain
constexpr uint8_t kEars = 1, kEyes = 2, kStillLeft = 4, kStillRight = 8;  // signs

enum class Show : uint8_t { Picture = 0, Updating = 1, OwnFace = 255 };  // the Pi can't ask for OwnFace

struct Command {
  uint16_t seq = 0;
  bool hold = false, rest = false;
  uint8_t signs = 0;
  uint8_t ack = 0;
  int16_t angle[3] = {};    // nod, roll, turn: the head's, 0.01 degrees
  uint16_t speed[3] = {};   // 0.01 degrees a second
  int8_t brow[2] = {};      // left, right, degrees
  Show show = Show::Picture;
  Rgb lights[kLights] = {};
};

struct Status {
  uint16_t seq = 0;
  uint32_t uptime = 0;
  uint8_t state = 0;        // 0 no Pi, 1 awake, 2 resting
  uint8_t event = 0;
  uint16_t causes = 0;
  uint8_t joint[3] = {};    // 0 limp, 1 checking, 2 holding, 3 moving, 4 let go, 5 fault
  int16_t angle[3] = {};
  int16_t current[3] = {};
  uint8_t temperature[3] = {};
  uint8_t disturbed[3] = {};
  bool clipped = false, dimmed = false;
  Show showing = Show::OwnFace;
  uint8_t signs = 0;
  uint16_t supply = 0;
  uint16_t last_command = 0, rejected = 0, bus_errors = 0;
};

size_t encode_status(const Status& s, uint8_t out[kMaxPacket]);

class CommandReader {
 public:
  bool push(uint8_t byte, Command& out);  // true when a valid command completes
  uint16_t rejected = 0;

 private:
  uint8_t buf_[kMaxPacket];
  size_t n_ = 0;
  bool overflow_ = false;
};

}  // namespace head
