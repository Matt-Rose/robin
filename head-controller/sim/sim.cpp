// An imaginary XL330-M288-T (xl330.hpp) on a one-wire bus, with the real NeckTest talking to it. A C interface
// for pytest, 1 ms steps.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <deque>
#include <new>
#include <string>
#include <vector>

#include "../core/neck_test.hpp"
#include "xl330.hpp"

namespace {
#define KNOBS(X) X(deaf, 0) X(garble, 0) X(echo, 1) X(board_dead, 0) X(host_talks, 1) X(mumbles, 0) X(seed, 1)

struct Sim : Xl330 {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  head::NeckTest test;
  struct Due { uint32_t at; Bytes b; };
  std::deque<Due> wire;          // towards the board
  std::string to_board, from_board;

  void hear(const Bytes& b) {
    const uint32_t took = static_cast<uint32_t>(std::ceil(b.size() * 10 / 57.6));
    if (echo) wire.push_back({t + took, b});
    Bytes a;
    if (deaf || !obey(b, a)) return;
    if (mumbles && a.size() > 20) a[12] ^= 1;  // long answers never survive, short ones do
    for (auto& x : a) if (rnd() < garble) x ^= static_cast<uint8_t>(1 + rnd() * 254);
    wire.push_back({t + took + 1 + static_cast<uint32_t>(std::ceil(a.size() * 10 / 57.6)), a});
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
    SERVO_KNOBS(X)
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
