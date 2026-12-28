# 61 — Show what each depth sensor sees

Status: done
Component: Safety controller
Grade: opus
Size: S
Requires: none
Gate: none

## Review item

The owner, 28 Dec 2026, about what hardware found that nobody had planned:

> Yes please for order 1-4. […] I'm keen to write anything that can be written now before we order components so that we shake out incompatibilities.

## Goal

While he's parked, the Pi can ask the safety controller for the 64 distances that each forward depth sensor sees. Order 60 needs them to tell which sensor is which, and which way up.

## Settled

- **There's no way to see this today.** The status gives one number for both sensors together, `clearance_mm`. But `config.hpp` needs three answers for each, `transpose`, `flip_rows` and `flip_cols`, and the README's bench list says to find them by
  holding a hand in one corner. If they're wrong, he takes the floor for an obstacle, or misses one.
- **The depth sensors are read by the real program,** so it has to say, rather than a test program of its own. What's checked is then what runs.
- **Only while he's parked,** and only when asked. Nothing about it may slow a loop that's driving.
- **It says both:** the distances as the sensor gave them, and as the program uses them after turning and flipping. The first gives the answer, and the second proves it.
- **Nobody acts on it.** It can't change a setting.

## Your call

- A new message, or one sensor's rows spread over several. Recommended: a new kind of message, so that the status doesn't grow.

## Escalate if

- Reading both grids out makes the loop late, even parked.

## Done when

- In simulation, a hand held in each corner of each sensor shows up in that corner, for all eight ways of mounting it.
- Asked for while he's driving, nothing is sent, and the loop's timing is as before.
- Its test fails when the rule about parking is broken on purpose. `check`, `sabotage`, `test-all` and `emulate` pass.

## Do not

- Change what the depth sensors do for stopping him.

## Notes

**From hardware, 28 Dec 2026:** the model has both sensors the same way up, but how each sensor's grid runs on its little board hasn't been checked against the maker's drawing. So expect to find out here.

## Outcome

Done 28 Dec 2026 by one agent on Opus 5.6, in simulation and on an emulated Pico. How it works is in `safety-controller/README.md`, "What each depth sensor sees".

- **A new message, one row at a time,** as recommended. The status is unchanged. The link's version went from 4 to 5, so the Pico and the Pi need this version together.
- **The turning is now worked out in one place,** `DepthCfg::zone()`. It was written out twice before, once for looking ahead and once for the memory, and neither had ever been tested on a
  sensor that was turned. All eight ways now drive the same, past a post and back.
- **The four corners settle it:** in simulation, only one of the eight settings fits what's seen.
- **The loop isn't later for it:** in the emulator, the longest was 8.7 ms unasked and 8.5 asked. That chip is slower than the real one. While he's driving, the same drive gives the same statuses,
  asked or not.
- **The code review found one fault, fixed:** the instructions said to try one corner, which two of the eight settings fit. It takes all four, or two that are side by side.
- **Not tried:** a real sensor. The firmware's own part, reading the sensors, hasn't changed.


## Verdict
