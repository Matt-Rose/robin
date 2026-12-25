# 05 — The simulator reads sensor positions from config, and mass gets a home

Status: done
Component: Safety controller
Grade: sonnet
Size: M
Requires: none
Gate: none

## Review item

R1-13, oversight review 1, 24 Dec 2026, against f432a58:

> The sim holds the drop sensor positions separately from config.hpp. Make the sim read config, and
> give the robot's mass one home there too.

## Goal

End the duplicate geometry, so that moving a sensor in `config.hpp` moves it in the simulator.

## Settled

- **`FloorCfg` gains the point where the beam lands**, forward and left, in mm. The values come from
  `fx` and `fy` in `sim/sim.cpp` (75.2, 78.4), not from the rounded ones in `config.hpp`'s comments.
  `fx` and `fy` go away. Keep the comment on where the tail sensors are mounted and how they're tilted:
  hardware needs it.
- **The simulator's other copies go too**, as the same fault (`decisions.md` 10): wheel radius 50.35,
  track 407 (also as 203.5) and the bumper's face at 88. `Config` already has all three with the same
  values. The caster belongs to order 01.
- **The beam's 9 degree half-angle** is in `sim.cpp` and `test_safety_budget.py`. It's a sensor number
  both sides need, so it moves to config.
- **Mass:** `mass_kg = 6.0` in the geometry block, with the comment "from the 3D model, to be weighed".
  Amended 24 Dec 2026: this said 6.3 until hardware corrected it (Notes). Nothing computes with it yet.

## Your call

- Whether fields go at the front or end of `FloorCfg`. Recommended: end, which disturbs the
  positional initialisers least.
- The bumper's half-width is 236 in the simulator and 236.5 in a config comment. Recommended: add it
  to config as 236.5, use it, and say in the outcome whether any result moved.

## Escalate if

- A simulated result moves by more than 0.5 mm. The numbers should be the same ones.

## Done when

- `sim.cpp` has no geometry literals left except the caster's, if order 01 hasn't run.
- `LEAD` in `test_safety_budget.py` comes from config through `cfg_get`.
- A test proves the link: moving a sensor's config position changes where the simulated robot stops.
- Before and after, the same seeded edge stops, forwards and in reverse, agree within 0.5 mm. The
  outcome says which runs were compared.
- `sabotage.py`'s "sensor behind a wheel missing" entry matches text in `config.hpp`, so it must be
  updated with it. `pixi run sabotage` reports every entry caught, none "OUT OF DATE".
- `pixi run check` and `pixi run test-all` pass. The firmware still builds, if the machine has the
  compiler.
- `CLAUDE.md`'s "Layout & conventions" and `decisions.md` 10 no longer list as duplicated what this
  order removed.

## Do not

- Change any position, or any behaviour in `controller.cpp`.

## Notes

**From hardware, 24 Dec 2026:** mass confirmed as **6.0 kg**, not 6.3, for the whole robot with battery
and head. The owner's 6.3 was the same 3D model with printed parts counted as solid. Not weighed yet,
so the comment should say "from the 3D model, to be weighed". Source: `HARDWARE.md`, "Body".

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6, not the Sonnet that the Grade names: the owner asked for orders 08, 05, 01
and 04 in one go.

- **`config.hpp` now holds** where each drop sensor's beam lands, the beam's half-angle, the bumper's size and the mass.
  `sim.cpp` reads them, and its own copies are gone, except the caster's (order 01).
- **No result moved.** The same 480 seeded stops, before and after, agree to within 0.00003 mm: forwards and in reverse,
  five angles, six seeds, with and without the depth sensors and those behind the wheels, over both kinds of edge.
- **The bumper is now 236.5 mm to each side in the simulator, not 236.** Over 40 seeded runs at a wall that moved the
  robot by 0.24 mm at most.
- `test_the_simulator_reads_where_the_sensors_are` moves the sensors 40 mm in config and checks that the robot stops
  40 mm sooner, both ways.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
