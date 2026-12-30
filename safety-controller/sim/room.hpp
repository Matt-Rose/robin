// The room's things, as the simulated robot meets them: how deep they are in him, and which way they push him.
// test/room.py describes them. A box is given by how far behind his axle it begins, how far ahead it ends, and half its width.
#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

struct V { double x, y; };

struct Pose {
  V at{0, 0};
  double heading = 0;
  V world(double x, double y) const { return {at.x + x * cos(heading) - y * sin(heading), at.y + x * sin(heading) + y * cos(heading)}; }
  V own(V w) const {  // in his frame
    const double dx = w.x - at.x, dy = w.y - at.y;
    return {dx * cos(heading) + dy * sin(heading), dy * cos(heading) - dx * sin(heading)};
  }
};

// A wall from a to b, which has no radius, or a leg, whose ends are the same. In the world's frame or in his.
struct Upright {
  V a, b;
  double radius;
  Upright seen_from(const Pose& him) const { return {him.own(a), him.own(b), radius}; }
};

struct Piece {
  Upright shape;
  double bottom, top;
  int thing;      // the number of what it's part of
  bool pressing;  // his bumper
};

struct Step {
  V a, b;
  double drop;
  // How far over it this is, square to it. Below 0: on the upper floor. Beside the step's ends it's nowhere near.
  double over(V w) const {
    const double dx = b.x - a.x, dy = b.y - a.y, length = hypot(dx, dy);
    const double along = ((w.x - a.x) * dx + (w.y - a.y) * dy) / length;
    if (along < 0 || along > length) return -1e9;
    return ((w.x - a.x) * dy - (w.y - a.y) * dx) / length;
  }
};

struct Box { double back, front, half; };

// Is any of it in this box? Then how far he'd have to move to be free of it, back or to a side, from which y to which it is, how
// far he'd have to go forward instead, or straight back, and the ends of what's in him.
struct Inside {
  double deep = 0, low = 1e9, high = -1e9, ahead = 1e9, behind = 1e9;
  V a{0, 0}, b{0, 0};
  explicit operator bool() const { return deep > 0; }
};

inline Inside leg_inside(const Upright& leg, const Box& him) {
  const V c = leg.a, nearest{std::clamp(c.x, him.back, him.front), std::clamp(c.y, -him.half, him.half)};
  const double out = hypot(c.x - nearest.x, c.y - nearest.y), least = std::min({c.x - him.back, him.front - c.x, him.half - fabs(c.y)});
  const double deep = leg.radius + (out > 0 ? -out : least);
  if (deep <= 0) return {};
  return {deep, c.y, c.y, c.x - him.back + leg.radius, him.front - c.x + leg.radius, nearest, nearest};
}

inline Inside wall_inside(const Upright& wall, const Box& him) {
  const V a = wall.a, b = wall.b;
  double from = 0, to = 1;  // of the way from a to b
  const double dx = b.x - a.x, dy = b.y - a.y;
  const double heading_in[4] = {-dx, dx, -dy, dy}, away[4] = {a.x - him.back, him.front - a.x, a.y + him.half, him.half - a.y};
  for (int i = 0; i < 4; i++) {
    if (heading_in[i] == 0) { if (away[i] <= 0) return {}; continue; }
    const double at = away[i] / heading_in[i];
    if (heading_in[i] < 0) from = std::max(from, at); else to = std::min(to, at);
  }
  if (from >= to) return {};
  const V p0{a.x + from * dx, a.y + from * dy}, p1{a.x + to * dx, a.y + to * dy};
  const double low = std::min(p0.y, p1.y), high = std::max(p0.y, p1.y);
  return {std::min({him.front - std::min(p0.x, p1.x), him.half - low, him.half + high}), low, high,
          std::max(p0.x, p1.x) - him.back, him.front - std::min(p0.x, p1.x), p0, p1};
}

inline Inside inside(const Upright& it, const Box& him) { return it.radius > 0 ? leg_inside(it, him) : wall_inside(it, him); }

