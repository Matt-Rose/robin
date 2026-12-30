// A small physical world around the real Controller, with a C interface for pytest.
// 1 ms steps. Where the hardware's behaviour is unknown, it takes the unkind assumption:
// motors keep their last speed if they stop hearing commands, and a drop sensor goes on
// reporting floor until its whole beam is past the edge.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <deque>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../core/controller.hpp"

using namespace sc;

namespace {
struct V { double x, y; };

struct Motor {
  int id; double side;        // side: +1 left, -1 right (y sign and mounting mirror)
  double v = 0;               // rim speed, + forwards, mm/s
  double over = 0;            // the floor's speed under it. The same, unless it slides
  double target = 0;          // rpm as the motor sees it
  bool braking = false, awake = false;
  double boot = 0, turns = 0;
  double amps = 0;            // that turn it, + forwards
};

struct Reply { double due; std::vector<uint8_t> bytes; };

uint8_t crc_table_free(const uint8_t* p, int n) {  // written apart from the core's own
  uint8_t r = 0;
  for (int i = 0; i < n; i++)
    for (int b = 0; b < 8; b++) {
      const bool mix = ((r ^ (p[i] >> b)) & 1) != 0;
      r >>= 1;
      if (mix) r ^= 0x8C;
    }
  return r;
}
}  // namespace

// The relay: pump_high is how long the pump holds with its pin stuck high. pump_shorted: a steady high pin
// holds the relay for ever. rail_falls: mV the motors' supply loses each ms once the contact opens. sag and
// regen: mV, while driving and while braking. sense: 1 the wire reads 0 V, 2 it reads full scale.
// post: an upright, round obstacle, post_w across. A depth zone sees it if it fills post_share of the zone's
// width, which is a guess. Only the bumper's bar can touch it: the rest of the body isn't modelled. post_from: its
// foot is this high up, so a bar or a shelf. post_fades: nearer than this, its echo can't be trusted.
// slip: how much further a wheel turns than it carries him, as a fraction. depth_noise: mm, each way, on every zone.
// grip_left, grip_right: mm/s^2, the most that the floor can change his speed by at that wheel. Past it, the wheel slides.
// push_back: N for each mm that he's in something of the room's, which it pushes him back with. 0: he goes through it, and so he
// does while his motors have no power. strip_x, strip_h: a strip across a doorway, that his wheels climb. drag: A that a wheel
// needs just to turn: about 0.2 on carpet. amps_noise: A, each way, on what a motor reports.
// dark_from: floor beyond this x returns nothing to any sensor. noise: mm, drop sensors.
// relay_close: ms from the first pulse to the contact closing. hold_builds: ms after closing until
// relay_hold is reached, evenly from nothing. hang_main: 1 frozen, 2 pin stuck high, 3 pin stuck low.
// only_motor: 1 left, 2 right: motor_error, motor_mode and motor_deaf are that one's alone. miss_part: one reading in
// ten from this part never comes (Part in controller.hpp). depth_restarts: a dead depth sensor is restarted, as the
// firmware does it, 2 s in every 3, and nothing else can be read meanwhile. 2: that hangs, for 20 s at a time.
// hand_on: a hand held up close, at hand_mm, in one corner of one depth sensor's view (Part): hand_row and hand_col are 0 or 1,
// top and left first, as the robot sees it. mount_up, mount_down: how each depth sensor's board is really turned: 1 transposed, 2 rows
// flipped, 4 columns flipped, added up. -1: as config.hpp says.
// no_5v: the 5 V that the sensors, the lights and the relay's driver share is gone. When it's back the sensors have forgotten
// their settings, and the firmware sets them up again one by one. dead_drops: all eight drop sensors and the battery's, which share
// a bus. dead_depths: both depth sensors. sleepy: a drop sensor that has forgotten its settings says nothing, instead of seeing no floor.
// battery_ma: positive flows out of the battery, negative charges it.
// The knobs tests can turn, with their normal values.
#define KNOBS(X) \
  X(edge_on, 0) X(edge_nx, 1) X(edge_ny, 0) X(edge_d, 1e9) \
  X(edge_drop, 180) X(rug_on, 0) X(rug_x0, 0) X(rug_x1, 0) \
  X(rug_h, 0) X(wall_on, 0) X(wall_x, 1e9) X(wall_h, 400) \
  X(wall_unseen, 0) X(post_on, 0) X(post_x, 1e9) X(post_y, 0) X(post_w, 60) \
  X(post_h, 700) X(post_from, 0) X(post_fades, 0) X(post_share, 0.25) X(dark_from, 1e9) X(noise, 1.5) X(brake, 1500) \
  X(coast, 196) X(track_tau, 40) X(motor_boot, 300) X(floor_period, 29) \
  X(floor_lag, 20) X(depth_period, 67) X(depth_lag, 20) X(relay_hold, 250) \
  X(pump_hold, 40) X(pump_high, 200) X(relay_close, 0) X(hold_builds, 500) X(relay_welded, 0) X(button, 0) X(charger, 0) \
  X(bump_left, 0) X(bump_right, 0) X(cut_rs485_left, 0) X(cut_rs485_right, 0) \
  X(rs485_noise, 0) X(motor_error, 0) X(motor_mode, 2) X(motor_deaf, 0) \
  X(slip_left, 0) X(slip_right, 0) X(grip_left, 1e9) X(grip_right, 1e9) X(depth_noise, 0) \
  X(push_back, 5) X(strip_x, 1e9) X(strip_h, 0) X(drag, 0.2) X(amps_noise, 0.05) X(dead_floor, -1) X(blind_floor, -1) X(dead_depth, -1) X(hang_main, 0) \
  X(hang_sensors, 0) X(watchdog, 1) X(stall_ms, 0) \
  X(pump_shorted, 0) X(rail_falls, 100) X(sag, 300) X(regen, 300) X(sense, 0) \
  X(no_5v, 0) X(dead_drops, 0) X(dead_depths, 0) X(sleepy, 0) X(battery_mv, 13200) X(battery_ma, 700) X(dead_battery, 0) X(only_motor, 0) X(miss_part, -1) X(depth_restarts, 0) \
  X(hand_on, -1) X(hand_row, 0) X(hand_col, 0) X(hand_mm, 150) X(mount_up, -1) X(mount_down, -1)
