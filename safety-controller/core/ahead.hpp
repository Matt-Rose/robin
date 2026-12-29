// What a depth sensor's picture says, in a few points, for finding the way. Only for the Pi to be told: nothing here
// stops or slows him, and what does (look_ahead(), the memory) doesn't use it. It only reads the memory.
#pragma once
#include "config.hpp"
#include "memory.hpp"

namespace sc {

struct Ahead {
  struct Column {        // of the view, his own left first. mm, robot's frame
    bool thing, open;
    float x, y, z;       // the nearest obstacle, if there's a thing
    float to, to_y;      // if it's open: from Ahead::from to here it sees nothing, at any height that it covers, and he remembers nothing
  } column[8];
  float from;            // nearer than this, it doesn't see all of its heights
};

Ahead describe(const Config& cfg, int sensor, const uint16_t* mm, const Memory& memory);

}  // namespace sc
