// The head's board, with the real Board on it. Around it: a serial wire to the Pi that takes as long as a real one
// and can lose or damage bytes, the lights, and three imaginary neck servos on their own one-wire bus, with the
// head's weight, end stops, and hands that push. A C interface for pytest, 1 ms steps.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <deque>
#include <new>
#include <string>

#include "../core/board.hpp"
#include "xl330.hpp"

namespace {

#define KNOBS(X) X(lose, 0) X(garble, 0) X(cut_to_board, 0) X(cut_to_pi, 0) X(board_dead, 0) X(seed, 1) \
  X(bus_garble, 0) X(weight, 360) X(stick, 60) X(supply, 0) \
  X(no_5v, 0)  // the head's supply is gone: its board, its lights and its servos. All start afresh when it's back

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

// One neck servo and what pushes on it. Pushes are in the mA that the servo needs to resist them, + towards
// higher positions: up, left and left.
struct Joint : Xl330 {
  double hand = 0, popped = 0;
  double deaf = 0, mute = 0;             // hears nothing, or hears and isn't heard
  int strained = 0, longest_strain = 0;  // ms on end that it pushed as hard as it may
  double* knob(const std::string& n) {
#define X(name, value) if (n == #name) return &name;
    SERVO_KNOBS(X) X(hand, 0) X(deaf, 0) X(mute, 0) X(popped, 0) X(pos, 0)
#undef X
    return nullptr;
  }
};
constexpr double kStep = 360 / 4096.0;

struct Sim {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  head::FaceCfg cfg;
  head::Board board;
  head::Kept kept;
  uint32_t t = 0, booted = 0, draws = 0;
  head::Rgb lights[head::kLights]{};
  Wire to_board, to_pi;
  std::string at_pi;
  uint32_t rng = 1;

  Joint joint[3];  // nod, roll, turn
  struct Due { uint32_t at; Bytes b; };
  std::deque<Due> bus;           // towards the board
  uint32_t bus_free_at = 0;
  int collisions = 0;            // the board spoke while something else was on the bus
  uint16_t brow[2]{};            // the pulses each gets now, 0 = none
  double brow_at[2]{};           // where its servo is, as the width that would send it there. 0 = never sent
  bool dark = false;             // it had no power

  Sim() {
    const double stop[3] = {62, 45, 135};  // servo degrees. Nod's and roll's are guesses
    for (int j = 0; j < 3; j++) {
      joint[j].put(7, 1, j + 1);
      joint[j].put(8, 1, 2);
      joint[j].wall_low = 2048 - stop[j] / kStep;
      joint[j].wall_high = 2048 + stop[j] / kStep;
      joint[j].rng = static_cast<uint32_t>(j + 1) * 7919;
    }
  }
  void say(const Bytes& b) {
    if (t < bus_free_at) collisions++;
    const uint32_t took = static_cast<uint32_t>(std::ceil(b.size() * 10 / 115.2));
    bus.push_back({t + took, b});  // the board hears itself
    bus_free_at = t + took;
    for (Joint& s : joint) {
      Bytes a;
      if (s.deaf || !s.obey(b, a) || s.mute) continue;
      for (auto& x : a) if (rnd() < bus_garble) x ^= static_cast<uint8_t>(1 + static_cast<int>(rnd() * 254));
      bus_free_at = t + took + 1 + static_cast<uint32_t>(std::ceil(a.size() * 10 / 115.2));
      bus.push_back({bus_free_at, a});
    }
  }
  void push() {
    // Balanced 14 degrees up. The servo turns about 1.5 times as far as the head nods.
    const double up = (joint[0].pos - 2048) * kStep / 1.5;
    for (int j = 0; j < 3; j++) {
      Joint& s = joint[j];
      const double heavy = j == 0 && !s.popped ? weight * std::sin((14 - up) * 3.14159265 / 180) : 0;
      s.load = heavy - (s.popped ? 0 : s.hand);
      s.t = t;
      if (!s.r[64] && std::fabs(s.load) < stick) s.v = 0;  // friction holds it
      else s.move();
      if (!s.r[64] && std::fabs(s.load) < stick) s.ma = 0;
      s.strained = s.r[64] && std::fabs(s.ma) >= 540 ? s.strained + 1 : 0;
      s.longest_strain = std::max(s.longest_strain, s.strained);
    }
  }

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
  void restart(const head::Kept with) {
    board.~Board();
    new (&board) head::Board(with, cfg);
    kept = with;
    booted = t;
  }
  void step() {
    t++;
    if (no_5v) {
      dark = true;
      memset(lights, 0, sizeof lights);
      brow[0] = brow[1] = 0;
      for (Joint& j : joint) j.restart();  // limp
      bus.clear();
      to_board.waiting.clear();
      to_pi.waiting.clear();
      push();
      return;
    }
    if (dark) { restart({}); dark = false; }
    std::string in = spoil(to_board.step());
    if (cut_to_board) in.clear();
    if (!board_dead) {
      head::BoardOut out;
      Bytes from_servos;
      while (!bus.empty() && bus.front().at <= t) {
        from_servos.insert(from_servos.end(), bus.front().b.begin(), bus.front().b.end());
        bus.pop_front();
      }
      head::BoardIn into;
      into.pi = reinterpret_cast<const uint8_t*>(in.data());
      into.pi_n = in.size();
      into.servos = from_servos.data();
      into.servos_n = from_servos.size();
      into.supply_mv = static_cast<uint16_t>(supply);
      board.tick(t - booted, into, out);
      if (out.servos.n) say(Bytes(out.servos.bytes, out.servos.bytes + out.servos.n));
      for (int i = 0; i < 2; i++) {
        brow[i] = out.brow_us[i];
        if (brow[i]) brow_at[i] = brow[i];  // without pulses it stays where it was left
      }
      kept = out.kept;
      if (out.draw) { memcpy(lights, out.lights, sizeof lights); draws++; }
      to_pi.waiting.insert(to_pi.waiting.end(), out.pi, out.pi + out.pi_n);
    }
    push();
    const std::string heard = spoil(to_pi.step());
    if (!cut_to_pi) at_pi += heard;
  }
  double* knob(const std::string& n) {
#define X(name, value) if (n == #name) return &name;
    KNOBS(X)
#undef X
    return nullptr;
  }
  // "turn.hand" and so on. Also the index, in `rest`, of a name that isn't a knob.
  Joint* servo(const char* n, std::string& rest) {
    const char* names[3] = {"nod.", "roll.", "turn."};
    for (int j = 0; j < 3; j++)
      if (!strncmp(n, names[j], strlen(names[j]))) { rest = n + strlen(names[j]); return &joint[j]; }
    return nullptr;
  }
};
}  // namespace