struct Knobs {
#define X(name, value) double name = value;
  KNOBS(X)
#undef X
  double* find(const std::string& n) {
#define X(name, value) if (n == #name) return &name;
    KNOBS(X)
#undef X
    return nullptr;
  }
};

struct Sim {
  Config cfg;
  std::unique_ptr<Controller> ctl;
  Knobs p;
  double t = 0;                     // ms since power-on
  uint32_t clock0 = 0;              // offset of the controller's clock

  V pos{0, 0}; double th = 0;       // axle centre, heading
  double cast_x = -1, cast_y = 0;   // unit vector from swivel to caster contact, body frame
  Motor m[2]{{1, +1}, {2, -1}};
  bool pin = false, last_pin = false, contact = false;
  double pump = 0, coil_hold = 0, coil_on = 0, closed_for = 0, rail = 0;
  uint8_t bad_releases = 0;         // what the Pico keeps where a crash can't reach it
  std::deque<Reply> bus;
  uint8_t asked[kMotorFrame] = {}; double asked_at = -1;  // the last request, for the bench's simulator
  std::vector<uint8_t> pi_in, pi_out, motor_rx;
  FloorIn floor[kFloor]{}; double floor_next[kFloor]; std::deque<std::pair<double, FloorIn>> floor_pipe[kFloor];
  DepthIn depth[kDepth]{}; double depth_next[kDepth]; std::deque<std::pair<double, DepthIn>> depth_pipe[kDepth];
  BatteryIn battery{}; double battery_next = 0;
  Rgb lights[kLights]{};      // what the strip shows: it keeps the last thing it was sent
  double hung_for = 0, reset_at = -1;
  double sensors_ready = 0;
  uint32_t rng = 1;
  double overrun = -1e9, worst_wheel = -1e9, worst_caster = -1e9;  // furthest contact past the edge
  double first_seen = -1;    // how far ahead of the bumper the post was when a depth sensor first saw it
  double hit = 0;            // deepest the bumper went into an obstacle
  std::map<int, double> touched;  // the room's things that any of him has been in, by number, and how deep at worst
  double travel = 0, moving_since_mark = 0;
  int resets = 0;
  int turn[kParts] = {};     // for miss_part
  uint8_t boots = 0;
  double dead_since = -1;    // the depth sensor
  bool drained = false;              // the relay's hold, by a dip
  bool forgot[kMotorPart] = {};      // this sensor lost its power, and nobody has set it up since
  double noticed[kMotorPart] = {};   // when the firmware sees that it's silent
  int busy_on = -1; double busy_since = 0; bool cut_short = false;  // what's being set up, and whether its power went meanwhile

  double rnd() { rng = rng * 1664525u + 1013904223u; return (rng >> 8) / 16777216.0; }

  Sim() {
    for (int i = 0; i < kFloor; i++) floor_next[i] = 3 * i;
    for (int i = 0; i < kDepth; i++) depth_next[i] = 10 + 30 * i;
  }

  // ---- world ----
  // The room, from test/room.py, which says what each number means. A wall has no radius, and a leg's ends are the same.
  struct Piece { V a, b; double radius, bottom, top; int thing; bool pressing; };
  struct Step { V a, b; double drop; };
  std::vector<Piece> pieces;
  std::vector<Step> steps;

