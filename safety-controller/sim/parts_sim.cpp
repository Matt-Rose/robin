// Parts of the core by themselves, with a C interface, for tests that need no robot: test/safety_sim.py.
#include <cmath>
#include <map>
#include <string>

#include "../core/memory.hpp"
#include "../core/protocol.hpp"

using namespace sc;

extern "C" {
void t_motor_speed(uint8_t* o, int id, int rpm) { motor_speed(o, static_cast<uint8_t>(id), static_cast<int16_t>(rpm)); }
void t_motor_brake(uint8_t* o, int id) { motor_brake(o, static_cast<uint8_t>(id)); }

struct Remember { Config cfg; Memory memory{cfg}; };
Remember* mem_new() { return new Remember; }
void mem_free(Remember* r) { delete r; }
void mem_add(Remember* r, int sensor, double x, double y, double z) {
  r->memory.add(sensor, {static_cast<float>(x), static_cast<float>(y), static_cast<float>(z)});
}
// A picture of a flat wall at x. Every other zone says `raw`: all of them if x is 0, or all but one column.
void mem_look(Remember* r, int sensor, double x, int raw, int column) {
  uint16_t mm[kZones];
  Memory::Point at[kZones] = {};
  bool obstacle[kZones] = {};
  const DepthCfg& c = r->cfg.depth[sensor];
  const double pitch = c.pitch_deg * M_PI / 180;
  for (int i = 0; i < kZones; i++) {
    const double te = tan((3.5 - i / 8) * 5.625 * M_PI / 180), ta = tan((3.5 - i % 8) * 5.625 * M_PI / 180);
    const bool wall = x > 0 && (column < 0 || i % 8 == column);
    const double d = wall ? (x - c.x) / (cos(pitch) - te * sin(pitch)) : 0, z = c.z + d * (sin(pitch) + te * cos(pitch));
    mm[i] = wall ? static_cast<uint16_t>(d) : static_cast<uint16_t>(raw);
    at[i] = {static_cast<float>(x), static_cast<float>(c.y + d * ta), static_cast<float>(z)};
    obstacle[i] = wall && z > r->cfg.obstacle_low && z < r->cfg.obstacle_high;
  }
  r->memory.look(sensor, mm, at, obstacle);
}
void mem_carry(Remember* r, double left, double right) { r->memory.carry(static_cast<float>(left), static_cast<float>(right)); }
double mem_room(Remember* r, double v, double w, int* in_view) {
  const Memory::Room room = r->memory.room(static_cast<float>(v), static_cast<float>(w));
  *in_view = room.in_view;
  return room.mm;
}
int mem_count(Remember* r) { return r->memory.count(); }

int t_crc8(const uint8_t* b, int n) { return crc8_maxim(b, n); }

// A number from config.hpp, by its name there, so that tests don't repeat it. Nothing for a name that it doesn't know.
double cfg_get(const char* name) {
  static const Config c;
#define SAME(name) {#name, c.name}
  static const std::map<std::string, double> numbers = {
      SAME(v_forward), SAME(v_creep), SAME(v_reverse), SAME(v_recover), SAME(recover_mm),
      SAME(bumper_front), SAME(bumper_half_width), SAME(sides_back), SAME(body_back), SAME(body_half_width),
      SAME(tail_back), SAME(tail_half_width), SAME(caster_x), SAME(caster_trail), SAME(mass_kg),
      SAME(link_timeout), SAME(floor_timeout), SAME(floor_misses), SAME(depth_timeout), SAME(motor_timeout), SAME(push_amps),
      SAME(standoff), SAME(obstacle_low), SAME(obstacle_high), SAME(tell_within), SAME(remember_within), SAME(forget_after),
      SAME(floor_beam_deg),
      {"front_x", c.floor[0].x}, {"front_baseline", c.floor[0].baseline_mm}, {"tail_x", c.floor[4].x},
  };
#undef SAME
  const auto found = numbers.find(name);
  return found == numbers.end() ? NAN : found->second;
}
}