extern "C" {
Sim* head_new() { return new Sim; }
void head_free(Sim* s) { delete s; }
int head_set(Sim* s, const char* n, double x) {
  if (!strcmp(n, "watchdog_restart")) { s->restart(s->kept); return 1; }
  if (!strcmp(n, "power_cycle")) {
    for (Joint& j : s->joint) j.restart();
    s->restart({});
    return 1;
  }
  std::string rest;
  if (Joint* j = s->servo(n, rest)) {
    if (rest.rfind("reg", 0) == 0) { j->r[atoi(rest.c_str() + 3)] = static_cast<uint8_t>(x); return 1; }
    double* k = j->knob(rest);
    if (k) *k = x;
    return k != nullptr;
  }
  // How the rings are fitted. Takes effect at the next restart.
  if (!strcmp(n, "right_first")) { s->cfg.right_eye.first = static_cast<int>(x); return 1; }
  if (!strcmp(n, "left_first")) { s->cfg.left_eye.first = static_cast<int>(x); return 1; }
  if (!strcmp(n, "right_clockwise")) { s->cfg.right_eye.clockwise = x != 0; return 1; }
  if (!strcmp(n, "left_clockwise")) { s->cfg.left_eye.clockwise = x != 0; return 1; }
  // Somebody pushes an eyebrow there.
  if (!strcmp(n, "brow_left")) { s->brow_at[0] = x; return 1; }
  if (!strcmp(n, "brow_right")) { s->brow_at[1] = x; return 1; }
  double* k = s->knob(n);
  if (k) *k = x;
  if (!strcmp(n, "seed")) s->rng = static_cast<uint32_t>(x) * 2654435761u + 1;
  return k != nullptr;
}
double head_get(Sim* s, const char* n) {
  if (!strcmp(n, "t")) return s->t;
  if (!strcmp(n, "draws")) return s->draws;
  if (!strcmp(n, "collisions")) return s->collisions;
  if (!strcmp(n, "brow_left")) return s->brow_at[0];
  if (!strcmp(n, "brow_right")) return s->brow_at[1];
  if (!strcmp(n, "brow_left_pulse")) return s->brow[0];
  if (!strcmp(n, "brow_right_pulse")) return s->brow[1];
  std::string rest;
  if (Joint* j = s->servo(n, rest)) {
    if (rest == "degrees") return (j->pos - 2048) * kStep;
    if (rest == "goal") return (j->get(116, 4) - 2048) * kStep;  // what it was last told
    if (rest == "speed") return j->v * kStep;
    if (rest == "torque") return j->r[64];
    if (rest == "ma") return j->ma;
    if (rest == "strain") return j->longest_strain;
    if (rest == "unsafe_ms") return j->unsafe_ms;
    if (rest == "first_jump") return j->first_jump;
    if (rest == "torque_ons") return j->torque_ons;
    if (rest == "reboots") return j->reboots;
    if (rest.rfind("reg", 0) == 0) return j->r[atoi(rest.c_str() + 3)];
    const double* k = j->knob(rest);
    return k ? *k : NAN;
  }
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
double head_cfg(const char* n) {
  const head::HeadCfg c;
#define Y(name) if (!strcmp(n, #name)) return c.name;
  Y(top_speed) Y(gain) Y(rest_nod) Y(brow_ms) Y(brow_hold) Y(brow_range) Y(hot) Y(cool) Y(twist_astray) Y(still_ms)
#undef Y
  return NAN;
}
double linkage(int which, double a, double b) {
  const head::HeadCfg c;
  const float x = static_cast<float>(a), y = static_cast<float>(b);
  return which == 0 ? head::nod_servo(c, x, y) : which == 1 ? head::roll_servo(c, x)
       : which == 2 ? head::nod_head(c, x, y) : head::roll_head(c, x);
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
