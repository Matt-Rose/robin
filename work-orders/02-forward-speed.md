# 02 — Forward limit to 250 mm/s until braking is measured

Status: queued
Component: Safety controller
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

R1-5, oversight review 1, 24 Dec 2026, against f432a58:

> Decided by the owner: v_forward is 250 until braking is measured. The margin at 300 was 9.4 mm on
> a guessed 1.5 m/s² and 98 ms.

## Goal

Lower the forward limit, and make every statement that depended on 300 true again. This is the one
order of review 1 that changes how the robot behaves.

## Settled

- **`v_forward = 250`** in `core/config.hpp`, until the bench measures braking. Owner's decision.
- By the arithmetic in `test/unit/test_safety_budget.py`, stopping takes 51.7 mm at 250, so the margin
  is about 23.5 mm. At 300 the same sum gives 9.5, which matches the review's 9.4 but for rounding.
- `v_creep`, `v_reverse`, `v_recover` and the acceleration limits don't change.

## Your call

- Whether to tighten the budget test, which only asks for 5 mm of room. Recommended: require 20, so a
  later rise has to be deliberate.

## Escalate if

- A test fails for any reason other than having 300 written into it.

## Done when

- `cfg("v_forward")` is 250, and the comment beside it gives the reason.
- `decisions.md` 3 is rewritten to the current position: 250, the owner's decision (R1-5), what was
  believed before (300, after 350), and what would raise it. Its title changes too.
- `safety-controller/README.md` is right: the limits table, "Known gaps" 1, and the paragraph starting
  "Simulated from full speed", whose distances are **measured again** at 250, not scaled. Say in the
  outcome how each was measured, since nothing in the repo records how the old ones were.
- The docstring in `test_safety_budget.py` that says "300, not 350" is corrected.
- `CLAUDE.md`'s "Watch out for" says the speed is held down until braking is measured.
- `pixi run check`, `pixi run test-all` and `pixi run sabotage` pass, and `pixi run emulate` too if
  the machine has `arm-none-eabi-gcc` and Node 22.18+. If it doesn't, say so.

## Do not

- Change `recover_mm`, which is also 300 but is a distance.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
