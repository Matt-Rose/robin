// What a neck servo must confirm before it may push. Shared by the neck test and the head itself.
#pragma once
#include "config.hpp"
#include "dynamixel.hpp"

namespace head {

struct Limit { dxl::Reg reg; int32_t NeckCfg::*from_config; int32_t fixed; };

// In this order: changing the mode resets the PWM limit and the goals (Robotis' manual, "Operating
// Mode"). A second pass over the whole list then proves that nothing undid an earlier one.
constexpr Limit kLimits[] = {
    {dxl::reg::kMode, nullptr, dxl::kCurrentBasedPosition},
    {dxl::reg::kDriveMode, nullptr, 0},      // not reversed, and never "torque on" by a mere goal
    {dxl::reg::kHomingOffset, nullptr, 0},
    {dxl::reg::kPwmLimit, &NeckCfg::pwm, 0},
    {dxl::reg::kCurrentLimit, &NeckCfg::current_ma, 0},
    {dxl::reg::kShutdown, nullptr, 53},      // switches itself off on overload, heat, shock or voltage
    {dxl::reg::kGoalPwm, &NeckCfg::pwm, 0},
    {dxl::reg::kGoalCurrent, &NeckCfg::current_ma, 0},
    {dxl::reg::kProfileAcceleration, nullptr, 0},  // the easing is done here
    {dxl::reg::kProfileVelocity, nullptr, 0},
};
constexpr size_t kCount = sizeof kLimits / sizeof *kLimits;

inline int32_t wanted(const Limit& l, const NeckCfg& c) { return l.from_config ? c.*l.from_config : l.fixed; }

}  // namespace head
