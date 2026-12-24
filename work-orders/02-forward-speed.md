# 02 — Forward limit to 250 mm/s until braking is measured

Status: done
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

Done 24 Dec 2026, by one agent on Opus 5.6 (the Grade says sonnet).

The limit is 250. The budget test now insists on 20 mm to spare, and a new `sabotage` entry shows that
raising the limit to 300 is caught. The reasoning is in `decisions.md` 3, and the distances are in
`safety-controller/README.md`, "Behaviour" and "Known gaps".

**How the distances were measured,** since nothing recorded it before. The same runs at 300 first
reproduced all the old figures. Each README figure is the worst of its runs:

- Edge: 60 straight approaches from 1200 mm or more, each with its own seed and starting distance, with
  the depth sensors fitted and not. Distance short of the edge at rest.
- Edge at 45 and 80 degrees from head-on: 40 approaches each, both sides, drop sensors alone. Added
  after `/code-review` found that the README called the head-on figures the worst. It found nothing else.
- Stop button, Pi going quiet and a crash (`hang_main` 1, watchdog on): 30 runs each at full speed, on
  three seeds. Travel from the event to rest.
- Bump: 40 runs into a wall the depth sensors can't see. Depth past first contact.
- Dead motor cable: 12 runs, either side. Change of heading at rest.

`check`, `test-all`, `sabotage` and `emulate` pass, and the firmware builds with Arm's GCC 16.2. The last
two were run later the same day, once the compiler was installed.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