  // How far over the step it is, square to it. Below 0: on the upper floor. Beside the step's ends it's nowhere near.
  static double over(const Step& s, V w) {
    const double dx = s.b.x - s.a.x, dy = s.b.y - s.a.y, length = hypot(dx, dy);
    const double along = ((w.x - s.a.x) * dx + (w.y - s.a.y) * dy) / length;
    if (along < 0 || along > length) return -1e9;
    return ((w.x - s.a.x) * dy - (w.y - s.a.y) * dx) / length;
  }
  V own(V w) {  // in the robot's frame
    const double dx = w.x - pos.x, dy = w.y - pos.y;
    return {dx * cos(th) + dy * sin(th), dy * cos(th) - dx * sin(th)};
  }
  // Is any of it in this box, in the robot's frame? Then how far he'd have to move to be free of it, back or to a side, from
  // which y to which it is, how far he'd have to go forward instead, or straight back, and the ends of what's in him.
  struct Inside { double deep = 0, low = 1e9, high = -1e9, ahead = 1e9, behind = 1e9; V a{0, 0}, b{0, 0}; explicit operator bool() const { return deep > 0; } };
  Inside inside(const Piece& p, double back, double front, double half) {
    Inside found;
    const V a = own(p.a), b = own(p.b);
    if (p.radius > 0) {
      const double dx = a.x - std::clamp(a.x, back, front), dy = a.y - std::clamp(a.y, -half, half);
      const double out = hypot(dx, dy), least = std::min({a.x - back, front - a.x, half - fabs(a.y)});
      const double deep = p.radius + (out > 0 ? -out : least);
      if (deep > 0) {
        const V at{std::clamp(a.x, back, front), std::clamp(a.y, -half, half)};
        found = {deep, a.y, a.y, a.x - back + p.radius, front - a.x + p.radius, at, at};
      }
      return found;
    }
    double from = 0, to = 1;  // of the way from a to b
    const double dx = b.x - a.x, dy = b.y - a.y;
    const double heading_in[4] = {-dx, dx, -dy, dy}, away[4] = {a.x - back, front - a.x, a.y + half, half - a.y};
    for (int i = 0; i < 4; i++) {
      if (heading_in[i] == 0) { if (away[i] <= 0) return found; continue; }
      const double at = away[i] / heading_in[i];
      if (heading_in[i] < 0) from = std::max(from, at); else to = std::min(to, at);
    }
    if (from >= to) return found;
    const V p0{a.x + from * dx, a.y + from * dy}, p1{a.x + to * dx, a.y + to * dy};
    const double low = std::min(p0.y, p1.y), high = std::max(p0.y, p1.y);
    return {std::min({front - std::min(p0.x, p1.x), half - low, half + high}), low, high, std::max(p0.x, p1.x) - back, front - std::min(p0.x, p1.x), p0, p1};
  }
  // Where it presses on one of his boxes: how far he'd have to move to be free of it, the shortest way, which way that is, and
  // the middle of where it presses. All in his frame.
  struct Press { double deep = 0; V way{0, 0}, at{0, 0}; };
  Press pressing(const Piece& p, double back, double front, double half) {
    const Inside in = inside(p, back, front, half);
    if (!in) return {};
    if (p.radius > 0) {
      const V a = own(p.a), off{in.a.x - a.x, in.a.y - a.y};
      if (const double out = hypot(off.x, off.y); out > 0) return {in.deep, {off.x / out, off.y / out}, in.a};
    }
    // Straight out by one of his four sides.
    const double r = p.radius, right = half - in.low + r, left = half + in.high + r;
    const double least = std::min({right, left, in.ahead, in.behind});
    const V way = least == right ? V{0, -1} : least == left ? V{0, 1} : least == in.ahead ? V{1, 0} : V{-1, 0};
    const auto out = [&](V v) { return way.y < 0 ? half - v.y : way.y > 0 ? half + v.y : way.x > 0 ? v.x - back : front - v.x; };
    // It presses hardest where it's deepest, and evenly less towards its other end. So a wall straightens him up.
    const double d0 = out(in.a), d1 = out(in.b), all = d0 + d1;
    const auto middle = [&](double v0, double v1) { return all > 0 ? (v0 * (2 * d0 + d1) + v1 * (d0 + 2 * d1)) / (3 * all) : (v0 + v1) / 2; };
    Press best{least, way, {middle(in.a.x, in.b.x), middle(in.a.y, in.b.y)}};
    if (p.radius > 0) return best;
    // Or square to the wall, on either side of it, if a corner of his is what's through it. Only what's beside the wall counts.
    const V a = own(p.a), b = own(p.b);
    const double length = hypot(b.x - a.x, b.y - a.y);
    const V along{(b.x - a.x) / length, (b.y - a.y) / length};
    for (const double s : {+1.0, -1.0}) {
      const V from{-along.y * s, along.x * s};  // from the wall into what's through it
      std::vector<V> part{{back, -half}, {front, -half}, {front, half}, {back, half}};
      const auto cut = [&part](V n, double least_n) {  // keeps what's at least that far along n
        std::vector<V> kept;
        for (size_t i = 0; i < part.size(); i++) {
          const V u = part[i], v = part[(i + 1) % part.size()];
          const double du = u.x * n.x + u.y * n.y - least_n, dv = v.x * n.x + v.y * n.y - least_n;
          if (du >= 0) kept.push_back(u);
          if ((du > 0 && dv < 0) || (du < 0 && dv > 0)) kept.push_back({u.x + (v.x - u.x) * du / (du - dv), u.y + (v.y - u.y) * du / (du - dv)});
        }
        part = kept;
      };
      const double line = a.x * from.x + a.y * from.y;
      cut(from, line);
      cut(along, a.x * along.x + a.y * along.y);
      cut({-along.x, -along.y}, -(b.x * along.x + b.y * along.y));
      double deep = 0, area = 0;
      V mid{0, 0};
      for (size_t i = 0; i < part.size(); i++) {
        const V u = part[i], v = part[(i + 1) % part.size()];
        const double twice = u.x * v.y - v.x * u.y;
        deep = std::max(deep, u.x * from.x + u.y * from.y - line);
        area += twice; mid.x += (u.x + v.x) * twice / 3; mid.y += (u.y + v.y) * twice / 3;
      }
      if (area > 1e-9 && deep < best.deep) best = {deep, {-from.x, -from.y}, {mid.x / area, mid.y / area}};
    }
    return best;
  }
  // The same for all of him: where it's deepest. His outline's boxes are in line, so each may as well begin at his front: then
  // no seam between two of them looks like a way out.
  Press pressing(const Piece& p) {
    if (p.bottom > cfg.obstacle_high) return {};  // he takes it that he fits under that
    if (!inside(p, -cfg.tail_back, cfg.bumper_front, cfg.bumper_half_width)) return {};
    Press worst;
    for (const auto& [back, half] : {std::pair{cfg.sides_back, cfg.bumper_half_width}, {cfg.body_back, cfg.body_half_width},
                                     {cfg.tail_back, cfg.tail_half_width}})
      if (const Press one = pressing(p, -back, cfg.bumper_front, half); one.deep > worst.deep) worst = one;
    return worst;
  }
  // What the room's things do to each wheel by pushing back: mm/s^2, + forwards. His tyres don't slide sideways, so that part
  // of a push only turns him, and one wheel is half of him.
  struct Load { double left = 0, right = 0; };
  Load pushed_back() {
    Load load;
    for (const Piece& it : pieces) {
      const Press on = pressing(it);
      const double force = p.push_back * on.deep, each = 1000 / (cfg.mass_kg / 2);  // N, and N to mm/s^2
      const double turning = (on.at.x * on.way.y - on.at.y * on.way.x) * force;
      load.left += (on.way.x * force / 2 - turning / cfg.track) * each;
      load.right += (on.way.x * force / 2 + turning / cfg.track) * each;
    }
    return load;
  }
  // A wheel climbing a strip's edge, with 19 N on it (hardware's guess): what holds it back, mm/s^2.
  double climbing(int side) {
    const double r = cfg.wheel_radius, up = r - p.strip_h, reach = sqrt(r * r - up * up), to = p.strip_x - wheel(side).x;
    if (p.strip_h <= 0 || to <= 0 || to > reach) return 0;
    return -19 * to / sqrt(r * r - to * to) * 1000 / (cfg.mass_kg / 2);
  }
  // The bumper is pressed by what meets its bar, and stays so while that's still between the bar's face and his wheels.
  void press(bool& left, bool& right) {
    for (Piece& p : pieces) {
      if (p.bottom > cfg.bumper_high || p.top < cfg.bumper_low) continue;
      const Inside bar = inside(p, cfg.bumper_front - cfg.bumper_thick, cfg.bumper_front, cfg.bumper_half_width);
      const Inside body = inside(p, 0, cfg.bumper_front, cfg.bumper_half_width);
      p.pressing = bar || (p.pressing && body);
      if (!p.pressing) continue;
      left |= body.high > -80;
      right |= body.low < 80;
    }
  }
  double past_edge(V w) { return p.edge_on ? w.x * p.edge_nx + w.y * p.edge_ny - p.edge_d : -1e9; }
  double ground(V w) {
    if (past_edge(w) > 0) return -p.edge_drop;
    double drop = 0;
    for (const Step& s : steps) if (over(s, w) > 0) drop = std::max(drop, s.drop);
    if (drop > 0) return -drop;
    if (p.rug_on && w.x > p.rug_x0 && w.x < p.rug_x1) return p.rug_h;
    return 0;
  }
  V world(double x, double y) { return {pos.x + x * cos(th) - y * sin(th), pos.y + x * sin(th) + y * cos(th)}; }

