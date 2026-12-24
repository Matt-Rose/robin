// The head's angles against its servos' (HARDWARE.md, "Nod and roll"). Degrees, from the centre.
// Roll changes what nod needs, but not the other way round.
#pragma once
#include "config.hpp"

namespace head {

float roll_servo(const HeadCfg& c, float roll);
float nod_servo(const HeadCfg& c, float nod, float roll);
float roll_head(const HeadCfg& c, float servo);
float nod_head(const HeadCfg& c, float servo, float roll);

}  // namespace head
