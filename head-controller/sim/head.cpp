// The head's board, with the real Board on it, and a serial wire to the Pi that takes as long as a real one and
// can lose or damage bytes. A C interface for pytest, 1 ms steps. It remembers what the lights were sent.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <deque>
#include <new>
#include <string>

#include "../core/board.hpp"

namespace {

#define KNOBS(X) X(lose, 0) X(garble, 0) X(cut_to_board, 0) X(cut_to_pi, 0) X(board_dead, 0) X(seed, 1)

constexpr double kPerMs = 115200 / 10 / 1000.0;  // bytes

struct Wire {
  std::deque<uint8_t> waiting;
  double due = 0;
  std::string step() {
    std::string arrived;
    due = waiting.empty() ? 0 : due + kPerMs;
    for (; due >= 1 && !waiting.empty(); due -= 1) {
      arrived.push_back(static_cast<char>(waiting.front()));
      waiting.pop_front();
    }
    return arrived;
  }
};

struct Sim {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  head::FaceCfg cfg;
  head::Board board{0};
  uint32_t t = 0, booted = 0, kept = 0, draws = 0;
  head::Rgb lights[head::kLights]{};
  Wire to_board, to_pi;
  std::string at_pi;
  uint32_t rng = 1;

  double rnd() { rng = rng * 1664525u + 1013904223u; return (rng >> 8) / 16777216.0; }
  std::string spoil(const std::string& in) {
    std::string out;
    for (char c : in) {
      if (rnd() < lose) continue;
      if (rnd() < garble) c = static_cast<char>(c ^ static_cast<char>(1 + static_cast<int>(rnd() * 254)));
      out.push_back(c);
    }
    return out;
  }
  void restart(uint32_t with) {
    board.~Board();
    new (&board) head::Board(with, cfg);
    kept = with;
    booted = t;
  }
  void step() {
    t++;
    std::string in = spoil(to_board.step());
    if (cut_to_board) in.clear();
    if (!board_dead) {
      head::BoardOut out;
      board.tick(t - booted, reinterpret_cast<const uint8_t*>(in.data()), in.size(), out);
      kept = out.kept;
      if (out.draw) { memcpy(lights, out.lights, sizeof lights); draws++; }
      to_pi.waiting.insert(to_pi.waiting.end(), out.pi, out.pi + out.pi_n);
    }
    const std::string heard = spoil(to_pi.step());
    if (!cut_to_pi) at_pi += heard;
  }
  double* knob(const std::string& n) {
#define X(name, value) if (n == #name) return &name;
    KNOBS(X)
#undef X
    return nullptr;
  }
};
}  // namespace

extern "C" {
Sim* head_new() { return new Sim; }
void head_free(Sim* s) { delete s; }
int head_set(Sim* s, const char* n, double x) {
  if (!strcmp(n, "watchdog_restart")) { s->restart(s->kept); return 1; }
  if (!strcmp(n, "power_cycle")) { s->restart(0); return 1; }
  // How the rings are fitted. Takes effect at the next restart.
  if (!strcmp(n, "right_first")) { s->cfg.right_eye.first = static_cast<int>(x); return 1; }
  if (!strcmp(n, "left_first")) { s->cfg.left_eye.first = static_cast<int>(x); return 1; }
  if (!strcmp(n, "right_clockwise")) { s->cfg.right_eye.clockwise = x != 0; return 1; }
  if (!strcmp(n, "left_clockwise")) { s->cfg.left_eye.clockwise = x != 0; return 1; }
  double* k = s->knob(n);
  if (k) *k = x;
  if (!strcmp(n, "seed")) s->rng = static_cast<uint32_t>(x) * 2654435761u + 1;
  return k != nullptr;
}
double head_get(Sim* s, const char* n) {
  if (!strcmp(n, "t")) return s->t;
  if (!strcmp(n, "draws")) return s->draws;
  if (!strcmp(n, "waiting")) return static_cast<double>(s->to_board.waiting.size());
  const double* k = s->knob(n);
  return k ? *k : NAN;
}
void head_step(Sim* s, int ms) { while (ms--) s->step(); }
void head_write(Sim* s, const uint8_t* b, int n) { s->to_board.waiting.insert(s->to_board.waiting.end(), b, b + n); }
int head_read(Sim* s, char* b, int max) {
  const size_t n = std::min(static_cast<size_t>(max), s->at_pi.size());
  memcpy(b, s->at_pi.data(), n);
  s->at_pi.erase(0, n);
  return static_cast<int>(n);
}
void head_lights(Sim* s, uint8_t* out) { memcpy(out, s->lights, sizeof s->lights); }

double face_cfg(const char* n) {
  const head::FaceCfg c;
#define Y(name) if (!strcmp(n, #name)) return c.name;
  Y(most_light) Y(still) Y(still_both) Y(draw_every) Y(still_least) Y(blink) Y(blink_earn) Y(updating_most)
  Y(pi_timeout) Y(status_every)
#undef Y
  return NAN;
}
// The messages alone, to compare the two languages field by field.
int link_status(const int32_t* f, uint8_t* out) {
  head::Status s;
  s.seq = static_cast<uint16_t>(*f++); s.uptime = static_cast<uint32_t>(*f++);
  s.state = static_cast<uint8_t>(*f++); s.event = static_cast<uint8_t>(*f++); s.causes = static_cast<uint16_t>(*f++);
  for (auto& x : s.joint) x = static_cast<uint8_t>(*f++);
  for (auto& x : s.angle) x = static_cast<int16_t>(*f++);
  for (auto& x : s.current) x = static_cast<int16_t>(*f++);
  for (auto& x : s.temperature) x = static_cast<uint8_t>(*f++);
  for (auto& x : s.disturbed) x = static_cast<uint8_t>(*f++);
  s.clipped = *f++; s.dimmed = *f++;
  s.showing = static_cast<head::Show>(*f++); s.signs = static_cast<uint8_t>(*f++);
  s.supply = static_cast<uint16_t>(*f++); s.last_command = static_cast<uint16_t>(*f++);
  s.rejected = static_cast<uint16_t>(*f++); s.bus_errors = static_cast<uint16_t>(*f++);
  return static_cast<int>(head::encode_status(s, out));
}
// Every field of the last good command in `b`. Returns how many were good.
int link_command(const uint8_t* b, int n, int32_t* o) {
  head::CommandReader reader;
  head::Command c;
  int good = 0;
  for (int i = 0; i < n; i++) good += reader.push(b[i], c);
  *o++ = c.seq; *o++ = c.hold; *o++ = c.rest; *o++ = c.signs; *o++ = c.ack;
  for (int x : c.angle) *o++ = x;
  for (int x : c.speed) *o++ = x;
  for (int x : c.brow) *o++ = x;
  *o++ = static_cast<int>(c.show);
  for (auto& x : c.lights) { *o++ = x.r; *o++ = x.g; *o++ = x.b; }
  *o++ = reader.rejected;
  return good;
}
}
