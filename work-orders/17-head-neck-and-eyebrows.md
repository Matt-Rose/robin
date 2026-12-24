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

**From hardware, 25 Dec 2026. The clutch is gone: the owner chose a rigid turning joint.** This contradicts
"Settled", "Escalate if" and "Done when" above, the README's "Trusting an angle" and `decisions.md` 14, so the
planner should amend them before anyone runs this order.

- **The turn angle is always the head's.** No search, no two stops, no 350 mA rule, and no unknown angle after a
  start. The servo reads its own output within one turn, and the head's range fits inside it.
- **New: let go when someone twists the head.** If turning is at its current limit, or pushed off course, go limp
  promptly, then take hold where the head is left. The README's 1 second at the limit is long for plastic gears.
  How soon is yours to choose: it mustn't fire on ordinary movement.
- **Nod and roll keep their doubt,** because their rods still pop off.

Answers to the README's open questions:

1. and 2. No longer needed.
3. **A popped rod can't be noticed reliably.** There are no end stops on nod or roll. A person will see it. For
   stage 1b, a small accelerometer in the head would read nod and roll directly while the robot stands still.
   GP8 and GP9 are free for one. Not planned yet.
4. **Rest:** ease to 14° of nod up and roll level, then let go. The head's weight is balanced there, so the
   servos' own friction should hold it (calculated from the model). The neck test will show whether it does.
   If not, ease to 35° down first, which leaves the least to fall.
5. **Yes, both eyebrows may move together while the neck is still.** At worst that takes the head from 3.2 to
   about 4.0 A of its supply's 5.
6. **Not with the head closed.** The USB socket can be reached with the shell off. Nobody has checked the BOOT
   button.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