  V wheel(int side) { return world(0, side * cfg.track / 2); }
  V caster() { return world(cfg.caster_x + cfg.caster_trail * cast_x, cfg.caster_trail * cast_y); }
  V bumper_end(int side) { return world(cfg.bumper_front, side * cfg.bumper_half_width); }

  V post() { return own({p.post_x, p.post_y}); }  // its centre, in the robot's frame
  double post_hit() {  // how deep the bumper's bar is in it. Negative: the gap between them
    if (p.post_from > cfg.bumper_high) return -1;
    const V c = post();
    const double front = cfg.bumper_front, half = cfg.bumper_half_width;
    const double dx = c.x - std::clamp(c.x, front - cfg.bumper_thick, front), dy = c.y - std::clamp(c.y, -half, half);
    return p.post_w / 2 - hypot(dx, dy);
  }
  // What one zone reports for something upright, 0 if it doesn't see it. ux, uz: per mm of reported distance.
  double seen(const Piece& it, const DepthCfg& c, double ux, double uz, double column) {
    const V at = own(it.a), end = own(it.b);
    const double r = it.radius, ox = c.x - at.x, oy = c.y - at.y, ex = end.x - at.x, ey = end.y - at.y;
    double nearest = 1e9;
    int filled = 0;
    constexpr int kSlices = 16;
    for (int k = 0; k < kSlices; k++) {
      const double uy = tan((column + (k - (kSlices - 1) / 2.0) / kSlices) * 5.625 * M_PI / 180);
      double d;
      if (r > 0) {
        const double a = ux * ux + uy * uy, b = ox * ux + oy * uy, q = b * b - a * (ox * ox + oy * oy - r * r);
        if (q < 0) continue;
        d = (-b - sqrt(q)) / a;
      } else {
        const double across = ux * ey - uy * ex, share = (ux * oy - uy * ox) / across;
        if (across == 0 || share < 0 || share > 1) continue;
        d = (ox * -ey + oy * ex) / across;
      }
      const double z = c.z + d * uz;
      if (d < 20 || d > 3500 || z < it.bottom || z > it.top) continue;
      filled++;
      nearest = std::min(nearest, d);
    }
    return filled > 0 && filled >= p.post_share * kSlices ? nearest : 0;
  }

  // Body height above flat floor at body x, from the rug under wheels and caster.
  double lift(double x) {
    const double front = (std::max(0.0, ground(wheel(+1))) + std::max(0.0, ground(wheel(-1)))) / 2;
    const double rear = std::max(0.0, ground(caster()));
    return front + (rear - front) * (x / cfg.caster_x);
  }

  FloorIn read_floor(int i) {
    const FloorCfg& c = cfg.floor[i];
    const double h = c.baseline_mm, r = h * tan(cfg.floor_beam_deg * M_PI / 180);
    double best = 1e9;
    for (int a = 0; a < 9; a++) {
      const double rr = a == 8 ? 0 : r;
      const V w = world(c.x + rr * cos(a * M_PI / 4), c.y + rr * sin(a * M_PI / 4));
      best = std::min(best, h + lift(c.x) - ground(w));
    }
    FloorIn f{0, true, 0};
    if (world(c.x, c.y).x > p.dark_from || best > 1200 || p.blind_floor == i) f.valid = false;
    else f.mm = static_cast<uint16_t>(std::max(0.0, best + (rnd() * 2 - 1) * p.noise * 2));
    return f;
  }

