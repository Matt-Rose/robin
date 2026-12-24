// Gives one servo its ID and speed (work order 19). They all leave the factory as ID 1 at 57,600 baud.
// Part of the neck test's program. It never switches a servo's torque on.
//
// Every ID is asked in turn, at both speeds, because the maker doesn't say how servos keep their answers to one
// question for all of them apart. Two with the same ID do answer together, so whatever is found is then asked
// for its position, supply and temperature, several times: two servos won't agree on all of it for long, and
// garble each other.
#pragma once
#include "dynamixel.hpp"

namespace head {

constexpr uint32_t kFactoryBaud = 57600, kBaud = 115200;

class Number {
 public:
  void start(uint8_t want);
  // Call every millisecond. Writes at most one packet to `out`, for sending at baud(), and returns its length.
  size_t tick(uint32_t now, const uint8_t* bytes, size_t n, uint8_t* out);
  uint32_t baud() const { return baud_; }
  // Null until it has ended. Then "ok", or what's wrong.
  const char* ended() const { return ended_; }
  int found = -1;  // the ID it had
  uint32_t found_baud = 0;

 private:
  enum class Step : uint8_t { Scan, Alone, TorqueOff, IsLimp, SetId, FindId, SetSpeed, FindSpeed };
  void answered(const dxl::Answer& a);
  size_t ask(uint8_t* out) const;
  bool quiet() const;
  void silent();
  void next(Step s) { step_ = s; tries_ = 0; }
  void after_limp();
  void again(Step s, const char* why);

  uint8_t want_ = 1;
  Step step_ = Step::Scan;
  const char* ended_ = nullptr;
  uint32_t baud_ = kFactoryBaud;
  int id_ = 0;       // being asked
  int tries_ = 0;
  bool waiting_ = false;
  uint32_t asked_at_ = 0, echoes_before_ = 0;
  size_t said_ = 0, heard_ = 0;  // bytes, in this exchange
  dxl::Reader reader_;
};

}  // namespace head