// Where it presses on one of his boxes: how far he'd have to move to be free of it, the shortest way, which way that is, and the
// middle of where it presses.
struct Press { double deep = 0; V way{0, 0}, at{0, 0}; };

// Straight out by one of his four sides.
inline Press out_by_a_side(const Inside& in, double radius, const Box& him) {
  const double right = him.half - in.low + radius, left = him.half + in.high + radius;
  const double least = std::min({right, left, in.ahead, in.behind});
  const V way = least == right ? V{0, -1} : least == left ? V{0, 1} : least == in.ahead ? V{1, 0} : V{-1, 0};
  const auto out = [&](V v) { return way.y < 0 ? him.half - v.y : way.y > 0 ? him.half + v.y : way.x > 0 ? v.x - him.back : him.front - v.x; };
  // It presses hardest where it's deepest, and evenly less towards its other end. So a wall straightens him up.
  const double d0 = out(in.a), d1 = out(in.b), all = d0 + d1;
  const auto middle = [&](double v0, double v1) { return all > 0 ? (v0 * (2 * d0 + d1) + v1 * (d0 + 2 * d1)) / (3 * all) : (v0 + v1) / 2; };
  return {least, way, {middle(in.a.x, in.b.x), middle(in.a.y, in.b.y)}};
}

// The part of this shape that's at least that far along n.
inline std::vector<V> cut(const std::vector<V>& shape, V n, double least) {
  std::vector<V> kept;
  for (size_t i = 0; i < shape.size(); i++) {
    const V u = shape[i], v = shape[(i + 1) % shape.size()];
    const double du = u.x * n.x + u.y * n.y - least, dv = v.x * n.x + v.y * n.y - least;
    if (du >= 0) kept.push_back(u);
    if ((du > 0 && dv < 0) || (du < 0 && dv > 0)) kept.push_back({u.x + (v.x - u.x) * du / (du - dv), u.y + (v.y - u.y) * du / (du - dv)});
  }
  return kept;
}

// Square to the wall, by the side that `from` points to from it, if a corner of his is what's through it. Only what's beside the
// wall counts. Not deep at all if nothing is.
inline Press out_square(const Upright& wall, V along, V from, const Box& him) {
  const V a = wall.a, b = wall.b;
  const double line = a.x * from.x + a.y * from.y;
  std::vector<V> part{{him.back, -him.half}, {him.front, -him.half}, {him.front, him.half}, {him.back, him.half}};
  part = cut(part, from, line);
  part = cut(part, along, a.x * along.x + a.y * along.y);
  part = cut(part, {-along.x, -along.y}, -(b.x * along.x + b.y * along.y));
  double deep = 0, area = 0;
  V mid{0, 0};
  for (size_t i = 0; i < part.size(); i++) {
    const V u = part[i], v = part[(i + 1) % part.size()];
    const double twice = u.x * v.y - v.x * u.y;
    deep = std::max(deep, u.x * from.x + u.y * from.y - line);
    area += twice;
    mid.x += (u.x + v.x) * twice / 3;
    mid.y += (u.y + v.y) * twice / 3;
  }
  if (area <= 1e-9) return {};
  return {deep, {-from.x, -from.y}, {mid.x / area, mid.y / area}};
}

inline Press pressing(const Upright& it, const Box& him) {
  const Inside in = inside(it, him);
  if (!in) return {};
  if (it.radius > 0) {  // straight away from a leg's centre, unless that's in him
    const V off{in.a.x - it.a.x, in.a.y - it.a.y};
    if (const double out = hypot(off.x, off.y); out > 0) return {in.deep, {off.x / out, off.y / out}, in.a};
    return out_by_a_side(in, it.radius, him);
  }
  Press best = out_by_a_side(in, 0, him);
  const double length = hypot(it.b.x - it.a.x, it.b.y - it.a.y);
  const V along{(it.b.x - it.a.x) / length, (it.b.y - it.a.y) / length};
  for (const double s : {+1.0, -1.0})
    if (const Press square = out_square(it, along, {-along.y * s, along.x * s}, him); square.deep > 0 && square.deep < best.deep) best = square;
  return best;
}
