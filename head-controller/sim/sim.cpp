// An imaginary XL330-M288-T on a one-wire bus, with the real NeckTest talking to it. A C interface
// for pytest, 1 ms steps. Its packets are built and checked apart from core/'s, on purpose.
// The rules it enforces are from Robotis' manual. How it moves is only a plausible guess.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <deque>
#include <new>
#include <string>
#include <vector>

#include "../core/neck_test.hpp"

namespace {
using Bytes = std::vector<uint8_t>;

uint16_t crc(const Bytes& b, size_t n) {  // bit by bit from the polynomial, x^16 + x^15 + x^2 + 1
  uint16_t r = 0;
  for (size_t i = 0; i < n; i++)
    for (int k = 7; k >= 0; k--) {
      const bool top = (r >> 15 & 1) != (b[i] >> k & 1);
      r = static_cast<uint16_t>(r << 1);
      if (top) r ^= 0x8005;
    }
  return r;
}

#define KNOBS(X) \
  X(deaf, 0) X(garble, 0) X(echo, 1) X(model, 1200) X(refuse_reg, -1) X(ignore_reg, -1) X(forget_on_torque, 0) \
  X(wall_low, -1e9) X(wall_high, 1e9) X(load, 0) X(gain, 5) X(shutdown_now, 0) X(board_dead, 0) \
  X(host_talks, 1) X(ignore_torque_off, 0) X(undo, 0) X(mumbles, 0) X(seed, 1)

struct Sim {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  head::NeckTest test;
  uint32_t t = 0;
  uint8_t r[256]{};
  double pos = 2048, v = 0, ma = 0;
  uint32_t heard = 0;            // last instruction, for the bus watchdog
  struct Due { uint32_t at; Bytes b; };
  std::deque<Due> wire;          // towards the board
  std::string to_board, from_board;
  uint32_t rng = 1;
  // What a test asks about afterwards
  double fastest = 0, furthest_low = 1e9, furthest_high = -1e9, first_jump = 0, on_at = 0, worst_ma = 0;
  int torque_ons = 0, unsafe_ms = 0, requests = 0;

  Sim() { power_on(); }
  void put(int at, int size, int32_t value) {
    for (int i = 0; i < size; i++) r[at + i] = static_cast<uint8_t>(static_cast<uint32_t>(value) >> (8 * i));
  }
  int32_t get(int at, int size) const {
    uint32_t x = 0;
    for (int i = 0; i < size; i++) x |= static_cast<uint32_t>(r[at + i]) << (8 * i);
    return size == 2 ? static_cast<int16_t>(x) : static_cast<int32_t>(x);
  }
  void power_on() {  // as it leaves the factory
    put(6, 1, 52); put(7, 1, 1); put(8, 1, 1); put(9, 1, 250); put(11, 1, 3); put(12, 1, 255); put(13, 1, 2);
    put(31, 1, 70); put(32, 2, 70); put(34, 2, 35); put(36, 2, 885); put(38, 2, 1750); put(44, 4, 445);
    put(48, 4, 4095); put(63, 1, 53); put(68, 1, 2);
    goals();
  }
  void goals() { put(100, 2, get(36, 2)); put(102, 2, get(38, 2)); put(108, 4, 0); put(112, 4, 0); }

  double rnd() { rng = rng * 1664525u + 1013904223u; return (rng >> 8) / 16777216.0; }

  // ---- the servo's side of a conversation ----
  static bool writable(int at, int size) {
    const int ok[][2] = {{10, 1}, {11, 1}, {20, 4}, {36, 2}, {38, 2}, {63, 1}, {64, 1}, {98, 1},
                         {100, 2}, {102, 2}, {108, 4}, {112, 4}, {116, 4}};
    for (auto& o : ok) if (o[0] == at && o[1] == size) return true;
    return false;
  }
  int store(int at, int size, int32_t x) {  // returns the protocol's error number
    if (!writable(at, size)) return 7;
    if (at < 64 && r[64]) return 7;  // locked while the torque is on
    if (refuse_reg == at) return 1;
    if (ignore_reg == at) return 0;
    if (at == 36 && (x < 0 || x > 885)) return 4;
    if (at == 38 && (x < 0 || x > 1750)) return 4;
    if (at == 100 && abs(x) > get(36, 2)) return 6;
    if (at == 102 && abs(x) > get(38, 2)) return 6;
    if (at >= 100 && at <= 116 && r[98] == 0xFF) return 4;  // the bus watchdog has tripped
    if (at == 64) {
      if (x == 0 && ignore_torque_off) return 0;
      if (x == 1 && r[70]) return 0;  // shut down: only a reboot helps
      if (x == 1 && !r[64]) {
        torque_ons++;
        on_at = pos;
        first_jump = std::fabs(get(116, 4) - pos);
        if (forget_on_torque) put(100, 2, 0);
      }
    }
    const int before = r[11];
    put(at, size, x);
    if (at == 11 && x != before) { put(36, 2, 885); goals(); }  // "PWM Limit(36) values will be reset"
    if (at == 36 || at == 38) goals();
    if (at == 38 && undo) { undo = 0; put(36, 2, 885); goals(); }  // a quirk nobody documented
    return 0;
  }

