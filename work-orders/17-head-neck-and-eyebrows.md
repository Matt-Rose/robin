# 17 — The neck, the clutch and the eyebrows, in simulation

Status: queued
Component: Head controller
Grade: opus
Size: L
Requires: 16
Gate: none

## Review item

R1-15, by way of order 06, whose design the owner approved on 24 Dec 2026. `head-controller/README.md` is that
design, and the specification for this order.

## Goal

The board moves the head safely in simulation, and knows when it doesn't know where the head points.

## Settled

- Everything in the README's tables. If one turns out to be wrong, change the README in the same commit and
  say so.
- The clutch counts as found only after both end stops (`decisions.md` 14).
- The curves and their numbers are hardware's (`HARDWARE.md`, "Nod and roll"), and go in `core/config.hpp`.
- The neck test's rules for limits, letting go and never driving blind hold here too. Reuse `core/dynamixel.*`,
  and what fits of `neck_test.*`, without changing what the neck test does.

## Your call

- How the board eases: any way that keeps to the speed limits and can change its mind halfway.
- How the simulated head moves. Friction is a guess, so vary it.

## Escalate if

- No threshold can tell a slip from an ordinary movement, even in simulation.

## Done when

- Three imaginary servos, a clutch with its stops, and rods that pop off are in the simulator.
- Every row in the README's limits and trouble tables has a test.
- Thousands of random grabs, slips, restarts and lost messages never give a wrong angle called known. The same
  run fails when only one stop is checked and the clutch drags hard.
- The curves match hardware's table both ways, with roll's effect on nod.
- `sabotage` has an entry for each rule, and `pixi run check` passes.

## Do not

- Let any code outside the board decide that a turn angle is known.
- Change the safety controller's `Link.clear()`. That belongs to stage 1b.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