  DepthIn read_depth(int s) {
    DepthIn f{};
    const DepthCfg& c = cfg.depth[s];
    const double sp = sin(c.pitch_deg * M_PI / 180), cp = cos(c.pitch_deg * M_PI / 180);
    for (int i = 0; i < 64; i++) {
      const double te = tan((3.5 - i / 8) * 5.625 * M_PI / 180), ta = tan((3.5 - i % 8) * 5.625 * M_PI / 180);
      for (double d = 20; d < 3500; d += d < 700 ? 5 : 20) {
        const double x = c.x + d * (cp - te * sp), y = c.y + d * ta, z = c.z + d * (sp + te * cp);
        const V w = world(x, y);
        const bool bumper = x > cfg.bumper_front - cfg.bumper_thick && x < cfg.bumper_front &&
                            fabs(y) < cfg.bumper_half_width && z > cfg.bumper_low && z < cfg.bumper_high;
        const bool wall = p.wall_on && !p.wall_unseen && w.x > p.wall_x && z < p.wall_h;
        if (bumper || wall) { f.mm[i] = static_cast<uint16_t>(d); break; }
        if (z <= ground(w)) { if (w.x <= p.dark_from) f.mm[i] = static_cast<uint16_t>(d); break; }
      }
      const V foot{p.post_x, p.post_y};
      const double ux = cp - te * sp, uz = sp + te * cp, column = 3.5 - i % 8;
      const double post = p.post_on ? seen({foot, foot, p.post_w / 2, p.post_from, p.post_h, 0, false}, c, ux, uz, column) : 0;
      double nearest = f.mm[i] > 0 ? f.mm[i] : 1e9;
      if (post > 0 && post < nearest) {
        nearest = post;
        f.mm[i] = post < p.post_fades ? kUnsure : static_cast<uint16_t>(post);
        if (first_seen < 0) first_seen = this->post().x - p.post_w / 2 - cfg.bumper_front;
      }
      for (const Piece& it : pieces) {
        const double mm = seen(it, c, ux, uz, column);
        if (mm <= 0 || mm >= nearest) continue;
        nearest = mm;
        f.mm[i] = static_cast<uint16_t>(mm);
      }
      if (f.mm[i] > 0 && f.mm[i] != kUnsure && p.depth_noise > 0)
        f.mm[i] = static_cast<uint16_t>(std::max(1.0, f.mm[i] + (rnd() * 2 - 1) * p.depth_noise));
      if (p.hand_on == kDepthPart + s && (i / 8 < 3) == (p.hand_row == 0) && (i / 8 < 3 || i / 8 > 4) &&
          (i % 8 < 3) == (p.hand_col == 0) && (i % 8 < 3 || i % 8 > 4))
        f.mm[i] = static_cast<uint16_t>(p.hand_mm);
    }
    return as_mounted(s, f);
  }
  // That was as he'd see it. This is the order in which the sensor gives it. Written apart from DepthCfg::zone().
  DepthIn as_mounted(int s, const DepthIn& seen) {
    const DepthCfg& c = cfg.depth[s];
    const int turned = static_cast<int>(s == 0 ? p.mount_up : p.mount_down);
    const int how = turned >= 0 ? turned : c.transpose + 2 * c.flip_rows + 4 * c.flip_cols;
    DepthIn f = seen;
    for (int i = 0; i < 64; i++) {
      int row = i / 8, col = i % 8;
      if (how & 1) std::swap(row, col);
      if (how & 2) row = 7 - row;
      if (how & 4) col = 7 - col;
      f.mm[i] = seen.mm[row * 8 + col];
    }
    return f;
  }

  bool misses(int part) { return part == p.miss_part && ++turn[part] % 10 == 0; }
  bool is_faulty(const Motor& w) { return p.only_motor == 0 || p.only_motor == w.id; }
  int setting_up() {
    if (busy_on >= 0) return busy_on;
    const bool ever = p.depth_restarts != 0 && p.dead_depth >= 0;
    if (!ever) { dead_since = -1; return -1; }
    if (dead_since < 0) dead_since = t;
    const double since = t - dead_since;
    const bool now = p.depth_restarts == 2 ? fmod(since, 20000) >= 5 : since >= 2000 && fmod(since - 2000, 3000) < 2000;
    return now ? kDepthPart + static_cast<int>(p.dead_depth) : -1;
  }

  // What firmware/sensors.cpp does about sensors that lost their power, as test/unit/test_safety_sensors.py shows it. True if
  // it's too busy to read any.
  bool wake_sensors() {
    const bool deep = busy_on >= kDepthPart;
    if (p.no_5v) {
      for (int i = 0; i < kMotorPart; i++) {
        if (!forgot[i]) noticed[i] = t + (i < kDepthPart ? 1000 : 2000);
        forgot[i] = true;
      }
      for (auto& q : floor_pipe) q.clear();
      for (auto& q : depth_pipe) q.clear();
      cut_short = deep;
      if (deep && t - busy_since < 20000) return true;  // ST's start-up waits for an answer for ever, until core 1 is started again
      busy_on = -1;
      return true;
    }
    if (busy_on >= 0 && deep && cut_short) {
      if (t - busy_since < 20000) return true;
      cut_short = false;
      busy_on = -1;
    }
    if (busy_on >= 0) {
      if (t < busy_since + (deep ? 2000 : 250)) return true;
      forgot[busy_on] = false;
      busy_on = -1;
    }
    forgot[kBatteryPart] = false;
    for (int k = 0; k < kBatteryPart; k++) {
      const int i = k < kDepth ? kDepthPart + k : k - kDepth;  // the depth sensors first
      if (!forgot[i] || t < noticed[i]) continue;
      busy_on = i;
      busy_since = t;
      return true;
    }
    return false;
  }

  void sense() {
    if (p.hang_sensors || t < sensors_ready || wake_sensors() || setting_up() >= 0) return;
    if (t >= battery_next && !p.dead_battery && !p.dead_drops) {
      battery_next = t + 200;
      if (!misses(kBatteryPart))
        battery = {static_cast<uint8_t>(battery.count + 1), static_cast<uint16_t>(p.battery_mv), static_cast<int16_t>(p.battery_ma)};
    }
    for (int i = 0; i < kFloor; i++) {
      if (t >= floor_next[i]) {
        floor_next[i] = t + p.floor_period;
        if (cfg.floor[i].fitted && p.dead_floor != i && !p.dead_drops && !(forgot[i] && p.sleepy) && !misses(kFloorPart + i))
          floor_pipe[i].push_back({t + p.floor_lag, forgot[i] ? FloorIn{0, false, 0} : read_floor(i)});
      }
      while (!floor_pipe[i].empty() && floor_pipe[i].front().first <= t) {
        const uint8_t n = floor[i].count + 1;
        floor[i] = floor_pipe[i].front().second;
        floor[i].count = n;
        floor_pipe[i].pop_front();
      }
    }
    for (int i = 0; i < kDepth; i++) {
      if (t >= depth_next[i]) {
        depth_next[i] = t + p.depth_period;
        if (cfg.depth[i].fitted && p.dead_depth != i && !p.dead_depths && !forgot[kDepthPart + i] && !misses(kDepthPart + i)) depth_pipe[i].push_back({t + p.depth_lag, read_depth(i)});
      }
      while (!depth_pipe[i].empty() && depth_pipe[i].front().first <= t) {
        const uint8_t n = depth[i].count + 1;
        depth[i] = depth_pipe[i].front().second;
        depth[i].count = n;
        depth_pipe[i].pop_front();
      }
    }
  }

