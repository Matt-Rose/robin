#include "linkage.hpp"

#include <cmath>

namespace head {
namespace {
constexpr float kPi = 3.14159265f, kDegree = kPi / 180;

// The root nearest zero of p cos(a) + q sin(a) = k. If the rod can't reach, the nearest it comes.
float root(float p, float q, float k) {
  const float c = std::acos(std::fmax(-1.0f, std::fmin(1.0f, k / std::hypot(p, q))));
  const float middle = std::atan2(q, p);
  const float a = std::remainder(middle + c, 2 * kPi), b = std::remainder(middle - c, 2 * kPi);
  return std::fabs(a) < std::fabs(b) ? a : b;
}
}  // namespace

// Each of these is one of HARDWARE.md's two equations, multiplied out. Its nod is down positive, ours up.
float roll_servo(const HeadCfg& c, float roll) {
  const float r = roll * kDegree;
  const float p = c.roll_x - c.roll_lever * std::cos(r), q = c.roll_y - c.roll_lever * std::sin(r);
  return root(p, q, (c.rod * c.rod - p * p - q * q - c.roll_arm * c.roll_arm) / (2 * c.roll_arm)) / kDegree;
}
float roll_head(const HeadCfg& c, float servo) {
  const float s = servo * kDegree;
  const float p = c.roll_x + c.roll_arm * std::cos(s), q = c.roll_y + c.roll_arm * std::sin(s);
  return root(p, q, (p * p + q * q + c.roll_lever * c.roll_lever - c.rod * c.rod) / (2 * c.roll_lever)) / kDegree;
}
float nod_servo(const HeadCfg& c, float nod, float roll) {
  const float n = -nod * kDegree, r = roll * kDegree;
  const float p = c.nod_x - c.nod_lever * std::cos(n), q = c.nod_y + c.nod_lever * std::sin(n) * std::cos(r);
  const float w = c.nod_lever * std::sin(n) * std::sin(r);
  return root(p, q, (c.rod * c.rod - w * w - p * p - q * q - c.nod_arm * c.nod_arm) / (2 * c.nod_arm)) / kDegree;
}
float nod_head(const HeadCfg& c, float servo, float roll) {
  const float s = servo * kDegree;
  const float p = c.nod_x + c.nod_arm * std::cos(s), q = c.nod_y + c.nod_arm * std::sin(s);
  const float k = (p * p + q * q + c.nod_lever * c.nod_lever - c.rod * c.rod) / (2 * c.nod_lever);
  return -root(p, -q * std::cos(roll * kDegree), k) / kDegree;
}

}  // namespace head