  void hear(const Bytes& b) {
    const uint32_t took = static_cast<uint32_t>(std::ceil(b.size() * 10 / 57.6));
    if (echo) wire.push_back({t + took, b});
    if (deaf || b.size() < 10 || crc(b, b.size() - 2) != (b[b.size() - 2] | b[b.size() - 1] << 8)) return;
    if (b[0] != 0xFF || b[1] != 0xFF || b[2] != 0xFD || b[3] != 0 || b[5] + 256u * b[6] + 7 != b.size()) return;
    const bool all = b[4] == 0xFE;
    if (!all && b[4] != r[7]) return;
    requests++;
    heard = t;
    Bytes d;
    for (size_t i = 8; i < b.size() - 2; i++) {
      d.push_back(b[i]);
      if (i >= 10 && b[i] == 0xFD && b[i - 1] == 0xFF && b[i - 2] == 0xFF) i++;  // skip the stuffing
    }
    Bytes data;
    int error = 0;
    if (b[7] == 1) data = {static_cast<uint8_t>(model), static_cast<uint8_t>(static_cast<int>(model) >> 8), r[6]};
    else if (b[7] == 2) {
      sense();
      for (int i = 0; i < d[2]; i++) data.push_back(r[d[0] + i]);
    } else if (b[7] == 3) {
      uint32_t x = 0;
      for (size_t i = 2; i < d.size(); i++) x |= static_cast<uint32_t>(d[i]) << (8 * (i - 2));
      error = store(d[0], static_cast<int>(d.size()) - 2, static_cast<int32_t>(x));
    } else error = 2;
    if (all) return;
    Bytes a = {0xFF, 0xFF, 0xFD, 0, r[7], 0, 0, 0x55, static_cast<uint8_t>(error | (r[70] ? 0x80 : 0))};
    for (uint8_t x : data) {
      a.push_back(x);
      const size_t n = a.size();
      if (n >= 12 && a[n - 1] == 0xFD && a[n - 2] == 0xFF && a[n - 3] == 0xFF) a.push_back(0xFD);
    }
    a[5] = static_cast<uint8_t>(a.size() - 7 + 2);
    const uint16_t c = crc(a, a.size());
    a.push_back(static_cast<uint8_t>(c));
    a.push_back(static_cast<uint8_t>(c >> 8));
    if (mumbles && a.size() > 20) a[12] ^= 1;  // long answers never survive, short ones do
    for (auto& x : a) if (rnd() < garble) x ^= static_cast<uint8_t>(1 + rnd() * 254);
    wire.push_back({t + took + 1 + static_cast<uint32_t>(std::ceil(a.size() * 10 / 57.6)), a});
  }
  void sense() {
    put(126, 2, static_cast<int32_t>(lround(ma + (r[64] ? rnd() * 20 - 10 : 0))));
    put(132, 4, static_cast<int32_t>(lround(pos)));
    put(144, 2, 50);
    put(146, 1, 31);
  }

  // ---- the motor ----
  void move() {
    if (shutdown_now) { put(70, 1, 0x20); put(64, 1, 0); shutdown_now = 0; }
    if (r[64] && r[98] > 0 && r[98] < 0x80 && t - heard > r[98] * 20u) {
      put(116, 4, static_cast<int32_t>(lround(pos)));  // stops, and holds
      put(98, 1, 0xFF);
    }
    const double most = r[11] == 5 ? get(102, 2) : 1750;
    ma = r[64] ? std::fmax(-most, std::fmin(most, gain * (get(116, 4) - pos))) : 0;
    const double push = ma - load - 40 * std::tanh(v / 20) - 0.15 * v;
    v += push * 200 / 1000;
    const double top = 4096 * 104.0 / 60 * get(36, 2) / 885;
    if (!r[64] && load == 0) v *= 0.9;
    v = std::fmax(-top, std::fmin(top, v));
    pos += v / 1000;
    if (pos < wall_low) { pos = wall_low; v = 0; }
    if (pos > wall_high) { pos = wall_high; v = 0; }
    if (r[64]) {
      fastest = std::fmax(fastest, std::fabs(v));
      worst_ma = std::fmax(worst_ma, std::fabs(ma));
      furthest_low = std::fmin(furthest_low, pos);
      furthest_high = std::fmax(furthest_high, pos);
      if (r[11] != 5 || get(36, 2) != 360 || get(38, 2) != 600) unsafe_ms++;
    }
  }