  // ---- power and motors ----
  void electrics() {
    // Pump: only edges charge it. A pin stuck high or low lets it drain.
    if (pin != last_pin) pump = pin ? std::max(p.pump_hold, p.pump_high) : p.pump_hold;
    last_pin = pin;
    pump = p.no_5v ? 0 : pump - 1;  // its level shifter has no power. Whatever charge the pump still has isn't counted on
    const bool driven = (pump > 0 || (p.pump_shorted && pin)) && !p.button && !p.charger;
    const double built = p.hold_builds > 0 ? std::min(1.0, closed_for / p.hold_builds) : 1;
    coil_on = driven ? coil_on + 1 : 0;
    const double full = contact || coil_on > p.relay_close ? std::max(1.0, p.relay_hold * built) : 0;
    if (p.no_5v) drained = true;  // and it takes 0.3 s to charge from empty (a guess)
    if (driven) coil_hold = drained ? std::min(full, std::max(0.0, coil_hold) + full / 300) : full;
    if (driven && coil_hold >= full) drained = false;
    if (!driven) coil_hold -= 1;
    contact = coil_hold > 0 || p.relay_welded;
    closed_for = contact ? closed_for + 1 : 0;
    double supply = p.battery_mv;
    if (m[0].awake && fabs(m[0].v) + fabs(m[1].v) > 10) supply += m[0].braking ? p.regen : -p.sag;
    rail = contact ? rail + (supply - rail) / 2 : std::max(0.0, rail - p.rail_falls);
    for (auto& w : m) {
      w.boot = contact ? w.boot + 1 : 0;
      const bool awake = w.boot > p.motor_boot;
      if (awake && !w.awake) { w.target = 0; w.braking = false; }
      w.awake = awake;
    }
  }
  uint16_t read_rail() {
    if (p.sense != 0) return p.sense == 1 ? 0 : 18300;
    return static_cast<uint16_t>(std::max(0.0, rail + (rnd() - 0.5) * 30));
  }
  bool cut(const Motor& w) { return (w.id == 1 ? p.cut_rs485_left : p.cut_rs485_right) != 0; }

  void on_bus(const uint8_t* f) {  // motors hear a request
    memcpy(asked, f, sizeof asked);
    asked_at = t;
    for (auto& w : m) {
      if (!w.awake || cut(w) || f[0] != w.id || crc_table_free(f, 9) != f[9]) continue;
      const int mode = is_faulty(w) ? static_cast<int>(p.motor_mode) : 2;
      if (f[1] == 0x64 && !(p.motor_deaf && is_faulty(w))) {
        w.target = static_cast<int16_t>((f[2] << 8) | f[3]);
        w.braking = f[7] == 0xFF && mode == 2;
      }
      const int16_t rpm = static_cast<int16_t>(lround(w.side * w.v * 60 / (2 * M_PI * cfg.wheel_radius)));
      double turn = fmod(w.side * w.turns, 1.0);
      if (turn < 0) turn += 1;
      const uint16_t at = static_cast<uint16_t>(turn * 32767);
      if (misses(kMotorPart + w.id - 1)) continue;
      const auto amps = static_cast<int16_t>(lround(w.side * (w.amps + (rnd() - 0.5) * 2 * p.amps_noise) * 32767 / 8));
      std::vector<uint8_t> r = {f[0], static_cast<uint8_t>(mode), static_cast<uint8_t>(amps >> 8), static_cast<uint8_t>(amps),
                                static_cast<uint8_t>(rpm >> 8), static_cast<uint8_t>(rpm),
                                static_cast<uint8_t>(at >> 8), static_cast<uint8_t>(at),
                                static_cast<uint8_t>(is_faulty(w) ? p.motor_error : 0), 0};
      r[9] = crc_table_free(r.data(), 9);
      for (auto& b : r) if (rnd() < p.rs485_noise) b ^= static_cast<uint8_t>(1 + rnd() * 255);
      bus.push_back({t + 2, r});
    }
  }

  void move() {
    const Load back = p.push_back > 0 ? pushed_back() : Load{};
    const double newtons = 0.75 / (cfg.wheel_radius / 1000), each = 1000 / (cfg.mass_kg / 2);  // for each A (maker), and mm/s^2 for each N
    for (auto& w : m) {
      if (!w.awake) w.v -= std::copysign(std::min(fabs(w.v), p.coast / 1000), w.v);
      else if (w.braking) w.v -= std::copysign(std::min(fabs(w.v), p.brake / 1000), w.v);
      else w.v += (w.side * w.target * 2 * M_PI * cfg.wheel_radius / 60 - w.v) / p.track_tau;
      const double load = w.awake ? ((w.id == 1 ? back.left : back.right) + climbing(w.id == 1 ? +1 : -1)) / 1000 : 0;
      const double grip = (w.id == 1 ? p.grip_left : p.grip_right) / 1000, strongest = 2.7 * newtons * each / 1000;  // its stall
      const double needs = w.v - w.over - load;  // of the floor, to keep up with the wheel
      const double gets = std::clamp(needs, -std::min(grip, strongest), std::min(grip, strongest));
      w.over += gets + load;
      if (gets == needs) w.over = w.v;
      else if (strongest < grip) w.v = w.over;  // it can't turn any faster than he goes
      const double works = w.awake ? gets * 1000 / each / newtons + (fabs(w.v) > 1 ? std::copysign(p.drag, w.v) : 0) : 0;
      w.amps += (works - w.amps) / 20;
      w.turns += w.v * (1 + (w.id == 1 ? p.slip_left : p.slip_right)) / 1000 / (2 * M_PI * cfg.wheel_radius);
    }
    const double v = (m[0].over + m[1].over) / 2, om = (m[1].over - m[0].over) / cfg.track;  // mm/s, rad/s
    pos.x += v * cos(th) / 1000;
    pos.y += v * sin(th) / 1000;
    th += om / 1000;
    travel += v / 1000;
    moving_since_mark += (fabs(m[0].v) + fabs(m[1].v)) / 2000;
    // Caster: the contact rolls along its own direction, so the swivel drags it into line.
    const double sx = v, sy = om * cfg.caster_x;
    const double psi = -(sx * -cast_y + sy * cast_x) / cfg.caster_trail - om;
    const double a = atan2(cast_y, cast_x) + psi / 1000;
    cast_x = cos(a);
    cast_y = sin(a);
    if (p.edge_on) {
      worst_wheel = std::max({worst_wheel, past_edge(wheel(+1)), past_edge(wheel(-1))});
      worst_caster = std::max(worst_caster, past_edge(caster()));
      overrun = std::max(worst_wheel, worst_caster);
    }
    if (p.wall_on) hit = std::max(hit, std::max(bumper_end(+1).x, bumper_end(-1).x) - p.wall_x);
    if (p.post_on) hit = std::max(hit, post_hit());
    for (const Step& s : steps) {
      worst_wheel = std::max({worst_wheel, over(s, wheel(+1)), over(s, wheel(-1))});
      worst_caster = std::max(worst_caster, over(s, caster()));
      overrun = std::max(worst_wheel, worst_caster);
    }
    for (const Piece& it : pieces) {
      if (const double deep = pressing(it).deep; deep > 0) touched[it.thing] = std::max(touched[it.thing], deep);
      if (it.bottom > cfg.bumper_high || it.top < cfg.bumper_low) continue;
      hit = std::max(hit, inside(it, 0, cfg.bumper_front, cfg.bumper_half_width).deep);
    }
  }

