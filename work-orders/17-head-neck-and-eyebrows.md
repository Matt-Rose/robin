# 17 — The neck and the eyebrows, in simulation

Status: done
Component: Head controller
Grade: opus
Size: M
Requires: 16
Gate: none

## Review item

R1-15, by way of order 06, whose design the owner approved on 24 Dec 2026. `head-controller/README.md` is that
design, and the specification for this order.

## Goal

The board moves the head safely in simulation, lets go when someone takes hold of it, and says which joints may
have been disturbed.

## Settled

- Everything in the README's tables. If one turns out to be wrong, change the README in the same commit and
  say so.
- **Amended 24 Dec 2026: turning is a rigid joint** (`decisions.md` 14). The turn angle is always the head's. When
  someone twists the head, turning goes limp within about 75 ms, then holds where it was left until the Pi
  acknowledges.
- Nod and roll keep their doubt, because their rods pop off and that can't be noticed reliably.
- Both eyebrows may move together only while the neck is still.
- The curves and their numbers are hardware's (`HARDWARE.md`, "Nod and roll"), and go in `core/config.hpp`.
- The neck test's rules for limits, letting go and never driving blind hold here too. Reuse `core/dynamixel.*`,
  and what fits of `neck_test.*`, without changing what the neck test does.

## Your call

- How the board eases: any way that keeps to the speed limits and can change its mind halfway.
- How the simulated head moves. Friction is a guess, so vary it.

## Escalate if

- The twist rule can't be told from ordinary movement, even in simulation with friction varied.

## Done when

- Three imaginary servos, end stops for turning, rods that pop off, and a hand that grabs and twists are in the
  simulator.
- Every row in the README's limits and trouble tables has a test.
- Through thousands of random grabs, twists, restarts and lost messages, the turn angle is the imaginary head's
  own, turning never resists a twist for longer than the rule allows, and ordinary movement never sets the
  rule off. The same run fails when the rule is taken out.
- After a twist the head stays where it was left, and doesn't return to the old target until acknowledged.
- The curves match hardware's table both ways, with roll's effect on nod.
- `sabotage` has an entry for each rule, and `pixi run check` passes.

## Do not

- Let any code call a nod or roll angle certain after a disturbance.
- Change the safety controller's `Link.clear()`. That belongs to stage 1b.

## Notes

**From hardware, 25 Dec 2026. The clutch is gone: the owner chose a rigid turning joint.** This contradicts
"Settled", "Escalate if" and "Done when" above, the README's "Trusting an angle" and `decisions.md` 14, so the
planner should amend them before anyone runs this order. (Planner: done, 24 Dec 2026, answers below included.)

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

Done 24 Dec 2026, by one agent on Opus 5.6. The numbers are in `head-controller/core/config.hpp`, `HeadCfg`.

- **A twist is let go of within 125 ms** of the servo reaching its limit, in every case tried: three readings, and the
  time to say so. Ordinary movement never sets it off, with friction from an eighth of the simulator's usual
  to twice it. "Escalate if" didn't fire, but only the neck test can show what real friction does.
- **The rods' equations have an exact solution both ways.** They match all 16 of hardware's values.
- **1,200 random histories** of grabs, twists, restarts, silence and lost bytes: no wrong turn angle, no servo pushing
  without its limits, and the head always came back. The unit tests run 8 of them.
- **Found on the way:** asked to rest, the head let go at once and dropped. A restarted board could talk over a servo
  that was still answering. Both have tests.
- **Decided here, and now in the README:** while an event waits, no joint follows the Pi. With neither "hold" nor
  "rest", the neck stays as it is. Rest is finished even if the Pi goes quiet.
- **The neck test's imaginary servo and table of limits are now shared** with this. Its tests passed unchanged.
- **A code review then found nine faults,** each fixed with a test that failed first. The worst two: one silent servo
  could stop the others being watched, so that a twist wasn't let go of; and a restart forgot that someone had moved the
  head, and turned it back. The random histories now include silent servos.
- **For order 18:** `BoardIn` takes the bytes from the servos' wire, our own echo included. `BoardOut` gives the bytes to
  send, and each eyebrow's pulse in microseconds, 0 for none. `tick()` works the wire at 115,200 baud.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