  void step() {
    t++;
    std::string in;
    if (host_talks) in.swap(to_board);
    Bytes heard_now;
    while (!wire.empty() && wire.front().at <= t) {
      heard_now.insert(heard_now.end(), wire.front().b.begin(), wire.front().b.end());
      wire.pop_front();
    }
    if (!board_dead) {
      head::Out out;
      test.tick(t, heard_now.data(), heard_now.size(), in.data(), in.size(), out);
      from_board.append(out.host, out.host_n);
      if (out.servo_n) hear(Bytes(out.servo, out.servo + out.servo_n));
    }
    move();
  }

  double* knob(const std::string& n) {
#define X(name, value) if (n == #name) return &name;
    KNOBS(X)
#undef X
    if (n == "pos") return &pos;
    return nullptr;
  }
};
}  // namespace

extern "C" {
Sim* neck_new() { return new Sim; }
void neck_free(Sim* s) { delete s; }
int neck_set(Sim* s, const char* n, double x) {
  if (!strcmp(n, "restart_board")) { s->test.~NeckTest(); new (&s->test) head::NeckTest; s->board_dead = 0; return 1; }
  if (!strncmp(n, "reg", 3)) {  // reg<address>, a whole register
    const int at = atoi(n + 3);
    for (auto& q : {std::pair{20, 4}, {36, 2}, {38, 2}, {100, 2}, {102, 2}, {116, 4}})
      if (q.first == at) { s->put(at, q.second, static_cast<int32_t>(x)); return 1; }
    s->put(at, 1, static_cast<int32_t>(x));
    return 1;
  }
  double* k = s->knob(n);
  if (k) *k = x;
  if (!strcmp(n, "seed")) s->rng = static_cast<uint32_t>(x) * 2654435761u + 1;
  return k != nullptr;
}
double neck_get(Sim* s, const char* n) {
  const std::string k = n;
  if (k == "t") return s->t;
  if (k == "torque") return s->r[64];
  if (k == "ma") return s->ma;
  if (k == "fastest") return s->fastest;
  if (k == "low") return s->furthest_low;
  if (k == "high") return s->furthest_high;
  if (k == "first_jump") return s->first_jump;
  if (k == "on_at") return s->on_at;
  if (k == "worst_ma") return s->worst_ma;
  if (k == "torque_ons") return s->torque_ons;
  if (k == "unsafe_ms") return s->unsafe_ms;
  if (k == "requests") return s->requests;
  if (k.rfind("reg", 0) == 0) {
    const int at = atoi(n + 3);
    return s->get(at, at == 36 || at == 38 || at == 100 || at == 102 ? 2 : at == 116 || at == 20 ? 4 : 1);
  }
  const double* q = s->knob(k);
  return q ? *q : NAN;
}
void neck_step(Sim* s, int ms) { while (ms--) s->step(); }
void neck_write(Sim* s, const char* b, int n) { s->to_board.append(b, static_cast<size_t>(n)); }
int neck_read(Sim* s, char* b, int max) {
  const int n = std::min<int>(max, static_cast<int>(s->from_board.size()));
  memcpy(b, s->from_board.data(), static_cast<size_t>(n));
  s->from_board.erase(0, static_cast<size_t>(n));
  return n;
}
// The protocol alone, to compare with Robotis' own examples.
int dxl_ping(uint8_t* o, int id) { return static_cast<int>(dxl::ping(o, static_cast<uint8_t>(id))); }
int dxl_read(uint8_t* o, int id, int at, int size) {
  return static_cast<int>(dxl::read(o, static_cast<uint8_t>(id), {static_cast<uint16_t>(at), static_cast<uint8_t>(size)}));
}
int dxl_write(uint8_t* o, int id, int at, int size, int value) {
  return static_cast<int>(dxl::write(o, static_cast<uint8_t>(id), {static_cast<uint16_t>(at), static_cast<uint8_t>(size)}, value));
}
// Answers found: id, error, alert, length, data for each, one after another. `bad` counts wrong checksums.
int dxl_parse(const uint8_t* b, int n, uint8_t* o, int* bad) {
  dxl::Reader reader;
  dxl::Answer a;
  int at = 0;
  for (int i = 0; i < n; i++)
    if (reader.push(b[i], a)) {
      o[at++] = a.id; o[at++] = a.error; o[at++] = a.alert; o[at++] = static_cast<uint8_t>(a.n);
      memcpy(o + at, a.data, a.n);
      at += static_cast<int>(a.n);
    }
  *bad = static_cast<int>(reader.bad);
  return at;
}
}