  // ---- the microcontroller ----
  void boot(bool watchdog) {
    if (!watchdog) bad_releases = 0;
    ctl = std::make_unique<Controller>(cfg, watchdog, bad_releases, ++boots);
    pin = false;
    motor_rx.clear();
    pi_in.clear();
  }
  void brain() {
    if (!ctl) {
      if (t >= reset_at) boot(resets > 0);
      return;
    }
    if (p.hang_main || p.stall_ms > 0) {
      if (p.stall_ms > 0) p.stall_ms -= 1;
      if (p.hang_main == 2) pin = true;   // stuck high
      if (p.hang_main == 3) pin = false;  // stuck low
      if (++hung_for > 50 && p.watchdog) {  // reset: pins float, sensors need setting up again
        ctl.reset();
        pin = false;
        resets++;
        reset_at = t + 10;
        sensors_ready = t + 6000;
        clock0 = 0u - static_cast<uint32_t>(reset_at);  // its clock and its readings start again from nothing
        for (auto& f : floor) f = {};
        for (auto& d : depth) d = {};
        for (auto& q : floor_pipe) q.clear();
        for (auto& q : depth_pipe) q.clear();
        battery = {};
        for (auto& f : forgot) f = false;  // sensors_ready is long enough to set them all up
        busy_on = -1;
        if (p.hang_main != 0) p.hang_main = 0;
        p.stall_ms = 0;
        hung_for = 0;
      }
      return;
    }
    hung_for = 0;
    if (static_cast<long>(t) % 5) return;
    Inputs in{};
    in.now_ms = clock0 + static_cast<uint32_t>(t);
    const bool touch = p.post_on && post_hit() > 0;  // near the middle, it presses both switches
    in.bump_left = p.bump_left || (p.wall_on && bumper_end(+1).x > p.wall_x) || (touch && post().y > -80);
    in.bump_right = p.bump_right || (p.wall_on && bumper_end(-1).x > p.wall_x) || (touch && post().y < 80);
    press(in.bump_left, in.bump_right);
    in.stop_button = p.button;
    in.charger = p.charger;
    memcpy(in.floor, floor, sizeof floor);
    memcpy(in.depth, depth, sizeof depth);
    in.battery = battery;
    in.relay_mv = read_rail();
    in.setting_up = setting_up();
    in.pi_rx = pi_in.data(); in.pi_rx_n = pi_in.size();
    in.motor_rx = motor_rx.data(); in.motor_rx_n = motor_rx.size();
    Outputs out{};
    ctl->tick(in, out);
    pi_in.clear();
    motor_rx.clear();
    pin = out.relay_pin;
    bad_releases = ctl->bad_releases();
    if (!p.no_5v) draw_lights(ctl->lights(), in.now_ms, lights);
    on_bus(out.motor_tx);
    pi_out.insert(pi_out.end(), out.pi_tx, out.pi_tx + out.pi_tx_n);
  }

  void step() {
    t += 1;
    if (p.no_5v) memset(lights, 0, sizeof lights);
    sense();
    while (!bus.empty() && bus.front().due <= t) {
      motor_rx.insert(motor_rx.end(), bus.front().bytes.begin(), bus.front().bytes.end());
      bus.pop_front();
    }
    brain();
    electrics();
    move();
  }

