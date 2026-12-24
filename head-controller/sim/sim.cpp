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
#define KNOBS(X) X(deaf, 0) X(garble, 0) X(echo, 1) X(board_dead, 0) X(host_talks, 1) X(mumbles, 0) X(seed, 1) \
  X(second, 0) X(skew, 0) X(answers_as_new, 0)

struct Sim : Xl330 {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  head::NeckTest test;
  struct Due { uint32_t at; Bytes b; };
  std::deque<Due> wire;          // towards the board
  Xl330 other;                   // there if `second` is 1
  std::string to_board, from_board;

  static uint32_t baud_of(const Xl330& s) { return s.r[8] == 1 ? 57600 : s.r[8] == 2 ? 115200 : 0; }

  // One servo's answer. Whether it answers "you have a new ID" as the old one or the new, nobody has said.
  bool ask(Xl330& s, const Bytes& b, uint32_t baud, Bytes& a) {
    const uint8_t was = s.r[7];
    if (baud_of(s) != baud || !s.obey(b, a)) return false;
    if (answers_as_new) return baud_of(s) == baud;  // at another speed the board can't make it out
    a[4] = was;
    const uint16_t c = crc(a, a.size() - 2);
    a[a.size() - 2] = static_cast<uint8_t>(c);
    a[a.size() - 1] = static_cast<uint8_t>(c >> 8);
    return true;
  }

  // Two answers at once, the second `late` bits behind. A low from either pulls the wire low.
  static Bytes together(const Bytes& a, const Bytes& b, size_t late) {
    std::vector<bool> wire((std::max(a.size(), b.size()) + 2) * 10 + late, true);
    const auto put = [&](const Bytes& x, size_t at) {
      for (uint8_t v : x) {
        wire[at++] = false;
        for (int i = 0; i < 8; i++, at++) wire[at] = wire[at] && (v >> i & 1);
        at++;
      }
    };
    put(a, 0);
    put(b, late);
    Bytes heard;
    for (size_t at = 0; at + 10 <= wire.size();) {
      if (wire[at]) { at++; continue; }
      uint8_t v = 0;
      for (size_t i = 0; i < 8; i++) v = static_cast<uint8_t>(v | (wire[at + 1 + i] ? 1 << i : 0));
      heard.push_back(v);
      at += wire[at + 9] ? 10 : 9;  // no stop bit: the next low has already begun
    }
    return heard;
  }

  void hear(const Bytes& b, uint32_t baud) {
    const uint32_t took = static_cast<uint32_t>(std::ceil(b.size() * 10e3 / baud));
    if (echo) wire.push_back({t + took, b});
    Bytes a, a2;
    if (deaf) return;
    const bool first = ask(*this, b, baud, a), both = second && ask(other, b, baud, a2);
    if (!first && !both) return;
    if (!first) a = a2;
    else if (both) a = together(a, a2, static_cast<size_t>(skew));
    if (mumbles && a.size() > 20) a[12] ^= 1;  // long answers never survive, short ones do
    for (auto& x : a) if (rnd() < garble) x ^= static_cast<uint8_t>(1 + rnd() * 254);
    wire.push_back({t + took + 1 + static_cast<uint32_t>(std::ceil(a.size() * 10e3 / baud)), a});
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
      if (out.servo_n) hear(Bytes(out.servo, out.servo + out.servo_n), out.baud);
    }
    move();
    other.t = t;
    other.move();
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
  if (!strcmp(n, "unplugged")) { s->deaf = x; if (x) s->restart(); return 1; }
  if (!strcmp(n, "both_wobble")) { s->wobble = s->other.wobble = 1; s->other.rng = static_cast<uint32_t>(x) + 100; return 1; }
  if (!strcmp(n, "other_id")) { s->other.put(7, 1, static_cast<int32_t>(x)); return 1; }
  if (!strcmp(n, "other_speed")) { s->other.put(8, 1, static_cast<int32_t>(x)); return 1; }
  if (!strcmp(n, "other_pos")) { s->other.pos = x; return 1; }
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
