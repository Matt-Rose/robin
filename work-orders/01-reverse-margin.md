# 01 — Caster trail in config, and the reverse margin at 24, 30 and 35 mm

Status: queued
Component: Safety controller
Grade: sonnet
Size: M
Requires: none
Gate: none

## Review item

R1-4, oversight review 1, 24 Dec 2026, against f432a58:

> Reverse margin: sim.cpp assumes a 24 mm caster trail, and the chosen caster is probably about
> 30.5 mm. Make the trail a config value the sim reads, and report the reverse margin at 24, 30 and
> 35 mm. Hardware will measure it and may move the tail sensors back.

## Goal

One home for the caster's geometry, and three numbers the hardware side can use to decide whether
the tail sensors must move back.

## Settled

- **The trail goes in `core/config.hpp`**, in the geometry block, and `sim/sim.cpp` reads it. The 24
  is written into `lift()` and `move()` (search for `cast_x`). The swivel's position, -277, is beside
  it each time and is caster geometry too, so it moves with it (`decisions.md` 10).
- **The default stays 24.** The review decided no new value. The controller doesn't use the trail,
  so this changes nothing the robot does.
- **Margin** means how far short of the edge the caster's contact point stays, at its worst: minus the
  largest `caster_overrun`. Negative means it went over.
- **Start close to the edge.** After driving forwards, the caster trails behind its swivel and reaches
  furthest back. In reverse it swings round within a few hundred millimetres, which hides the
  problem. The existing tests start too far away to see it: `test_stops_at_an_edge_behind` starts
  about 360 mm off, and the sweep in `test/integration/` at least 84 mm off.

## Your call

- How to vary the trail in a test. Recommended: `cfg.caster_trail` in `Sim::set`, like
  `cfg.v_forward`.
- The grid. Recommended at least: tail beam centre 4 to 100 mm from the edge in steps of 2, caster
  0 to 1.6 rad away from trailing straight behind, edges square and up to 45 degrees oblique, several
  seeds, full reverse speed.
- Where the measurement lives. Recommended: a test in `test/integration/` that prints the three
  margins and asserts only the default trail's, plus a small close-start case in
  `test/unit/test_safety_rules.py`.

## Escalate if

- The margin at the default 24 mm is negative. Then the design as modelled is already unsafe, which
  is news for the owner before anything else.

## Done when

- `grep -nE '\b(24|277)\b' safety-controller/sim/sim.cpp` finds no caster geometry.
- `safety-controller/README.md` has the margins at 24, 30 and 35 mm in one place, with the braking
  rate and delays they assume, and a second row at a pessimistic braking rate (`brake` 1000).
- The outcome reads the result by this rule: a negative margin means the tail sensors must move back,
  or reverse must be slower, before a caster with that trail is fitted. It also says how far back the
  sensors would have to go to restore the 24 mm margin.
- The config comment on `v_reverse` ("as little as 35 mm") agrees with the trail.
- `pixi run check`, `pixi run test-all` and `pixi run sabotage` pass.

## Do not

- Change `v_reverse`, the tail sensors' positions or the default trail. Those wait for hardware's
  measurement and the owner.

## Planner's probe

A quick run on a scratch copy at f432a58 (square edge, one seed per start, close starts) put the
caster 8 mm short of the edge at 24 mm, about 2 mm short at 30 and 30.5, and about 3 mm **over** at
35. It shows the question is live. It isn't the measurement: don't cite it.

## Notes

**From hardware, 24 Dec 2026** (reasons and sources in `HARDWARE.md`, "Body"):

- The trail is 30.5 mm by the maker's figures, not measured. It's the best figure there is, so hardware
  asks for it as the default instead of 24. Whether to amend "The default stays 24" is the planner's call.
- Hardware's own arithmetic puts the margin at +3 mm at 24, −3.5 at 30.5 and −8 at 35: about 5 mm
  worse than the planner's probe. Trust the simulation, and say in the outcome why they differ, if it's
  clear.
- The tail sensors can go back 7 mm in today's tail, 25 mm as planned, about 40 at most. Please also
  report the margins with them 25 and 40 mm further back.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