  double get(const std::string& n) {
    if (n == "t") return t;
    if (n == "x") return pos.x;
    if (n == "y") return pos.y;
    if (n == "heading") return th;
    if (n == "left") return m[0].v;
    if (n == "right") return m[1].v;
    if (n == "carried") return (m[0].over + m[1].over) / 2;
    if (n == "speed") return std::max(fabs(m[0].v), fabs(m[1].v));
    if (n == "contact") return contact;
    if (n == "rail") return rail;
    if (n == "pin") return pin;
    if (n == "braking") return m[0].braking && m[1].braking;
    if (n == "overrun") return overrun;
    if (n == "wheel_overrun") return worst_wheel;
    if (n == "caster_overrun") return worst_caster;
    if (n == "hit") return hit;
    if (n == "first_seen") return first_seen;
    if (n == "remembered") return ctl ? ctl->remembered() : 0;
    if (n == "travel") return travel;
    if (n == "distance") return moving_since_mark;
    if (n == "resets") return resets;
    if (n == "state") return ctl ? static_cast<int>(ctl->state()) : -1;
    if (n == "hazards") return ctl ? ctl->hazards() : 0;
    if (n == "causes") return ctl ? ctl->causes() : 0;
    if (n == "tolerated") return ctl ? ctl->tolerated() : 0;
    return NAN;
  }
  static void turn_grid(DepthCfg& c, int how) { c.transpose = how & 1; c.flip_rows = how & 2; c.flip_cols = how & 4; }
  bool set(const std::string& n, double v) {
    if (n == "x") pos.x = v;
    else if (n == "y") pos.y = v;
    else if (n == "heading") th = v;
    else if (n == "distance") moving_since_mark = v;
    else if (n == "caster_angle") { cast_x = cos(v); cast_y = sin(v); }
    else if (n == "seed") rng = static_cast<uint32_t>(v) * 2654435761u + 1;
    else if (n == "clock0") clock0 = static_cast<uint32_t>(v);
    else if (n == "cfg.wheel_sensors") cfg.floor[6].fitted = cfg.floor[7].fitted = v != 0;
    else if (n == "cfg.tail_x") cfg.floor[4].x = cfg.floor[5].x = static_cast<float>(v);
    else if (n == "cfg.caster_trail") cfg.caster_trail = static_cast<float>(v);
    else if (n == "cfg.front_x") for (int i = 0; i < 4; i++) cfg.floor[i].x = static_cast<float>(v);
    else if (n == "power_cycle") { boot(false); coil_hold = coil_on = pump = 0; }
    else if (n == "cfg.check_relay") cfg.check_relay = v != 0;
    else if (n == "cfg.remember_within") cfg.remember_within = static_cast<float>(v);
    else if (n == "cfg.v_forward") cfg.v_forward = static_cast<float>(v);
    else if (n == "cfg.depth_fitted") cfg.depth[0].fitted = cfg.depth[1].fitted = v != 0;
    else if (n == "cfg.turn_up") turn_grid(cfg.depth[0], static_cast<int>(v));
    else if (n == "cfg.turn_down") turn_grid(cfg.depth[1], static_cast<int>(v));
    else if (double* q = p.find(n)) *q = v;
    else return false;
    return true;
  }
};

extern "C" {
Sim* sim_new() { return new Sim; }
void sim_free(Sim* s) { delete s; }
int sim_set(Sim* s, const char* n, double v) { return s->set(n, v); }
double sim_get(Sim* s, const char* n) { return s->get(n); }
// All of the room, each time it changes. Every piece is x1, y1, x2, y2, radius, bottom, top and
// the number of the thing that it's part of, which stays the same wherever it goes, and every step x1, y1, x2, y2, drop.
void sim_room(Sim* s, const double* p, int pieces, const double* e, int steps) {
  const auto before = std::move(s->pieces);
  s->pieces.clear();
  s->steps.clear();
  for (; pieces--; p += 8) {
    Sim::Piece it{{p[0], p[1]}, {p[2], p[3]}, p[4], p[5], p[6], static_cast<int>(p[7]), false};
    for (const auto& b : before) if (b.thing == it.thing) it.pressing |= b.pressing;  // press() lets go if it's off him now
    s->pieces.push_back(it);
  }
  for (; steps--; e += 5) s->steps.push_back({{e[0], e[1]}, {e[2], e[3]}, e[4]});
}
double sim_touched(Sim* s, int thing) { return s->touched.count(thing) ? s->touched[thing] : 0; }
void sim_step(Sim* s, int ms) { while (ms--) s->step(); }
void sim_feed(Sim* s, const uint8_t* b, int n) { s->pi_in.insert(s->pi_in.end(), b, b + n); }
int sim_read(Sim* s, uint8_t* b, int max) {
  const int n = std::min<int>(max, static_cast<int>(s->pi_out.size()));
  std::copy_n(s->pi_out.begin(), n, b);
  s->pi_out.erase(s->pi_out.begin(), s->pi_out.begin() + n);
  return n;
}
void sim_lights(Sim* s, uint8_t* b) { memcpy(b, s->lights, sizeof s->lights); }
void t_motor_speed(uint8_t* o, int id, int rpm) { motor_speed(o, static_cast<uint8_t>(id), static_cast<int16_t>(rpm)); }
void t_motor_brake(uint8_t* o, int id) { motor_brake(o, static_cast<uint8_t>(id)); }
// The memory by itself, for tests of its rules.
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
double cfg_get(const char* n) {
  const Config c;
  const std::string s = n;
  if (s == "v_forward") return c.v_forward;
  if (s == "bumper_front") return c.bumper_front;
  if (s == "bumper_half_width") return c.bumper_half_width;
  if (s == "sides_back") return c.sides_back;
  if (s == "body_back") return c.body_back;
  if (s == "body_half_width") return c.body_half_width;
  if (s == "tail_back") return c.tail_back;
  if (s == "tail_half_width") return c.tail_half_width;
  if (s == "obstacle_high") return c.obstacle_high;
  if (s == "v_creep") return c.v_creep;
  if (s == "v_reverse") return c.v_reverse;
  if (s == "v_recover") return c.v_recover;
  if (s == "recover_mm") return c.recover_mm;
  if (s == "link_timeout") return c.link_timeout;
  if (s == "floor_timeout") return c.floor_timeout;
  if (s == "floor_misses") return c.floor_misses;
  if (s == "motor_timeout") return c.motor_timeout;
  if (s == "push_amps") return c.push_amps;
  if (s == "mass_kg") return c.mass_kg;
  if (s == "depth_timeout") return c.depth_timeout;
  if (s == "standoff") return c.standoff;
  if (s == "obstacle_low") return c.obstacle_low;
  if (s == "tell_within") return c.tell_within;
  if (s == "remember_within") return c.remember_within;
  if (s == "forget_after") return c.forget_after;
  if (s == "tail_x") return c.floor[4].x;
  if (s == "front_x") return c.floor[0].x;
  if (s == "caster_x") return c.caster_x;
  if (s == "caster_trail") return c.caster_trail;
  if (s == "front_outer_x") return c.floor[0].x;
  if (s == "front_baseline") return c.floor[0].baseline_mm;
  if (s == "floor_beam_deg") return c.floor_beam_deg;
  return NAN;
}
}
